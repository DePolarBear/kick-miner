import os
from pathlib import Path

# 数据存储路径
DATA_DIR = Path(os.environ.get("KICK_DATA_DIR", "/app/data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)

# 文件路径
COOKIES_FILE = DATA_DIR / "cookies.json"
STATE_FILE = DATA_DIR / "state.json"
LOG_FILE = DATA_DIR / "farmer.log"
