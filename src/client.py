import asyncio
import os
import random
import threading
import time
import logging
import json

logger = logging.getLogger("kick_miner.client")

CHROME_VERSION = "120"
# Client token for Kick WebSocket API (can be overridden via environment variable)
KICK_CLIENT_TOKEN = os.environ.get(
    "KICK_CLIENT_TOKEN",
    "e1393935a959b4020a4491574f6490129f678acdaa92760471263db43487f823",
)
BASE_HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Origin": "https://kick.com",
    "Referer": "https://kick.com/",
    "DNT": "1",
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "same-origin",
    "User-Agent": f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{CHROME_VERSION}.0.0.0 Safari/537.36",
}


# Viewer websocket keep-alive cadence used by Kick's player
# (same values as other open-source Kick miners observed).
HANDSHAKE_EVERY = 15
PING_EVERY = 30


class KickClient:
    VIEWER_WS_URL = "wss://websockets.kick.com/viewer/v1/connect?token={token}"

    def __init__(self, proxy=None):
        self.proxy = proxy
        self.headers = dict(BASE_HEADERS)
        self.cookie_header = None  # Full cookie header for direct auth
        # One session for every Kick request; used from several threads, so guarded
        self._lock = threading.Lock()
        self._watch_interval = None
        self._watch_interval_at = 0
        # 使用 tls_client 模拟 Chrome TLS 指纹
        self._init_session()

    def _init_session(self):
        """初始化带 TLS 指纹的 HTTP 会话"""
        try:
            import tls_client
            self.session = tls_client.Session(
                client_identifier="chrome_120",
                random_tls_extension_order=True
            )
            if self.proxy:
                self.session.proxies = {"https": self.proxy, "http": self.proxy}
            logger.info("Initialized tls_client session with Chrome 120 TLS fingerprint")
        except ImportError:
            logger.warning("tls_client not installed, falling back to http.client (no TLS fingerprint)")
            self.session = None

    def _request(self, url, extra_headers=None, timeout=10, retries=3):
        headers = dict(self.headers)
        # Add cookie header for kick.com domains if available
        if self.cookie_header and "kick.com" in url:
            headers["Cookie"] = self.cookie_header
        if extra_headers:
            headers.update(extra_headers)

        for attempt in range(retries):
            try:
                if self.session:
                    # 使用 tls_client（带 TLS 指纹）
                    with self._lock:
                        resp = self.session.get(url, headers=headers, timeout_seconds=timeout)
                    if resp.status_code == 200:
                        return resp.json()
                    if resp.status_code in (429, 502, 503, 504) and attempt < retries - 1:
                        retry_after = int(resp.headers.get("Retry-After", 0))
                        wait = max(retry_after, 1 + attempt * 2)
                        logger.warning(f"HTTP {resp.status_code}, retrying in {wait}s: {url}")
                        time.sleep(wait)
                        continue
                    logger.warning(f"HTTP {resp.status_code}: {url}")
                    return None
                else:
                    # 回退到 http.client（无 TLS 指纹）
                    import http.client
                    import ssl
                    from urllib.parse import urlparse
                    parsed = urlparse(url)
                    path = parsed.path + ("?" + parsed.query if parsed.query else "")
                    _ssl_ctx = ssl.create_default_context()
                    conn = http.client.HTTPSConnection(parsed.hostname, context=_ssl_ctx, timeout=timeout)
                    conn.request("GET", path, headers=headers)
                    resp = conn.getresponse()
                    body = resp.read()
                    conn.close()
                    if resp.status == 200:
                        return json.loads(body)
                    if resp.status in (429, 502, 503, 504) and attempt < retries - 1:
                        wait = 1 + attempt * 2
                        logger.warning(f"HTTP {resp.status}, retrying in {wait}s: {url}")
                        time.sleep(wait)
                        continue
                    logger.warning(f"HTTP {resp.status}: {url}")
                    return None
            except Exception as e:
                if attempt < retries - 1:
                    time.sleep(1 + attempt * 2)
                    continue
                logger.error(f"Request failed after {retries} attempts: {e}")
                raise
        return None

    def post_json(self, url, body, extra_headers=None, timeout=10):
        """POST JSON through the same client as every other Kick request.
        Returns (status_code, parsed_json_or_None)."""
        headers = dict(self.headers)
        headers["Content-Type"] = "application/json"
        if self.cookie_header and "kick.com" in url:
            headers["Cookie"] = self.cookie_header
        if extra_headers:
            headers.update(extra_headers)
        payload = json.dumps(body)
        try:
            if self.session:
                with self._lock:
                    resp = self.session.post(url, headers=headers, data=payload, timeout_seconds=timeout)
                status, raw = resp.status_code, resp.text
            else:
                import http.client
                import ssl
                from urllib.parse import urlparse
                parsed = urlparse(url)
                conn = http.client.HTTPSConnection(parsed.hostname, context=ssl.create_default_context(), timeout=timeout)
                try:
                    conn.request("POST", parsed.path + (f"?{parsed.query}" if parsed.query else ""), body=payload, headers=headers)
                    r = conn.getresponse()
                    status, raw = r.status, r.read().decode("utf-8", errors="replace")
                finally:
                    conn.close()
        except Exception as e:
            logger.error(f"POST failed: {e}")
            return 0, None
        try:
            return status, json.loads(raw) if raw else None
        except ValueError:
            return status, None

    def get_watch_interval(self):
        """How often Kick's own player sends the watch event, from Kick's public
        settings (cached for an hour). Falls back to 60 s."""
        if self._watch_interval and time.time() - self._watch_interval_at < 3600:
            return self._watch_interval
        interval = 60
        try:
            data = self._request("https://kick.com/api/internal/settings/global", retries=1)
            sec = data["events"]["tracking.user.watch.livestream"]["interval"]
            interval = int(min(300, max(30, float(sec))))
        except Exception:
            logger.debug("Watch interval not available, using 60 s")
        self._watch_interval, self._watch_interval_at = interval, time.time()
        return interval

    def get_random_stream(self, category_id):
        url = f"https://web.kick.com/api/v1/livestreams?limit=10&sort=viewer_count_desc&category_id={category_id}"
        try:
            data = self._request(url)
            if data and "data" in data:
                streams = data["data"] if isinstance(data["data"], list) else data["data"].get("livestreams", [])
                if streams:
                    # Shuffle and try each until we find one with valid slug/id
                    candidates = streams[:5]
                    random.shuffle(candidates)
                    for s in candidates:
                        ch = s.get("channel", s)
                        username = ch.get("slug")
                        channel_id = ch.get("id")
                        if username and channel_id:
                            return {"username": username, "channel_id": channel_id,
                                    "viewers": s.get("viewer_count") or s.get("viewers")}
        except Exception as e:
            logger.error(f"Failed to get random stream: {e}")
        return None

    def get_ws_token(self, session_token):
        try:
            data = self._request(
                "https://websockets.kick.com/viewer/v1/token",
                extra_headers={
                    "Authorization": f"Bearer {session_token}",
                    "X-Client-Token": KICK_CLIENT_TOKEN,
                    "Sec-Fetch-Site": "same-site",
                },
            )
            if data:
                return data.get("data", {}).get("token")
        except Exception as e:
            logger.error(f"Failed to get WS token: {e}")
        return None

    def get_channel_info(self, username):
        """Get channel info including livestream_id."""
        try:
            data = self._request(f"https://kick.com/api/v2/channels/{username}")
            if data:
                livestream = data.get("livestream") or {}
                categories = livestream.get("categories") or []
                category = categories[0].get("name") if categories and isinstance(categories[0], dict) else None
                return {
                    "channel_id": data.get("id"),
                    "livestream_id": livestream.get("id") if livestream else None,
                    "username": data.get("slug", username),
                    "category": category,
                    "viewers": livestream.get("viewer_count") if livestream else None,
                }
        except Exception as e:
            logger.error(f"Failed to get channel info for {username}: {e}")
        return None

    async def connect_ws(self, channel_id, token, username, livestream_id=None):
        """Stay connected to the viewer websocket like Kick's player does:
        channel_handshake every ~15 s, ping every ~30 s and the watch event at
        the interval Kick publishes for its own player."""
        import websockets
        from src.state import state

        if livestream_id is None:
            livestream_id = channel_id
        interval = await asyncio.get_running_loop().run_in_executor(None, self.get_watch_interval)

        ws_url = self.VIEWER_WS_URL.format(token=token)
        logger.info(f"Connecting to {username}'s stream (channel={channel_id}, livestream={livestream_id}, "
                    f"watch event every {interval}s)...")
        handshake = json.dumps({"type": "channel_handshake", "data": {"message": {"channelId": channel_id}}})
        ping = json.dumps({"type": "ping"})
        watch = json.dumps({"type": "user_event", "data": {"message": {
            "name": "tracking.user.watch.livestream",
            "channel_id": channel_id,
            "livestream_id": int(livestream_id),
        }}})

        extra_headers = {k: v for k, v in self.headers.items() if k.lower() not in ("host", "user-agent")}
        try:
            async with websockets.connect(
                ws_url,
                additional_headers=extra_headers,
                user_agent_header=self.headers.get("User-Agent"),
                ping_interval=20,
                ping_timeout=10,
                close_timeout=5,
            ) as ws:
                await ws.send(handshake)
                await ws.send(ping)
                await ws.send(watch)
                t_handshake = t_ping = t_watch = time.time()

                while not (state.stop_signal or state.switch_signal):
                    try:
                        await asyncio.wait_for(ws.recv(), timeout=2)
                    except asyncio.TimeoutError:
                        pass
                    except Exception:
                        logger.warning("WS connection lost, reconnecting...")
                        break
                    now = time.time()
                    if now - t_handshake >= HANDSHAKE_EVERY:
                        await ws.send(handshake)
                        t_handshake = now
                    if now - t_ping >= PING_EVERY:
                        await ws.send(ping)
                        t_ping = now
                    if now - t_watch >= interval:
                        await ws.send(watch)
                        t_watch = now
                        logger.info(f"Sent user_event for {username}")

                if state.stop_signal:
                    logger.info("Stop signal received, disconnecting WS...")
                elif state.switch_signal:
                    logger.info("Switch requested, leaving this stream...")
        except Exception as e:
            logger.error(f"WS Error: {e}")
        return False
