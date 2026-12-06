import logging
import re
import requests
import config
from services.cache import cache
logger = logging.getLogger(__name__)

STATION_CODE_RE = re.compile(r"^[A-Z0-9]{1,8}$")

STATUS_ERRORS = {
    401: ("INVALID_API_KEY", "RailCore rejected the API key. Verify RAILCORE_KEY in .env."),
    402: ("QUOTA_EXCEEDED", "RailCore free-plan request allowance is exhausted."),
    403: ("FORBIDDEN", "This RailCore key is missing the required stations:read or live:read scope."),
    404: ("NOT_FOUND", "Requested station was not found in RailCore."),
    503: ("UPSTREAM_UNAVAILABLE", "RailCore's live upstream service is currently unavailable. Try again shortly."),
}

class RailCoreError(Exception):
    def __init__(self, code, message, status_code=502, retry_after=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.retry_after = retry_after

    def to_dict(self):
        payload = {"code": self.code, "message": self.message}
        if self.retry_after is not None:
            payload["retry_after"] = self.retry_after
        return payload

def is_api_configured():
    return bool(config.RAILCORE_KEY and config.RAILCORE_KEY.strip())

def require_api_key():
    if not is_api_configured():
        raise RailCoreError(
            "API_KEY_MISSING",
            "Live data is not connected yet. Add your RailCore key to .env to load train info.",
            status_code=503,
        )

def validate_search_query(raw_query):
    query = (raw_query or "").strip()
    if len(query) < 2 or len(query) > 80:
        raise RailCoreError(
            "VALIDATION_ERROR", 
            "Enter at least 2 characters to search for a station,", 400)
    return query

def validate_station_code(raw_code):
    code = (raw_code or "").strip().upper()
    if not STATION_CODE_RE.match(code):
        raise RailCoreError(
            "VALIDATION_ERROR",
            "Invalid station code. Use 1 to 8 letters or digits (for example, NDLS or CSMT).",
            400,
        )
    return code

def validate_window_hours(raw_hours):
    if raw_hours is None or str(raw_hours).strip() == "":
        return config.DEFAULT_WINDOW_HOURS
    try:
        hours = int(raw_hours)
    except (TypeError, ValueError) as exc:
        raise RailCoreError(
            "VALIDATION_ERROR",
            "window_hours must be 4 or 8.", 400
        ) from exc
    if hours not in (4, 8):
        raise RailCoreError(
            "VALIDATION_ERROR",
            "window_hours must be 4 or 8.", 400
        )
    return hours

def parse_int(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None

def parse_cancellation(raw):
    if not isinstance(raw, dict):
        return None
    return {
        "status": raw.get("status"),
        "fully_cancelled": bool(raw.get("fully_cancelled")),
        "message": raw.get("message"),
    }

def extract_freshness(data, meta):
    freshness = data.get("freshness")
    if not isinstance(freshness, dict) and isinstance(meta, dict):
        freshness = meta.get("freshness")
    if isinstance(freshness, dict):
        return {
            "state": freshness.get("state"),
            "age_seconds": parse_int(freshness.get("age_seconds")),
        }
    return None

def request_railcore(path, params=None):
    require_api_key()
    url = f"{config.RAILCORE_BASE_URL}{path}"
    headers = {
        "X-RailCore-Key": config.RAILCORE_KEY.strip(),
        "Accept": "application/json",
    }
    try:
        response = requests.get(url, headers=headers, params=params, timeout=config.REQUEST_TIMEOUT_SECONDS)
    except requests.Timeout as exc:
        logger.warning("RailCore request timed out: %s", path)
        raise RailCoreError("TIMEOUT", "RailCore timed out while responding. Please try again in a moment.", 504) from exc
    except requests.RequestException as exc:
        logger.warning("RailCore network error on %s: %s", path, type(exc).__name__)
        raise RailCoreError("NETWORK_ERROR", "Could not reach RailCore right now. Check your internet connection.", 502) from exc

    if response.status_code == 429:
        retry_after = response.headers.get("Retry-After")
        wait_note = f" Please wait {retry_after} seconds before trying again." if retry_after else " Please wait before trying again."
        logger.warning("RailCore rate limit hit on %s (Retry-After=%s)", path, retry_after)
        raise RailCoreError("RATE_LIMITED", f"RailCore rate limit reached.{wait_note}", 429, retry_after=retry_after)

    if response.status_code in STATUS_ERRORS:
        code, message = STATUS_ERRORS[response.status_code]
        if response.status_code != 404:
            logger.warning("RailCore returned %s on %s", response.status_code, path)
        raise RailCoreError(code, message, status_code=response.status_code)

    try:
        payload = response.json()
    except ValueError as exc:
        logger.warning("RailCore returned invalid JSON (%s) on %s", response.status_code, path)
        raise RailCoreError("INVALID_RESPONSE", "RailCore returned an unreadable response.", 502) from exc

    if not isinstance(payload, dict):
        raise RailCoreError("INVALID_RESPONSE", "RailCore returned an unexpected response format.", 502)

    if not response.ok or payload.get("success") is False:
        err_obj = payload.get("error") if isinstance(payload.get("error"), dict) else {}
        err_code = err_obj.get("code") or "UPSTREAM_ERROR"
        err_msg = err_obj.get("message") or "RailCore could not complete this request."
        logger.warning("RailCore error %s (%s) on %s", response.status_code, err_code, path)
        mapped = response.status_code if 400 <= response.status_code < 600 else 502
        raise RailCoreError(err_code, err_msg, status_code=mapped)
    return payload

def cached_fetch(cache_key, ttl_seconds, path, params, normalizer):
    require_api_key()
    cached = cache.get(cache_key, ttl_seconds)
    if cached:
        return {
            "data": cached["data"],
            "meta": {
                "cached": True,
                "fetched_at": cached["fetched_at"],
                "cache_expires_in_seconds": cached["expires_in_seconds"],
            },
        }

    payload = request_railcore(path, params=params)
    normalized = normalizer(payload)
    fetched_at = cache.set(cache_key, normalized)
    return {
        "data": normalized,
        "meta": {
            "cached": False,
            "fetched_at": fetched_at,
            "cache_expires_in_seconds": ttl_seconds,
        },
    }

def normalize_station_search(payload):
    data = payload.get("data") or {}
    raw_stations = data.get("results") or data.get("stations") or []
    stations = []
    for item in raw_stations:
        if not isinstance(item, dict):
            continue
        code = item.get("station_code")
        name = item.get("station_name") or item.get("display_name")
        if code or name:
            stations.append({
                "station_code": code,
                "station_name": name,
                "city_name": item.get("city_name") or item.get("city"),
                "state_code": item.get("state_code") or item.get("state"),
            })
    return {"query": data.get("query"), "count": len(stations), "stations": stations}

def normalize_station_board(payload, requested_station_code):
    data = payload.get("data") or {}
    meta = payload.get("meta") or {}
    trains = []
    for item in data.get("trains") or []:
        if not isinstance(item, dict):
            continue
        trains.append({
            "train_number": item.get("train_number"),
            "train_name": item.get("train_name") or item.get("extended_train_name"),
            "source_station_code": item.get("source_station_code"),
            "source_station_name": item.get("source_station_name"),
            "destination_station_code": item.get("destination_station_code"),
            "destination_station_name": item.get("destination_station_name"),
            "train_type": item.get("train_type"),
            "start_date": item.get("start_date"),
            "stop_type": item.get("stop_type"),
            "status": item.get("status"),
            "scheduled_arrival": item.get("scheduled_arrival"),
            "estimated_arrival": item.get("estimated_arrival"),
            "arrival_delay_minutes": parse_int(item.get("arrival_delay_minutes")),
            "scheduled_departure": item.get("scheduled_departure"),
            "estimated_departure": item.get("estimated_departure"),
            "departure_delay_minutes": parse_int(item.get("departure_delay_minutes")),
            "timing_basis": item.get("timing_basis"),
            "platform_number": item.get("platform_number"),
            "platform_basis": item.get("platform_basis"),
            "current_station_code": item.get("current_station_code"),
            "departed_current_station": item.get("departed_current_station"),
            "cancellation": parse_cancellation(item.get("cancellation")),
            "confidence": item.get("confidence"),
            "last_reported_at": item.get("last_reported_at"),
        })

    return {
        "station_code": data.get("station_code") or requested_station_code,
        "station_name": data.get("station_name"),
        "window_hours": parse_int(data.get("window_hours")) or config.DEFAULT_WINDOW_HOURS,
        "window": data.get("window") if isinstance(data.get("window"), dict) else None,
        "freshness": extract_freshness(data, meta),
        "trains": trains,
    }

def search_stations(raw_query, limit=config.DEFAULT_SEARCH_LIMIT):
    query = validate_search_query(raw_query)
    return cached_fetch(
        f"station_search:{query.lower()}:{limit}",
        config.STATION_SEARCH_CACHE_TTL,
        "/stations/search",
        {"q": query, "limit": limit},
        normalize_station_search,
    )

def get_station_board(raw_station_code, window_hours=config.DEFAULT_WINDOW_HOURS):
    station_code = validate_station_code(raw_station_code)
    hours = validate_window_hours(window_hours)
    return cached_fetch(
        f"station_board:{station_code}:{hours}",
        config.STATION_BOARD_CACHE_TTL,
        f"/stations/{station_code}/live",

        {"window_hours": hours},
        lambda payload: normalize_station_board(payload, station_code),
    )