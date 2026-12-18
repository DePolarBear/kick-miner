import asyncio
import json
import re
import logging
import os
import time
from datetime import datetime, timezone
import threading
import concurrent.futures

from src.state import state
from src.client import KickClient
from src import config
from src.cookies import load_session_token, load_cookie_header

logger = logging.getLogger("kick_miner.farmer")

SETTINGS_FILE = str(config.DATA_DIR / "settings.json")

# Thread pool for offloading sync HTTP calls from the async event loop
_executor = concurrent.futures.ThreadPoolExecutor(max_workers=4, thread_name_prefix="http_worker")



async def _run_sync(func, *args, **kwargs):
    """Run a synchronous function in a thread pool to avoid blocking the event loop."""
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(_executor, lambda: func(*args, **kwargs))


# Use shared cookie loading from src.cookies
load_cookies = load_session_token

# How long cached Kick data is reused (Kick counts watch time every ~2 minutes).
CAMPAIGNS_TTL = 600
PROGRESS_TTL = 170
# How long to wait before checking again when there is nothing to farm.
IDLE_RETRY_SECONDS = 300
# How often to re-check the stream we are watching (campaign finished? offline? better game?).
MONITOR_INTERVAL_SECONDS = 180


def _norm_game(name):
    """Comparable game name: "War Thunder", "warthunder" and "WAR-THUNDER" are equal."""
    low = (name or "").lower()
    return re.sub(r"[\W_]+", "", low) or low


def _game_name(campaign):
    """Category (game) name of a campaign, e.g. "Rust"."""
    return ((campaign.get("category") or {}).get("name") or "").strip()


def _priority_settings(settings):
    """Return (games, mode) from settings.

    games: ordered list of game names, first = highest priority.
    mode:  "only"  -> farm only games from the list
           "first" -> farm games from the list first, then anything else
    An empty list means "all games" (original behaviour).
    KICK_ONLY_CATEGORY (comma separated) is kept as a fallback for older setups.
    """
    games = [g.strip() for g in settings.get("priority_games", []) if isinstance(g, str) and g.strip()]
    mode = settings.get("priority_mode", "only")
    if mode not in ("only", "first"):
        mode = "only"
    if not games:
        env = os.environ.get("KICK_ONLY_CATEGORY", "")
        games = [g.strip() for g in env.split(",") if g.strip()]
        mode = "only"
    return games, mode


def _group_by_game_priority(campaigns, games, mode):
    """Split campaigns into groups in the order they should be farmed.

    Returns a list of (rank, label, campaigns). rank 0 is the first game in the
    priority list; groups for games without active campaigns are skipped.
    """
    if not games:
        return [(0, "All games", list(campaigns))] if campaigns else []
    wanted = [_norm_game(g) for g in games]
    groups = []
    for rank, game in enumerate(games):
        members = [c for c in campaigns if _norm_game(_game_name(c)) == wanted[rank]]
        if members:
            groups.append((rank, game, members))
    if mode == "first":
        rest = [c for c in campaigns if _norm_game(_game_name(c)) not in wanted]
        if rest:
            groups.append((len(games), "Other games", rest))
    return groups


def _priority_snapshot(games, mode):
    """Comparable form of the priority settings (to notice when the user changes them)."""
    return (tuple(_norm_game(g) for g in games), mode)


def _describe_priority(games, mode):
    if not games:
        return "all games"
    listed = " > ".join(games)
    return listed + (" (only these)" if mode == "only" else " (then any other game)")


def _progress_map(progress_list):
    """Turn Kick's drops/progress list into {campaign_id: {...}} for completion checks."""
    result = {}
    for item in progress_list or []:
        cid = str(item.get("campaign_id") or item.get("id", ""))
        progress_units = item.get("progress_units", 0)
        rewards_done = {}
        for r in item.get("rewards", []):
            rid = r.get("reward_id") or r.get("id", "")
            claimed = r.get("claimed", False)
            required = r.get("required_units", 0)
            r_progress = r.get("progress", 0)
            complete = claimed or (required > 0 and r_progress >= required)
            rewards_done[rid] = {"claimed": claimed, "required": required, "progress": r_progress, "complete": complete}
        result[cid] = {
            "progress_units": progress_units,
            "rewards": rewards_done,
            "all_complete": all(rd["complete"] for rd in rewards_done.values()) if rewards_done else False,
        }
    return result


def _parse_time(value):
    if value:
        try:
            return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            pass
    return None


def _is_running_now(campaign, now=None):
    """Active campaigns, plus 'upcoming' ones whose start time has passed
    (the cached list may be a few minutes old)."""
    status = campaign.get("status")
    now = now or datetime.now(timezone.utc)
    start, end = _parse_time(campaign.get("starts_at")), _parse_time(campaign.get("ends_at"))
    if end is not None and now >= end:
        return False
    if status == "active":
        return True
    if status == "upcoming":
        return bool(start and start <= now)
    return False


def _is_reward_done(reward, campaign_id, progress_data):
    """Check if a reward is truly done (claimed OR progress >= required)."""
    rid = reward.get("id") or reward.get("reward_id", "")
    # Check claimed field (True = definitely done, False/None = check progress)
    if reward.get("claimed") is True:
        return True
    # Check progress data
    cam_prog = progress_data.get(str(campaign_id), {})
    reward_prog = cam_prog.get("rewards", {}).get(str(rid), {})
    if reward_prog.get("complete"):
        return True
    return False


def _classify_campaigns(campaigns, progress_data=None):
    """Split campaigns into specific (has channels) vs general (no channels).
    
    Uses progress_data to determine if rewards are truly complete.
    """
    if progress_data is None:
        progress_data = {}
    specific, general = [], []
    for c in campaigns:
        channels = c.get("channels", [])
        cid = str(c.get("id", ""))
        unclaimed = [r for r in c.get("rewards", []) if not _is_reward_done(r, cid, progress_data)]
        if not unclaimed:
            continue
        entry = {
            "campaign": c,
            "channels": [ch.get("slug") for ch in channels if ch.get("slug")],
            "unclaimed_count": len(unclaimed),
            "name": c.get("name", ""),
        }
        (specific if channels else general).append(entry)
    # Team drops: 3-tier priority
    #   1. Ending soonest (shortest deadline remaining) → highest
    #   2. Shortest watch time (min required_units) → medium
    #   3. Normal team drops → lowest
    now = datetime.now(timezone.utc)
    def _parse_dt(s):
        if s:
            try:
                return datetime.fromisoformat(s.replace("Z", "+00:00"))
            except Exception:
                pass
        return None
    def _min_watch_time(entry):
        """Get minimum required_units (minutes) among unclaimed rewards."""
        rewards = entry["campaign"].get("rewards", [])
        units = [r.get("required_units", 0) for r in rewards if r.get("required_units", 0) > 0]
        return min(units) if units else float('inf')
    def _team_sort_key(entry):
        c = entry["campaign"]
        ends = _parse_dt(c.get("ends_at"))
        # Tier 1: ending soonest
        if ends:
            remaining = (ends - now).total_seconds()
            if remaining > 0:
                return (0, remaining, 0)
        # Tier 2: shortest watch time
        watch = _min_watch_time(entry)
        if watch < float('inf'):
            return (1, watch, entry["unclaimed_count"])
        # Tier 3: normal
        return (2, 0, entry["unclaimed_count"])
    specific.sort(key=_team_sort_key)
    general.sort(key=_team_sort_key)
    return specific, general


class Farmer:
    def __init__(self):
        self.client = KickClient()
        self.is_running = False
        self._run_lock = asyncio.Lock()  # Prevent double-start race condition
        self._last_claim_check = 0
        # Kick counts watch time every ~2 minutes, so checking every 3 minutes is enough
        self._claim_check_interval = 180
        # Shared cache of Kick drop data (used by the farmer and the web UI)
        self._data_lock = threading.Lock()
        self._campaigns_cache = (0.0, None)
        self._progress_cache = (0.0, None)
        self._last_forced = 0.0
        self._claim_fail_cooldown = 300  # 5 minutes cooldown after failure
        self._claim_failed_file = config.DATA_DIR / "claim_failed.json"
        self._claim_failed_rewards = self._load_claim_failures()
        self._claim_task = None
        self._settings_cache = None
        self._settings_cache_time = 0
        self._last_idle_message = None

    def _load_claim_failures(self):
        try:
            if self._claim_failed_file.exists():
                with open(self._claim_failed_file) as f:
                    return json.load(f)
        except Exception:
            pass
        return {}

    def _get_settings(self, max_age=10):
        """Read settings with caching (default 10s TTL)."""
        now = time.time()
        if self._settings_cache is not None and now - self._settings_cache_time < max_age:
            return self._settings_cache
        try:
            with open(SETTINGS_FILE, "r") as f:
                self._settings_cache = json.load(f)
                self._settings_cache_time = now
        except Exception:
            self._settings_cache = {}
        return self._settings_cache

    def _save_claim_failure(self, reward_id):
        self._claim_failed_rewards[reward_id] = time.time()
        try:
            with open(self._claim_failed_file, 'w') as f:
                json.dump(self._claim_failed_rewards, f)
        except Exception as e:
            logger.warning(f"Failed to save claim failure record: {e}")

    def _clear_claim_failure(self, reward_id):
        self._claim_failed_rewards.pop(reward_id, None)
        try:
            with open(self._claim_failed_file, 'w') as f:
                json.dump(self._claim_failed_rewards, f)
        except Exception as e:
            logger.warning(f"Failed to update claim failure record: {e}")

    async def _claim_checker(self, cookies):
        """Background task to check and claim rewards while watching."""
        while self.is_running and not state.stop_signal:
            try:
                await asyncio.sleep(self._claim_check_interval)
                if self.is_running and not state.stop_signal:
                    await self._try_claim_rewards(cookies)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.debug(f"Claim checker error: {e}")

    async def _idle(self, message, cookies=None):
        """Claim anything finished, log why we are waiting (only when the reason
        changes) and wait."""
        if cookies:
            await self._try_claim_rewards(cookies)
        state.mark_checked()
        if message != self._last_idle_message:
            state.log(message)
            self._last_idle_message = message
        await self._sleep(IDLE_RETRY_SECONDS)

    async def _sleep(self, seconds):
        """Sleep that wakes up early when the farmer is stopped."""
        end = time.time() + seconds
        while not state.stop_signal:
            if state.consume_wake():
                break
            left = end - time.time()
            if left <= 0:
                break
            await asyncio.sleep(min(2, left))

    async def _cancel_task(self, task):
        if task:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    # ── Kick drop data with a shared cache ───────────────────────
    def _auth_headers(self, token):
        return {"Authorization": f"Bearer {token}"}

    def fetch_campaigns_raw(self, token, force=False):
        """All drop campaigns (raw Kick objects), cached for CAMPAIGNS_TTL."""
        with self._data_lock:
            at, data = self._campaigns_cache
            if data is not None and not force and time.time() - at < CAMPAIGNS_TTL:
                return data
        raw = self.client._request("https://web.kick.com/api/v1/drops/campaigns",
                                   extra_headers=self._auth_headers(token))
        if raw is None:
            with self._data_lock:
                return self._campaigns_cache[1] or []
        data = raw if isinstance(raw, list) else (raw.get("data") or raw.get("campaigns") or [])
        with self._data_lock:
            self._campaigns_cache = (time.time(), data)
        return data

    def fetch_progress_raw(self, token, force=False):
        """Drop progress list (raw Kick objects), cached for PROGRESS_TTL."""
        with self._data_lock:
            at, data = self._progress_cache
            if data is not None and not force and time.time() - at < PROGRESS_TTL:
                return data
        raw = self.client._request("https://web.kick.com/api/v1/drops/progress",
                                   extra_headers=self._auth_headers(token))
        if raw is None:
            with self._data_lock:
                return self._progress_cache[1] or []
        data = raw if isinstance(raw, list) else (raw.get("data") or raw.get("campaigns") or [])
        with self._data_lock:
            self._progress_cache = (time.time(), data)
        return data

    def allow_forced_refresh(self):
        """Refresh button: at most one forced reload from Kick per 30 s."""
        with self._data_lock:
            if time.time() - self._last_forced < 30:
                return False
            self._last_forced = time.time()
            return True

    def invalidate_progress(self):
        with self._data_lock:
            self._progress_cache = (0.0, self._progress_cache[1])

    async def _work_campaigns(self, cookies):
        """Active campaigns that still have unclaimed rewards, plus progress data."""
        campaigns = await self._get_campaigns(cookies)
        if not campaigns:
            return [], {}
        token = cookies.get("session_token")
        progress_data = _progress_map(await _run_sync(self.fetch_progress_raw, token))
        with_work = []
        for c in campaigns:
            cid = str(c.get("id", ""))
            if any(not _is_reward_done(r, cid, progress_data) for r in c.get("rewards", [])):
                with_work.append(c)
        return with_work, progress_data

    async def _pick_target(self, groups, cookies, progress_data, games, mode, max_rank=None, quiet=False):
        """Try game groups in priority order and return the first watchable target.

        max_rank: only consider groups with a rank lower than this (used to look
        for something better than what we are watching now).
        """
        allowed = {_norm_game(g) for g in games} if games and mode == "only" else None
        for idx, (rank, label, group) in enumerate(groups):
            if max_rank is not None and rank >= max_rank:
                break
            target = await self._find_target_smart(
                group, cookies, progress_data,
                check_priority_list=(idx == 0 and max_rank is None),
                allowed_games=allowed,
                quiet=quiet,
            )
            if target:
                target["game_rank"] = rank
                target["game_label"] = label
                target["priority"] = _priority_snapshot(games, mode)
                return target
        return None

    async def _manual_target(self, username):
        """Target for a channel picked with the SWITCH button, if it is live."""
        try:
            data, category = await self._live_channel(username)
        except Exception:
            data, category = None, None
        if not data:
            state.log(f"Can't switch to {username}: channel is offline")
            return None
        state.log(f"Switching to {username} ({category or 'unknown game'}) - manual")
        return {"username": username, "channel_id": data.get("id"), "campaign_name": "Manual switch",
                "game": category, "manual": True, "game_rank": 0}

    async def _farm_with_helpers(self, target, cookies):
        """Watch one stream with the claim checker and the monitor running alongside."""
        state.clear_switch()
        self._last_idle_message = None
        self._claim_task = asyncio.create_task(self._claim_checker(cookies))
        monitor_task = asyncio.create_task(self._monitor_target(target, cookies))
        try:
            await self._farm_stream(target, cookies)
        finally:
            await self._cancel_task(self._claim_task)
            self._claim_task = None
            await self._cancel_task(monitor_task)
            state.clear_switch()

    async def run(self):
        # Guard against double-start with async lock
        if self._run_lock.locked():
            state.log("Farmer is already running.")
            return
        async with self._run_lock:
            if self.is_running:
                state.log("Farmer is already running.")
                return
            state.clear_stop()
            state.clear_switch()
            self.is_running = True

        games, mode = _priority_settings(self._get_settings(max_age=0))
        state.log(f"Farmer started. Games: {_describe_priority(games, mode)}")

        # Load cookie header for direct auth (bypasses Bearer token if available)
        cookie_header = load_cookie_header()
        if cookie_header:
            self.client.cookie_header = cookie_header
            state.log("Loaded browser cookies for direct authentication.")

        try:
            while not state.stop_signal:
                try:
                    cookies = load_cookies()
                    if not cookies:
                        state.log("No cookies found. Waiting...")
                        await self._sleep(30)
                        continue

                    games, mode = _priority_settings(self._get_settings(max_age=0))

                    manual = state.pop_manual_target()
                    if manual:
                        target = await self._manual_target(manual)
                        if target:
                            await self._farm_with_helpers(target, cookies)
                            continue

                    active_with_work, progress_data = await self._work_campaigns(cookies)
                    if not active_with_work:
                        await self._idle(f"No active campaigns with unclaimed rewards. Checking every {IDLE_RETRY_SECONDS // 60} min...", cookies)
                        continue

                    state.mark_checked()
                    groups = _group_by_game_priority(active_with_work, games, mode)
                    if not groups:
                        await self._idle(f"No active campaigns for {', '.join(games)}. Checking every {IDLE_RETRY_SECONDS // 60} min...", cookies)
                        continue

                    target = await self._pick_target(groups, cookies, progress_data, games, mode)
                    if not target:
                        await self._idle(f"No suitable live streams right now. Checking every {IDLE_RETRY_SECONDS // 60} min...", cookies)
                        continue

                    await self._farm_with_helpers(target, cookies)
                except Exception as e:
                    logger.exception("Error in farmer main loop iteration")
                    state.log(f"Iteration error: {e}, retrying in 60s...")
                    await self._sleep(60)
        except Exception as e:
            logger.exception("Farmer crashed")
            state.log(f"Fatal error: {e}")
        finally:
            self.is_running = False
            if self._claim_task:
                self._claim_task.cancel()
            state.set_streamer(None)
            state.log("Farmer stopped.")

    async def _monitor_target(self, target, cookies):
        """While watching, every few minutes: leave the stream when there is nothing
        left to earn in its campaign, when it goes offline or switches to a game we
        don't want, or when a stream for a higher-priority game is available.
        One failed check never stops the following ones."""
        username = target["username"]
        failures = 0
        while self.is_running and not (state.stop_signal or state.switch_signal):
            await asyncio.sleep(MONITOR_INTERVAL_SECONDS)
            if state.stop_signal or state.switch_signal:
                return
            try:
                reason = await self._monitor_check(target, cookies)
                failures = 0
            except asyncio.CancelledError:
                raise
            except Exception as e:
                failures += 1
                logger.warning(f"Check of {username} failed: {e}")
                if failures == 3:
                    state.log(f"Checks of {username} keep failing ({e}), will keep trying")
                continue
            state.mark_checked()
            if reason:
                state.request_switch(reason)
                return

    async def _monitor_check(self, target, cookies):
        """One monitor round. Returns a reason to switch, or None to keep watching."""
        username = target["username"]
        games, mode = _priority_settings(self._get_settings())
        manual = target.get("manual", False)

        if not manual and target.get("priority") and target["priority"] != _priority_snapshot(games, mode):
            return "game priority changed"

        info = await _run_sync(self.client.get_channel_info, username)
        if info is not None:
            state.update_channel(username, live=bool(info.get("livestream_id")),
                                 game=info.get("category"), viewers=info.get("viewers"))
            if not info.get("livestream_id"):
                return f"{username} went offline"
        if manual:
            return None  # the user picked this channel; only leave when it ends
        if info is not None:
            category = _norm_game(info.get("category"))
            if games and mode == "only" and category and category not in {_norm_game(g) for g in games}:
                return f"{username} is no longer streaming a game from your list"

        work, progress = await self._work_campaigns(cookies)
        campaign_id = target.get("campaign_id")
        if campaign_id is not None:
            if not any(str(c.get("id")) == str(campaign_id) for c in work):
                await self._try_claim_rewards(cookies)  # claim whatever is finished before leaving
                return f"nothing left to earn in {target.get('campaign_name') or 'this campaign'}"
        elif not _group_by_game_priority(work, games, mode):
            await self._try_claim_rewards(cookies)
            return "no drops left for your games"

        rank = target.get("game_rank", 0)
        if rank > 0 and games:
            groups = _group_by_game_priority(work, games, mode)
            better = await self._pick_target(groups, cookies, progress, games, mode, max_rank=rank, quiet=True)
            if better:
                return f"{better['game_label']} is available (higher priority)"
        return None

    async def _get_campaigns(self, cookies):
        try:
            data = await _run_sync(self.fetch_campaigns_raw, cookies.get("session_token"))
            now = datetime.now(timezone.utc)
            return [c for c in data if _is_running_now(c, now)]
        except Exception as e:
            logger.error(f"Failed to fetch campaigns: {e}")
        return []

    async def _live_channel(self, username, campaign=None):
        """Return (channel_data, category_name) if the channel is live, else (None, None).
        Every check is also recorded in the channel table shown in the UI."""
        data = await _run_sync(self.client._request, f"https://kick.com/api/v2/channels/{username}")
        if not data or not data.get("livestream"):
            state.update_channel(username, live=False, campaign=campaign)
            return None, None
        live = data["livestream"]
        cats = live.get("categories") or []
        category = cats[0].get("name") if cats and isinstance(cats[0], dict) else None
        state.update_channel(username, live=True, game=category, viewers=live.get("viewer_count"), campaign=campaign)
        return data, category

    async def _find_target_smart(self, campaigns, cookies, progress_data=None,
                                 check_priority_list=True, allowed_games=None, quiet=False):
        """Priority channels -> Team streamers -> random stream of the game.

        allowed_games: lower-case game names a priority channel must be streaming
        (None = any game). quiet: don't write to the log (used by the monitor).
        """
        log = (lambda msg: None) if quiet else state.log

        # 1. Priority channels (only when they stream a game we want)
        if check_priority_list:
            for username in state.get_priorities():
                try:
                    data, category = await self._live_channel(username, campaign="Priority channel")
                    if not data:
                        continue
                    if allowed_games is not None and _norm_game(category) not in allowed_games:
                        continue
                    log(f"Priority channel {username} is live ({category or 'unknown game'})")
                    return {"username": username, "channel_id": data.get("id"),
                            "campaign_name": "Priority channel", "game": category}
                except Exception:
                    pass

        # 2. Classify campaigns
        specific, general = _classify_campaigns(campaigns, progress_data)
        if specific:
            log(f"Campaigns: {len(specific)} streamer-specific, {len(general)} general")

        # 3. Streamers from streamer-specific (Team) campaigns, if they stream that game
        for entry in specific:
            game = _norm_game(_game_name(entry["campaign"]))
            for username in entry["channels"]:
                try:
                    data, category = await self._live_channel(username, campaign=entry["name"])
                    if not data:
                        continue
                    if category and game and _norm_game(category) != game:
                        continue
                    log(f"Found campaign streamer: {username} (live) -> {entry['name']}")
                    return {"username": username, "channel_id": data.get("id"),
                            "campaign_name": entry["name"], "campaign_id": entry["campaign"].get("id"),
                            "game": _game_name(entry["campaign"]), "is_campaign_channel": True}
                except Exception:
                    continue

        # 4. General campaigns: any live stream of that game
        for entry in general:
            cat = entry["campaign"].get("category") or {}
            cat_id = str(cat.get("id", ""))
            if not cat_id:
                continue
            log(f"No campaign streamers live, using a random {cat.get('name', 'Unknown')} stream")
            target = await _run_sync(self.client.get_random_stream, cat_id)
            if target:
                target["campaign_name"] = entry["name"]
                target["campaign_id"] = entry["campaign"].get("id")
                target["game"] = cat.get("name")
                target["is_campaign_channel"] = False
                state.update_channel(target["username"], live=True, game=cat.get("name"),
                                     viewers=target.get("viewers"), campaign=entry["name"])
                return target
        return None

    async def _farm_stream(self, target, cookies):
        username = target["username"]
        is_campaign = target.get("is_campaign_channel", False)

        campaign_name = target.get("campaign_name", "Unknown")
        channel_type = "Manual" if target.get("manual") else ("Campaign" if is_campaign else "Fallback")
        label = {"Manual": "manual switch", "Campaign": "campaign streamer", "Fallback": "any stream of the game"}[channel_type]
        state.log(f"Farming: {username} [{label}]")
        state.set_streamer(username, channel_type, campaign_name, target.get("campaign_id"), target.get("game"))
        state.update_channel(username, live=True, game=target.get("game"),
                             campaign=None if target.get("manual") else campaign_name)

        # Get channel info including livestream_id
        channel_info = await _run_sync(self.client.get_channel_info, username)
        livestream_id = None
        if channel_info:
            livestream_id = channel_info.get("livestream_id")
            if livestream_id:
                state.log(f"Found livestream_id: {livestream_id}")
            else:
                state.log("Warning: Could not get livestream_id, using channel_id as fallback")

        token = await _run_sync(self.client.get_ws_token, cookies.get("session_token"))
        if not token:
            state.log("Failed to get connection token.")
            await asyncio.sleep(30)
            state.set_streamer(None)
            return

        await self.client.connect_ws(target["channel_id"], token, username, livestream_id)
        state.set_streamer(None)

    async def _try_claim_rewards(self, cookies):
        """Check progress and claim finished rewards."""
        settings = self._get_settings()
        if not settings.get("auto_claim", True):
            return
        token = cookies.get("session_token")
        if not token:
            return
        try:
            progress_list = await _run_sync(self.fetch_progress_raw, token, True)
            claimed_any = False
            for item in progress_list:
                campaign_id = item.get("campaign_id") or item.get("id")
                campaign_progress = item.get("progress_units", 0)
                rewards = item.get("rewards", [])
                for r in rewards:
                    reward_id = r.get("reward_id") or r.get("id")
                    required = r.get("required_units", 0)
                    r_progress = r.get("progress")
                    r_progress = campaign_progress if r_progress is None else int(r_progress)
                    if r.get("claimed") or not (required > 0 and r_progress >= required) or not (reward_id and campaign_id):
                        continue
                    last_fail = self._claim_failed_rewards.get(reward_id)
                    if last_fail and time.time() - last_fail < self._claim_fail_cooldown:
                        continue
                    status, _ = await _run_sync(
                        self.client.post_json, "https://web.kick.com/api/v1/drops/claim",
                        {"campaign_id": campaign_id, "reward_id": reward_id}, self._auth_headers(token))
                    if status and 200 <= status < 300:
                        r["claimed"] = True
                        claimed_any = True
                        state.log("✓ Claimed a reward!")
                        self._clear_claim_failure(reward_id)
                    else:
                        state.log(f"✗ Claim failed (HTTP {status or 'no response'}), will retry later")
                        self._save_claim_failure(reward_id)
                if rewards and all(r.get("claimed") for r in rewards) and claimed_any:
                    state.request_switch("all rewards of this campaign claimed")
            if claimed_any:
                self.invalidate_progress()
            return claimed_any
        except Exception as e:
            logger.warning(f"Claim check error: {e}")
        return False


farmer = Farmer()
