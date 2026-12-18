import json
import logging
import threading
import time
from datetime import datetime, timezone

from src import config

# 使用 config 模块中的路径定义
DATA_DIR = config.DATA_DIR
STATE_FILE = config.STATE_FILE
LOG_FILE = config.LOG_FILE

# 日志配置
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(LOG_FILE)
    ]
)
logger = logging.getLogger("kick_miner")

class AppState:
    def __init__(self):
        self._lock = threading.Lock()
        self._save_timer = None
        self.farming = False
        self.current_streamer = None
        self.current_campaign = None
        self.current_campaign_id = None
        self.current_game = None
        self.channel_type = None
        # username -> {"live", "game", "viewers", "campaign", "checked"}
        self.channels = {}
        self._manual_target = None
        self.last_check = None
        self._wake_event = threading.Event()
        self.logs = []
        self.priorities = []
        self.campaigns = []
        self.network_error = None
        self._stop_event = threading.Event()
        # Separate from stop: ends the current stream so the farmer picks a new target,
        # without shutting the farmer down.
        self._switch_event = threading.Event()

        # 加载初始状态
        if STATE_FILE.exists():
            try:
                data = json.loads(STATE_FILE.read_text())
                self.priorities = data.get("priorities", [])
                self.logs = data.get("logs", [])[-100:]
            except Exception as e:
                logging.warning(f"Failed to load state file: {e}")

    def log(self, msg: str):
        timestamp = datetime.now().strftime("%H:%M:%S")
        line = f"[{timestamp}] {msg}"
        with self._lock:
            self.logs.append(line)
            if len(self.logs) > 200:
                self.logs = self.logs[-100:]
        logger.info(msg)
        self._schedule_save()

    def set_streamer(self, name, channel_type=None, campaign_name=None, campaign_id=None, game=None):
        with self._lock:
            self.current_streamer = name
            self.current_campaign = campaign_name
            self.current_campaign_id = campaign_id
            self.current_game = game
            self.channel_type = channel_type
        self._schedule_save()

    def mark_checked(self):
        """Remember when the farmer last re-checked campaigns (shown in the UI)."""
        self.last_check = time.time()

    # ── Channel table shown in the UI ─────────────────────────────
    def update_channel(self, username, **fields):
        if not username:
            return
        with self._lock:
            entry = self.channels.setdefault(username, {"live": False, "game": None, "viewers": None, "campaign": None})
            for k, v in fields.items():
                if v is not None or k == "live":
                    entry[k] = v
            entry["checked"] = time.time()
            # keep the table small: forget channels not seen for 30 minutes
            cutoff = time.time() - 1800
            for name in [n for n, e in self.channels.items() if e.get("checked", 0) < cutoff and n != self.current_streamer]:
                del self.channels[name]

    def get_channels(self):
        with self._lock:
            rows = [{"username": n, **e, "watching": n == self.current_streamer} for n, e in self.channels.items()]
        rows.sort(key=lambda r: (not r["watching"], not r["live"], -(r.get("viewers") or 0), r["username"].lower()))
        return rows[:50]

    # ── Manual channel switch from the UI ─────────────────────────
    def set_manual_target(self, username):
        with self._lock:
            self._manual_target = username

    def pop_manual_target(self):
        with self._lock:
            name, self._manual_target = self._manual_target, None
            return name

    # ── Wake the farmer from its idle wait (Refresh button) ───────
    def request_wake(self):
        self._wake_event.set()

    def consume_wake(self):
        if self._wake_event.is_set():
            self._wake_event.clear()
            return True
        return False

    def add_priority(self, name: str):
        with self._lock:
            if name not in self.priorities:
                self.priorities.append(name)
        self._schedule_save()

    def remove_priority(self, name: str):
        with self._lock:
            if name in self.priorities:
                self.priorities.remove(name)
        self._schedule_save()

    def get_logs(self, n=50):
        """Thread-safe log snapshot."""
        with self._lock:
            return list(self.logs[-n:])

    def get_priorities(self):
        """Thread-safe priority snapshot."""
        with self._lock:
            return list(self.priorities)

    @property
    def stop_signal(self):
        return self._stop_event.is_set()

    def request_stop(self):
        self._stop_event.set()
        self.log("Stop requested.")

    def clear_stop(self):
        self._stop_event.clear()

    @property
    def switch_signal(self):
        return self._switch_event.is_set()

    def request_switch(self, reason: str = ""):
        """Leave the current stream and let the farmer choose the next target."""
        if not self._switch_event.is_set():
            self._switch_event.set()
            self.log(f"Switching channel{': ' + reason if reason else ''}")

    def clear_switch(self):
        self._switch_event.clear()

    def _schedule_save(self):
        """Debounce state saves — only flush to disk every 2 seconds max.
        Only creates a new timer if one isn't already pending."""
        with self._lock:
            if self._save_timer is not None:
                return  # Timer already scheduled, skip creating a new one
            self._save_timer = threading.Timer(2.0, self._save)
            self._save_timer.daemon = True
            self._save_timer.start()

    def _save(self):
        try:
            with self._lock:
                self._save_timer = None  # Reset timer so next _schedule_save creates a new one
                data = {
                    "priorities": list(self.priorities),
                    "logs": list(self.logs),
                    "streamer": self.current_streamer,
                    "campaign": self.current_campaign,
                    "channel_type": self.channel_type
                }
                # Write file inside lock to prevent race condition
                STATE_FILE.write_text(json.dumps(data, indent=2))
        except Exception as e:
            logger.error(f"Failed to save state: {e}")

# 全局状态实例
state = AppState()
