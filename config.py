import os
from datetime import timedelta, timezone
from dotenv import load_dotenv

load_dotenv()

IST = timezone(timedelta(hours=5, minutes=30), name="IST")

RAILCORE_KEY = os.getenv("RAILCORE_KEY", "").strip()
RAILCORE_BASE_URL = "https://ir.railcore.tech/v1"
REQUEST_TIMEOUT_SECONDS = 10
STATION_SEARCH_CACHE_TTL = 300
STATION_BOARD_CACHE_TTL = 60
MAX_CACHE_AGE_SECONDS = 86400
DEFAULT_WINDOW_HOURS = 4
DEFAULT_SEARCH_LIMIT = 5