"""Shared cookie loading logic for Kick Miner."""

import json
import logging
from urllib.parse import unquote
from src import config

logger = logging.getLogger("kick_miner.cookies")


def _parse_netscape_cookies(path):
    """Parse Netscape format cookies.txt and return Kick cookies as dict."""
    cookies = {}
    session_token = None
    try:
        for line in path.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split("\t")
            if len(parts) >= 7:
                domain = parts[0]
                name = parts[5]
                value = unquote(parts[6])
                # Track session_token specifically
                if name == "session_token":
                    session_token = value
                # Collect all kick.com cookies
                if ".kick.com" in domain or "kick.com" in domain:
                    cookies[name] = value
    except Exception as e:
        logger.warning(f"Failed to parse cookies file {path}: {e}")
    return cookies, session_token


def parse_netscape_text(text):
    """Parse cookies.txt content (string). Returns (kick_cookies, session_token)."""
    cookies = {}
    session_token = None
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) >= 7 and "kick.com" in parts[0]:
            name, value = parts[5], unquote(parts[6])
            cookies[name] = value
            if name == "session_token":
                session_token = value
    return cookies, session_token


def load_session_token():
    """Load session_token from cookies.json or cookies.txt.

    Returns:
        dict with "session_token" key, or None if not found.
    """
    # JSON format (cookies.json)
    if config.COOKIES_FILE.exists():
        try:
            data = json.loads(config.COOKIES_FILE.read_text())
            token = data.get("session_token")
            if token:
                return {"session_token": token}
        except Exception as e:
            logger.warning(f"Failed to parse cookies.json: {e}")

    # Netscape txt format (cookies.txt)
    txt_file = config.DATA_DIR / "cookies.txt"
    if txt_file.exists():
        _, session_token = _parse_netscape_cookies(txt_file)
        if session_token:
            return {"session_token": session_token}

    return None


def load_cookie_header():
    """Load full cookie header string from cookies.txt for direct Cookie auth.

    Returns:
        str like "name1=value1; name2=value2" or None.
    """
    txt_file = config.DATA_DIR / "cookies.txt"
    if txt_file.exists():
        cookies, _ = _parse_netscape_cookies(txt_file)
        if cookies:
            return "; ".join(f"{k}={v}" for k, v in cookies.items())
    return None


def get_token_string():
    """Load and return just the session_token string (or None)."""
    cookies = load_session_token()
    return cookies.get("session_token") if cookies else None


def cookies_exist():
    """Check if any cookies file exists."""
    return config.COOKIES_FILE.exists() or (config.DATA_DIR / "cookies.txt").exists()
