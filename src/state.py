import json
import logging
import threading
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
        self.channel_type = None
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

    def set_streamer(self, name, channel_type=None, campaign_name=None):
        with self._lock:
            self.current_streamer = name
            self.current_campaign = campaign_name
            self.channel_type = channel_type
        self._schedule_save()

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
