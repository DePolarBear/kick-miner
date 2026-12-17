import threading
import time
import asyncio
from collections import OrderedDict
import json
import logging
import os
import ssl
import http.client
from datetime import datetime, timezone
from flask import Flask, jsonify, request, render_template, Response

from src.state import state
from src.farmer import farmer, _classify_campaigns
from src import config
from src.cookies import get_token_string, cookies_exist
from src.client import BASE_HEADERS

SETTINGS_FILE = str(config.DATA_DIR / "settings.json")
APP_VERSION = "2.1.0"
# Same browser User-Agent as the miner itself, so inventory requests don't stand out
BROWSER_USER_AGENT = BASE_HEADERS["User-Agent"]

DEFAULT_SETTINGS = {
    "language": "en",
    "dark_mode": True,
    "proxy": "",
    "auto_claim": True,
    # Ordered list of game (category) names, first = highest priority. Empty = all games.
    "priority_games": [],
    # "only": farm only games from the list, "first": list first, then any other game
    "priority_mode": "only",
}


def _norm_name(name):
    import re
    low = (name or "").lower()
    return re.sub(r"[\W_]+", "", low) or low


def _clean_settings_value(key, value):
    """Validate a setting coming from the web UI. Returns (ok, cleaned_value)."""
    if key == "priority_games":
        if not isinstance(value, list):
            return False, None
        cleaned = []
        for g in value:
            if isinstance(g, str):
                g = g.strip()[:100]
                if g and _norm_name(g) not in (_norm_name(c) for c in cleaned):
                    cleaned.append(g)
        return True, cleaned[:50]
    if key == "priority_mode":
        return (value in ("only", "first")), value
    if key in ("dark_mode", "auto_claim"):
        return isinstance(value, bool), value
    if key == "language":
        return (value in ("en", "zh")), value
    if key == "proxy":
        return isinstance(value, str), value.strip() if isinstance(value, str) else value
    return False, None

_ssl_ctx = ssl.create_default_context()


# ── Shared helpers (use src.cookies module) ──────────────────────
# Backward-compatible aliases
_cookies_exist = cookies_exist
_read_session_token = get_token_string


def _kick_api(method, path, token, body=None):
    conn = None
    try:
        conn = http.client.HTTPSConnection("web.kick.com", context=_ssl_ctx, timeout=10)
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "User-Agent": BROWSER_USER_AGENT,
        }
        if body:
            headers["Content-Type"] = "application/json"
            conn.request(method, path, body=json.dumps(body), headers=headers)
        else:
            conn.request(method, path, headers=headers)
        resp = conn.getresponse()
        raw = resp.read().decode("utf-8", errors="replace")
        try:
            data = json.loads(raw)
        except Exception:
            data = {"error": "Unexpected response format from upstream API"}
        return resp.status, data
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass


# ── Kick images ──────────────────────────────────────────────────
# The drops API gives reward images as host-relative paths such as
# "drops/reward-image/xyz.png"; they live on ext.cdn.kick.com.
KICK_ASSET_BASE = "https://ext.cdn.kick.com/"
KICK_IMAGE_HOSTS = {"ext.cdn.kick.com", "files.kick.com", "ext.kick.com", "images.kick.com", "static.kick.com"}
_MAX_IMAGE_BYTES = 5 * 1024 * 1024
_image_cache = OrderedDict()   # url -> (status, content_type, bytes, stored_at)
_image_lock = threading.Lock()
_image_session = None


def _abs_kick_image(path):
    path = (path or "").strip() if isinstance(path, str) else ""
    if not path or path.startswith(("http://", "https://")):
        return path
    return KICK_ASSET_BASE + path.lstrip("/")


def _fetch_image(url):
    """Return (status, content_type, bytes). Cached: images 1 day, failures 10 min."""
    global _image_session
    now = time.time()
    with _image_lock:
        hit = _image_cache.get(url)
        if hit and now - hit[3] < (86400 if hit[0] == 200 else 600):
            _image_cache.move_to_end(url)
            return hit[0], hit[1], hit[2]

    headers = {
        "User-Agent": BROWSER_USER_AGENT,
        "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
        "Referer": "https://kick.com/",
        "Origin": "https://kick.com",
    }
    status, ctype, data = 502, "image/png", b""
    try:
        with _image_lock:  # the TLS client is not used from several threads at once
            if _image_session is None:
                import tls_client
                _image_session = tls_client.Session(client_identifier="chrome_120", random_tls_extension_order=True)
            resp = _image_session.get(url, headers=headers, timeout_seconds=10)
        status = resp.status_code
        ctype = (resp.headers or {}).get("Content-Type") or (resp.headers or {}).get("content-type") or "image/png"
        data = resp.content or b""
    except ImportError:
        from urllib.parse import urlparse
        parsed = urlparse(url)
        conn = http.client.HTTPSConnection(parsed.hostname, context=_ssl_ctx, timeout=10)
        try:
            conn.request("GET", parsed.path + (f"?{parsed.query}" if parsed.query else ""), headers=headers)
            r = conn.getresponse()
            status, ctype, data = r.status, r.getheader("content-type", "image/png"), r.read(_MAX_IMAGE_BYTES + 1)
        finally:
            conn.close()
    except Exception as e:
        logging.debug(f"Image fetch failed for {url}: {e}")
        status = 502

    if status == 200 and (len(data) > _MAX_IMAGE_BYTES or not str(ctype).startswith("image/")):
        status, data = 415, b""
    with _image_lock:
        _image_cache[url] = (status, ctype, data if status == 200 else b"", now)
        while len(_image_cache) > 300:
            _image_cache.popitem(last=False)
    return status, ctype, data


def _write_private(path, text):
    """Write a secret file readable only by its owner."""
    path.write_text(text)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def load_settings():
    s = dict(DEFAULT_SETTINGS)
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE) as f:
                s.update(json.load(f))
        except Exception:
            pass
    return s


def save_settings(settings):
    try:
        os.makedirs(os.path.dirname(SETTINGS_FILE), exist_ok=True)
        with open(SETTINGS_FILE, "w") as f:
            json.dump(settings, f, indent=4, ensure_ascii=False)
    except Exception as e:
        logging.error(f"Failed to save settings: {e}")
        raise


# ── Flask App ────────────────────────────────────────────────────

def create_app():
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    app = Flask(__name__,
                template_folder=os.path.join(base_dir, "webui", "templates"),
                static_folder=os.path.join(base_dir, "webui", "static"))
    app.secret_key = os.urandom(24).hex()

    farmer_loop = asyncio.new_event_loop()

    def _run_farmer_loop():
        asyncio.set_event_loop(farmer_loop)
        farmer_loop.run_forever()

    farmer_thread = threading.Thread(target=_run_farmer_loop, daemon=True)
    farmer_thread.start()

    import atexit
    def _cleanup_loop():
        farmer_loop.call_soon_threadsafe(farmer_loop.stop)
        farmer_thread.join(timeout=5)
        farmer_loop.close()
    atexit.register(_cleanup_loop)

    def run_async(coro):
        return asyncio.run_coroutine_threadsafe(coro, farmer_loop)

    def auto_start():
        import time; time.sleep(2)
        if _cookies_exist() and not farmer.is_running:
            state.log("Auto-starting farmer (cookies detected)...")
            # Double-check is_running inside the event loop to prevent double-start
            run_async(farmer.run())
        elif not _cookies_exist():
            state.log("No cookies found. Farmer idle. Use web UI to configure.")

    threading.Thread(target=auto_start, daemon=True).start()

    # ── Routes ───────────────────────────────────────────────────

    @app.route("/")
    def index():
        running = farmer.is_running
        if running and state.current_streamer:
            action = "farming"
        elif running:
            action = "waiting"
        else:
            action = "idle"
        return render_template("index.html",
            farmer_running=running,
            farmer_action=action,
            authenticated=_cookies_exist(),
            current_streamer=state.current_streamer or "",
        )

    @app.route("/api/health")
    def api_health():
        return jsonify({"status": "ok"})
    @app.route('/api/version')
    def version():
        import urllib.request
        import json
        import ssl
        current_version = APP_VERSION
        # Optional: set KICK_MINER_REPO=<owner>/<repo> to get update notices from your own repo
        github_repo = os.environ.get("KICK_MINER_REPO", "").strip()
        
        result = {
            "current_version": current_version,
            "latest_version": None,
            "update_available": False,
            "download_url": f"https://github.com/{github_repo}/releases"
        }
        
        if not github_repo:
            return jsonify(result)

        try:
            # 从 GitHub API 获取最新版本
            ctx = ssl.create_default_context()
            req = urllib.request.Request(
                f"https://api.github.com/repos/{github_repo}/releases/latest",
                headers={"Accept": "application/vnd.github.v3+json"}
            )
            with urllib.request.urlopen(req, timeout=5, context=ctx) as resp:
                data = json.loads(resp.read().decode())
                latest_version = data.get("tag_name", "").lstrip("v")
                if latest_version:
                    result["latest_version"] = latest_version
                    result["update_available"] = latest_version != current_version
                    result["download_url"] = data.get("html_url", result["download_url"])
        except Exception as e:
            print(f"Warning: Failed to check latest version: {e}")
        
        return jsonify(result)


    @app.route("/api/status")
    def api_status():
        running = farmer.is_running
        if running and state.current_streamer:
            action, status = "Farming", "RUNNING"
        elif running:
            action, status = "Waiting", "RUNNING"
        else:
            action, status = "Idle", "STOPPED"
        games = load_settings().get("priority_games", [])
        return jsonify({
            "authenticated": _cookies_exist(),
            "streamers": state.get_priorities(),
            "farmer": {
                "status": status,
                "logs": state.get_logs(100),
                "current_streamer": state.current_streamer,
                "current_action": action,
                "network_error": state.network_error,
                "campaign": state.current_campaign,
                "campaign_id": state.current_campaign_id,
                "game": state.current_game,
                "channel_type": state.channel_type,
            },
            "channels": state.get_channels(),
            "priorities": state.get_priorities(),
            "priority_games": games,
        })

    @app.route("/api/switch", methods=["POST"])
    def api_switch():
        """Watch a specific channel now (SWITCH button in the channel table)."""
        import re
        data = request.get_json(force=True, silent=True) or {}
        username = str(data.get("username", "")).strip()
        if not re.match(r'^[a-zA-Z0-9_-]{1,50}$', username):
            return jsonify({"error": "Invalid channel name"}), 400
        if not farmer.is_running:
            return jsonify({"error": "Start mining first"}), 409
        state.set_manual_target(username)
        state.request_switch(f"switching to {username} (manual)")
        state.request_wake()
        return jsonify({"ok": True})

    @app.route("/api/refresh", methods=["POST"])
    def api_refresh():
        """Make the farmer check campaigns again right now instead of waiting."""
        state.request_wake()
        return jsonify({"ok": True, "running": farmer.is_running})

    @app.route("/api/select", methods=["POST"])
    def api_select():
        data = request.get_json(force=True)
        if not _cookies_exist():
            return jsonify({"ok": False, "msg": "Cookies missing"}), 400
        run_async(farmer.run())
        return jsonify({"ok": True})

    @app.route("/api/start", methods=["POST"])
    def api_start():
        if farmer.is_running:
            return jsonify({"error": "already running"}), 400
        run_async(farmer.run())
        # Wait briefly to check if farmer started successfully
        import time; time.sleep(0.5)
        if farmer.is_running:
            return jsonify({"ok": True})
        return jsonify({"error": "Farmer failed to start"}), 500

    @app.route("/api/stop_farmer", methods=["POST"])
    def api_stop_farmer():
        state.request_stop()
        return jsonify({"ok": True})

    @app.route("/api/save_cookies", methods=["POST"])
    def api_save_cookies():
        """Import kick.com cookies pasted or uploaded in the UI.

        Accepts the Netscape cookies.txt format (browser extension export) or
        JSON like {"session_token": "..."}. Only kick.com cookies are kept.
        """
        from src.cookies import parse_netscape_text, load_cookie_header
        data = request.get_json(force=True, silent=True) or {}
        content = data.get("content", "")
        if not isinstance(content, str) or not content.strip():
            return jsonify({"error": "Nothing to import"}), 400
        if len(content) > 256 * 1024:
            return jsonify({"error": "File is too large"}), 400

        txt_file = config.DATA_DIR / "cookies.txt"
        json_file = config.COOKIES_FILE
        stripped = content.strip()
        try:
            if stripped.startswith("{"):
                parsed = json.loads(stripped)
                token = parsed.get("session_token") if isinstance(parsed, dict) else None
                if not token:
                    return jsonify({"error": "No session_token in this JSON"}), 400
                _write_private(json_file, json.dumps({"session_token": token}))
                if txt_file.exists():
                    txt_file.unlink()
            else:
                cookies, token = parse_netscape_text(stripped)
                if not token:
                    return jsonify({"error": "No kick.com session_token found. Export cookies while logged in to kick.com."}), 400
                lines = ["# Netscape HTTP Cookie File"] + [
                    l for l in stripped.splitlines()
                    if l.strip() and not l.startswith("#") and "kick.com" in l.split("\t")[0]
                ]
                _write_private(txt_file, "\n".join(lines) + "\n")
                if json_file.exists():
                    json_file.unlink()
        except json.JSONDecodeError:
            return jsonify({"error": "Invalid JSON"}), 400
        except Exception:
            logging.exception("Cookie import failed")
            return jsonify({"error": "Failed to save cookies"}), 500

        farmer.client.cookie_header = load_cookie_header()
        if not farmer.is_running:
            run_async(farmer.run())
        else:
            state.request_wake()
        state.log("New login cookies imported.")
        return jsonify({"ok": True})

    @app.route("/api/logout", methods=["POST"])
    def api_logout():
        """Forget the saved Kick session on this server and stop mining."""
        for f in (config.DATA_DIR / "cookies.txt", config.COOKIES_FILE):
            try:
                if f.exists():
                    f.unlink()
            except Exception:
                pass
        farmer.client.cookie_header = None
        if farmer.is_running:
            state.request_stop()
        state.log("Logged out: saved cookies removed.")
        return jsonify({"ok": True})

    @app.route("/api/set_priority", methods=["POST"])
    def api_set_priority():
        import re
        data = request.get_json(force=True)
        username = data.get("username", "").strip()
        if username:
            # Validate username format (alphanumeric, underscores, hyphens, max 50 chars)
            if not re.match(r'^[a-zA-Z0-9_-]{1,50}$', username):
                return jsonify({"error": "Invalid username format"}), 400
            if data.get("enable", True):
                state.add_priority(username)
            else:
                state.remove_priority(username)
        return jsonify({"ok": True})

    @app.route("/api/logs")
    def api_logs():
        return jsonify({"logs": state.get_logs(100)})

    @app.route("/api/campaigns")
    def api_campaigns():
        token = _read_session_token()
        if not token:
            return jsonify({"error": "Not logged in - import your Kick cookies first (Main tab)"}), 401

        try:
            c_status, c_data = _kick_api("GET", "/api/v1/drops/campaigns", token)
            p_status, p_data = _kick_api("GET", "/api/v1/drops/progress", token)
        except Exception as e:
            return jsonify({"error": str(e)}), 502

        if c_status != 200:
            return jsonify({"error": "campaigns fetch failed", "status": c_status}), c_status
        if p_status != 200:
            return jsonify({"error": "progress fetch failed", "status": p_status}), p_status

        # Progress map
        progress_map = {}
        for p in (p_data if isinstance(p_data, list) else p_data.get("data", p_data.get("campaigns", []))):
            cid = p.get("campaign_id") or p.get("id")
            if cid:
                progress_map[cid] = p

        # Merge campaigns
        merged = []
        campaigns_raw = c_data if isinstance(c_data, list) else c_data.get("data", c_data.get("campaigns", []))
        for camp in campaigns_raw:
            cid = camp.get("id")
            prog = progress_map.get(cid, {})
            rewards = []
            for r in camp.get("rewards", []):
                rid = r.get("id")
                claimed = False
                r_progress = 0
                for rp in prog.get("rewards", []):
                    if rp.get("reward_id") == rid or rp.get("id") == rid:
                        claimed = rp.get("claimed", False)
                        r_progress = rp.get("progress", 0)
                        break
                rewards.append({
                    "id": rid, "name": r.get("name", ""),
                    "image_url": _abs_kick_image(r.get("image_url") or r.get("imageUrl") or r.get("image") or r.get("icon")),
                    "required_units": r.get("required_units", r.get("amount", 0)),
                    "claimed": claimed, "progress": r_progress,
                })

            cat = camp.get("category", {})
            org = camp.get("organization", {})
            channels = [ch.get("slug", "") for ch in camp.get("channels", []) if ch.get("slug")]
            claimed_count = sum(1 for r in rewards if r["claimed"])

            merged.append({
                "id": cid, "name": camp.get("name", ""), "status": camp.get("status", ""),
                "category": {"image_url": _abs_kick_image(cat.get("image_url") or cat.get("image") or cat.get("banner")),
                             "name": cat.get("name", "")},
                "organization": {"name": org.get("name", ""), "logo_url": org.get("logo_url", org.get("logo", ""))},
                "rewards": rewards,
                "total_drops": len(rewards),
                "claimed_drops": claimed_count,
                "progress_units": prog.get("progress_units", prog.get("progress", 0)),
                "starts_at": camp.get("starts_at", ""), "ends_at": camp.get("ends_at", ""),
                "url": camp.get("url", ""),
                "rule": camp.get("rule", camp.get("rules", "")),
                "channels": channels,
                "priority": "specific" if channels else "general",
            })

        merged.sort(key=lambda x: (0 if x["priority"] == "specific" else 1,
                                    sum(1 for r in x["rewards"] if not r["claimed"])))
        return jsonify({"campaigns": merged, "fetched_at": datetime.now(timezone.utc).isoformat()})

    @app.route("/api/claim", methods=["POST"])
    def api_claim():
        token = _read_session_token()
        if not token:
            return jsonify({"error": "No session_token found"}), 401
        data = request.get_json(force=True)
        campaign_id = data.get("campaign_id")
        reward_id = data.get("reward_id")
        if not campaign_id or not reward_id:
            return jsonify({"error": "campaign_id and reward_id required"}), 400
        try:
            status, resp = _kick_api("POST", "/api/v1/drops/claim", token, {"campaign_id": campaign_id, "reward_id": reward_id})
        except Exception as e:
            return jsonify({"error": str(e)}), 502
        if status == 200:
            return jsonify({"ok": True, "response": resp})
        return jsonify({"error": "claim failed", "status": status, "response": resp}), status

    @app.route("/api/image_proxy")
    def api_image_proxy():
        """Serve Kick images (game covers, reward pictures) to the browser.

        Kick's CDN refuses plain hotlinks, so images are fetched here with the
        same browser-like TLS client as the miner and kept in a small cache.
        """
        from urllib.parse import urlparse
        url = request.args.get("url", "")
        if not url.startswith("https://"):
            return "", 400
        parsed = urlparse(url)
        if parsed.username or parsed.password or (parsed.port and parsed.port != 443):
            return "", 403
        if parsed.hostname not in KICK_IMAGE_HOSTS:
            return "", 403

        status, content_type, data = _fetch_image(url)
        if status != 200:
            return "", status
        return Response(data, content_type=content_type,
                        headers={"Cache-Control": "public, max-age=604800"})

    @app.route("/api/settings")
    def api_settings():
        return jsonify(load_settings())

    @app.route("/api/settings", methods=["POST"])
    def api_save_settings_route():
        data = request.get_json(force=True)
        if not isinstance(data, dict):
            return jsonify({"error": "Invalid settings payload"}), 400
        current = load_settings()
        before = dict(current)
        for key in DEFAULT_SETTINGS:
            if key in data:
                ok, value = _clean_settings_value(key, data[key])
                if not ok:
                    return jsonify({"error": f"Invalid value for {key}"}), 400
                current[key] = value
        current.pop("mining_strategy", None)  # old, non-functional setting
        priority_changed = any(k in data for k in ("priority_games", "priority_mode")) and (
            before.get("priority_games") != current.get("priority_games")
            or before.get("priority_mode") != current.get("priority_mode"))
        try:
            save_settings(current)
        except Exception as e:
            return jsonify({"error": f"Failed to save settings: {e}"}), 500
        if priority_changed and farmer.is_running:
            if state.current_streamer and state.channel_type != "Manual":
                state.request_switch("game priority changed")
            state.request_wake()
        return jsonify({"ok": True, "settings": current})

    @app.route("/api/test_proxy", methods=["POST"])
    def api_test_proxy():
        """Test proxy connection by making a request to Kick API."""
        import urllib.request
        import urllib.error
        import socket
        import ipaddress
        from urllib.parse import urlparse

        data = request.get_json(force=True)
        proxy_url = data.get("proxy", "").strip()

        if not proxy_url:
            return jsonify({"ok": False, "error": "代理地址为空"})

        # Validate proxy URL format
        try:
            parsed = urlparse(proxy_url)
            if parsed.scheme not in ('http', 'https'):
                return jsonify({"ok": False, "error": "只支持 http:// 或 https:// 协议"})
            if not parsed.hostname:
                return jsonify({"ok": False, "error": "无效的代理地址格式"})

            # Block internal/private IPs to prevent SSRF
            try:
                ip = ipaddress.ip_address(parsed.hostname)
                if ip.is_private or ip.is_loopback or ip.is_link_local:
                    return jsonify({"ok": False, "error": "不允许使用内网地址作为代理"})
            except ValueError:
                # Not an IP address, check for localhost
                if parsed.hostname in ('localhost', '127.0.0.1', '::1'):
                    return jsonify({"ok": False, "error": "不允许使用本地地址作为代理"})
        except Exception:
            return jsonify({"ok": False, "error": "无效的代理地址"})

        try:
            # Create a proxy handler
            proxy_handler = urllib.request.ProxyHandler({
                'http': proxy_url,
                'https': proxy_url,
            })
            opener = urllib.request.build_opener(proxy_handler)

            # Test request to a lightweight endpoint
            test_url = "https://httpbin.org/ip"
            req = urllib.request.Request(test_url, headers={
                'User-Agent': 'KickMiner/1.0',
            })

            # Set timeout to 10 seconds
            response = opener.open(req, timeout=10)
            result = json.loads(response.read().decode())

            return jsonify({
                "ok": True,
                "message": f"代理连接成功 (IP: {result.get('origin', 'unknown')})",
                "ip": result.get("origin", "unknown"),
            })

        except urllib.error.URLError as e:
            return jsonify({"ok": False, "error": f"连接失败: {str(e.reason)}"})
        except socket.timeout:
            return jsonify({"ok": False, "error": "连接超时 (10秒)"})
        except Exception as e:
            return jsonify({"ok": False, "error": f"测试失败: {str(e)}"})

    @app.route("/api/lang")
    def api_lang():
        return jsonify({"lang": load_settings().get("language", "en")})

    @app.route("/api/set_lang/<lang>", methods=["POST"])
    def api_set_lang(lang):
        if lang not in ("zh", "en"):
            return jsonify({"error": "unsupported language"}), 400
        current = load_settings()
        current["language"] = lang
        try:
            save_settings(current)
        except Exception as e:
            return jsonify({"error": f"Failed to save language: {e}"}), 500
        return jsonify({"ok": True, "lang": lang})

    return app


app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port, debug=False)
