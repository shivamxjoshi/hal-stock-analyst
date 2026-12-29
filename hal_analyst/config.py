import os
from pathlib import Path


SYMBOL = os.getenv("HAL_SYMBOL") or "HAL.NS"
DATABASE_PATH = Path(os.getenv("HAL_DB_PATH") or "data/hal.db")
OPENAI_BASE_URL = (os.getenv("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL = os.getenv("OPENAI_MODEL") or "gpt-4o-mini"
GITHUB_API_URL = (os.getenv("GITHUB_API_URL") or "https://api.github.com").rstrip("/")
