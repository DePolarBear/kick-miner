import asyncio
import os
import random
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


class KickClient:
    def __init__(self, proxy=None):
        self.proxy = proxy
        self.headers = dict(BASE_HEADERS)
        self.cookie_header = None  # Full cookie header for direct auth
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
        import websockets
        from src.state import state

        # Use channel_id as fallback if livestream_id not provided
        if livestream_id is None:
            livestream_id = channel_id

        ws_url = f"wss://websockets.kick.com/viewer/v1/connect?token={token}"
        logger.info(f"Connecting to {username}'s stream (channel={channel_id}, livestream={livestream_id})...")

        extra_headers = {k: v for k, v in self.headers.items() if k.lower() != "host"}
        try:
            async with websockets.connect(
                ws_url,
                additional_headers=extra_headers,
                ping_interval=20,
                ping_timeout=10,
                close_timeout=5,
            ) as ws:
                # 发送握手
                await ws.send(json.dumps({"type": "channel_handshake", "data": {"message": {"channelId": channel_id}}}))

                # 连接后立即发送 user_event
                await ws.send(json.dumps({
                    "type": "user_event",
                    "data": {"message": {
                        "name": "tracking.user.watch.livestream",
                        "channel_id": channel_id,
                        "livestream_id": int(livestream_id),
                    }},
                }))

                counter = 0
                last_user_event = time.time()

                while not (state.stop_signal or state.switch_signal):
                    counter += 1

                    # 交替发送 ping 和 handshake（模仿 kickautodrops）
                    if counter % 2 == 0:
                        await ws.send(json.dumps({"type": "ping"}))
                    else:
                        await ws.send(json.dumps({
                            "type": "channel_handshake",
                            "data": {"message": {"channelId": channel_id}},
                        }))

                    try:
                        await asyncio.wait_for(ws.recv(), timeout=2)
                    except asyncio.TimeoutError:
                        pass
                    except Exception:
                        logger.warning("WS connection lost, reconnecting...")
                        break

                    # 每 60 秒发送一次 user_event（关键改动！原来是 5 分钟）
                    now = time.time()
                    if now - last_user_event >= 60:
                        await ws.send(json.dumps({
                            "type": "user_event",
                            "data": {"message": {
                                "name": "tracking.user.watch.livestream",
                                "channel_id": channel_id,
                                "livestream_id": int(livestream_id),
                            }},
                        }))
                        logger.info(f"Sent user_event for {username}")
                        last_user_event = now

                    # 精确控制 user_event 间隔为 60 秒
                    # 计算下一次 user_event 的时间
                    time_since_last = time.time() - last_user_event
                    if time_since_last < 60:
                        # 等待剩余时间
                        wait_time = 60 - time_since_last
                        # 在等待期间继续发送 ping/handshake
                        while wait_time > 0:
                            chunk = min(wait_time, 10)  # 每次最多等 10 秒
                            await asyncio.sleep(chunk)
                            wait_time -= chunk
                            if state.stop_signal or state.switch_signal:
                                break
                            # 如果快到 60 秒了，跳出循环发送 user_event
                            if wait_time <= 2:
                                break
                    else:
                        # 已经超过 60 秒，短暂延迟后继续
                        await asyncio.sleep(2)

                if state.stop_signal:
                    logger.info("Stop signal received, disconnecting WS...")
                elif state.switch_signal:
                    logger.info("Switch requested, leaving this stream...")
        except Exception as e:
            logger.error(f"WS Error: {e}")
        return False
