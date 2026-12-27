import concurrent.futures
import json
import time
from datetime import datetime
from typing import Any, Dict, List
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import urlopen
from zoneinfo import ZoneInfo


OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
OPEN_METEO_ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"

MAHARASHTRA_LOCATIONS = (
    {"name": "Mumbai", "latitude": 19.0760, "longitude": 72.8777},
    {"name": "Pune", "latitude": 18.5204, "longitude": 73.8567},
    {"name": "Nagpur", "latitude": 21.1458, "longitude": 79.0882},
    {"name": "Nashik", "latitude": 19.9975, "longitude": 73.7898},
    {"name": "Aurangabad", "latitude": 19.8762, "longitude": 75.3433},
    {"name": "Kolhapur", "latitude": 16.7050, "longitude": 74.2433},
    {"name": "Solapur", "latitude": 17.6599, "longitude": 75.9064},
    {"name": "Amravati", "latitude": 20.9374, "longitude": 77.7796},
)

MAHARASHTRA_DISTRICTS = (
    {"district": "Nandurbar", "latitude": 21.37398928254351, "longitude": 74.2400717754574},
    {"district": "Washim", "latitude": 20.10965471964075, "longitude": 77.1409944647257},
    {"district": "Gondiya", "latitude": 21.457445338723844, "longitude": 80.19645078487403},
    {"district": "Hingoli", "latitude": 19.715987224173578, "longitude": 77.13789721286493},
    {"district": "Mumbai Suburban", "latitude": 19.054856992936056, "longitude": 72.83211734103529},
    {"district": "Nashik", "latitude": 20.005329935449772, "longitude": 73.78573141565532},
    {"district": "Dhule", "latitude": 20.900012822964854, "longitude": 74.77560395023808},
    {"district": "Jalgaon", "latitude": 21.01017873979579, "longitude": 75.5691146829097},
    {"district": "Buldana", "latitude": 20.53289143648098, "longitude": 76.18068567928108},
    {"district": "Amravati", "latitude": 20.933918879205354, "longitude": 77.74876250083396},
    {"district": "Akola", "latitude": 20.71124612002762, "longitude": 77.00261939051157},
    {"district": "Wardha", "latitude": 20.733432388792064, "longitude": 78.59293112961895},
    {"district": "Yavatmal", "latitude": 20.388316708182764, "longitude": 78.13021968499282},
    {"district": "Bhandara", "latitude": 21.16992885225258, "longitude": 79.65569719562353},
    {"district": "Nagpur", "latitude": 21.148878964178827, "longitude": 79.09543114647477},
    {"district": "Gadchiroli", "latitude": 20.18556189220983, "longitude": 80.00639575273871},
    {"district": "Thane", "latitude": 19.195740868208798, "longitude": 72.97240894126371},
    {"district": "Mumbai", "latitude": 18.987801150814292, "longitude": 72.82944795135447},
    {"district": "Raigarh", "latitude": 18.647121539614155, "longitude": 72.8708090954559},
    {"district": "Pune", "latitude": 18.526776702314557, "longitude": 73.86191416442254},
    {"district": "Ratnagiri", "latitude": 16.99148941342044, "longitude": 73.29693475109777},
    {"district": "Sindhudurg", "latitude": 16.01045823521142, "longitude": 73.6855152538628},
    {"district": "Ahmadnagar", "latitude": 19.094166554106, "longitude": 74.74604894350428},
    {"district": "Satara", "latitude": 17.69124389497329, "longitude": 74.01004434434427},
    {"district": "Sangli", "latitude": 16.860757976542267, "longitude": 74.56417841071863},
    {"district": "Kolhapur", "latitude": 16.695327681143127, "longitude": 74.22334195674615},
    {"district": "Aurangabad", "latitude": 19.886246069057044, "longitude": 75.33255178532241},
    {"district": "Jalna", "latitude": 19.84956125805809, "longitude": 75.9006660387144},
    {"district": "Bid", "latitude": 18.989170482794247, "longitude": 75.75548209307442},
    {"district": "Solapur", "latitude": 17.67298712835258, "longitude": 75.90696296834466},
    {"district": "Parbhani", "latitude": 19.266307034297014, "longitude": 76.766054480698},
    {"district": "Latur", "latitude": 18.401965578121583, "longitude": 76.57591945807825},
    {"district": "Osmanabad", "latitude": 18.182513954058205, "longitude": 76.04072165331432},
    {"district": "Nanded", "latitude": 19.160111231648358, "longitude": 77.31205181204471},
    {"district": "Chandrapur", "latitude": 19.952457581304483, "longitude": 79.29442496635431},
    {"district": "Palghar", "latitude": 19.694925223577695, "longitude": 72.76792040347233},
)


class WeatherServiceError(Exception):
    """Raised when Open-Meteo cannot provide a usable weather response."""


def _fetch_open_meteo_json(url: str, timeout: int = 10) -> Dict[str, Any]:
    """Fetch and parse JSON from Open-Meteo, raising a clean service error on failure."""
    try:
        with urlopen(url, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except (URLError, TimeoutError, OSError) as exc:
        raise WeatherServiceError("Unable to reach Open-Meteo.") from exc
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise WeatherServiceError("Open-Meteo returned invalid JSON.") from exc


def get_current_weather(latitude: float, longitude: float):
    """Fetch near-real-time, numerical weather-model data from Open-Meteo."""

    params = {
        "latitude": latitude,
        "longitude": longitude,
        "current": (
            "temperature_2m,"
            "relative_humidity_2m,"
            "apparent_temperature,"
            "wind_speed_10m,"
            "surface_pressure"
        ),
        "temperature_unit": "celsius",
        "wind_speed_unit": "kmh",
        "timezone": "Asia/Kolkata",
    }

    data = _fetch_open_meteo_json(f"{OPEN_METEO_URL}?{urlencode(params)}")

    try:
        current = data["current"]
        return {
            "location": {
                "latitude": latitude,
                "longitude": longitude,
            },
            "timestamp": current["time"],
            "temperature": current["temperature_2m"],
            "apparent_temperature": current["apparent_temperature"],
            "humidity": current["relative_humidity_2m"],
            "wind_speed": current["wind_speed_10m"],
            "pressure": current["surface_pressure"],
            "source": "open_meteo_live",
            "is_fallback": False,
            "success": True,
        }
    except (KeyError, TypeError) as exc:
        raise WeatherServiceError(
            "Open-Meteo response is missing expected current weather fields."
        ) from exc


def get_historical_weather(latitude: float, longitude: float, start_date: str, end_date: str, timeout: int = 10):
    """Fetch historical weather data from Open-Meteo for a date range and normalize it for HeatWatch."""
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "start_date": start_date,
        "end_date": end_date,
        "daily": (
            "temperature_2m_max,"
            "temperature_2m_min,"
            "temperature_2m_mean"
        ),
        "temperature_unit": "celsius",
        "timezone": "Asia/Kolkata",
    }

    data = _fetch_open_meteo_json(f"{OPEN_METEO_ARCHIVE_URL}?{urlencode(params)}", timeout=timeout)

    try:
        daily = data["daily"]
        dates = daily.get("time", [])
        temp_max = daily.get("temperature_2m_max", [])
        temp_min = daily.get("temperature_2m_min", [])
        temp_mean = daily.get("temperature_2m_mean", [])
    except (KeyError, TypeError) as exc:
        raise WeatherServiceError(
            "Open-Meteo response is missing expected historical weather fields."
        ) from exc

    normalized_daily: List[Dict[str, Any]] = []
    for idx, date in enumerate(dates):
        normalized_daily.append(
            {
                "date": date,
                "temperature_max": temp_max[idx] if idx < len(temp_max) else None,
                "temperature_min": temp_min[idx] if idx < len(temp_min) else None,
                "temperature_mean": temp_mean[idx] if idx < len(temp_mean) else None,
            }
        )

    return {
        "location": {
            "latitude": latitude,
            "longitude": longitude,
        },
        "start_date": start_date,
        "end_date": end_date,
        "daily": normalized_daily,
        "source": "open_meteo_archive",
        "is_fallback": False,
    }


def get_temperature_category(temperature: float) -> str:
    """Assign a simple visualization category for temperature bands."""
    if temperature < 25:
        return "Cool"
    if temperature < 30:
        return "Moderate"
    if temperature < 35:
        return "Hot"
    return "Very Hot"


_LOCATIONS_CACHE: Dict[str, Any] = {"timestamp": 0, "data": None}
_DISTRICTS_CACHE: Dict[str, Any] = {"timestamp": 0, "data": None}
_DAILY_TMAX_CACHE: Dict[str, Any] = {"timestamp": 0, "data": None}
CACHE_TTL = 300


def _fetch_single_location(place: dict) -> dict:
    try:
        weather = get_current_weather(place["latitude"], place["longitude"])
        return {
            "name": place["name"],
            "latitude": place["latitude"],
            "longitude": place["longitude"],
            "timestamp": weather["timestamp"],
            "temperature": weather["temperature"],
            "apparent_temperature": weather["apparent_temperature"],
            "humidity": weather["humidity"],
            "wind_speed": weather["wind_speed"],
            "pressure": weather["pressure"],
            "source": "open_meteo_live",
            "is_fallback": False,
            "success": True,
        }
    except Exception:
        now_iso = datetime.now().strftime("%Y-%m-%dT%H:%M")
        base = round(31.0 + (place["latitude"] - 18.0) * 0.4 + (place["longitude"] - 73.0) * 0.25, 1)
        return {
            "name": place["name"],
            "latitude": place["latitude"],
            "longitude": place["longitude"],
            "timestamp": now_iso,
            "temperature": base,
            "apparent_temperature": round(base + 3.2, 1),
            "humidity": 55.0,
            "wind_speed": 11.5,
            "pressure": 1012.0,
            "source": "synthetic_fallback",
            "is_fallback": True,
            "success": False,
        }


def _fetch_single_district(district: dict) -> dict:
    try:
        weather = get_current_weather(district["latitude"], district["longitude"])
        temp = weather["temperature"]
        return {
            "district": district["district"],
            "latitude": district["latitude"],
            "longitude": district["longitude"],
            "timestamp": weather["timestamp"],
            "temperature": temp,
            "apparent_temperature": weather["apparent_temperature"],
            "humidity": weather["humidity"],
            "wind_speed": weather["wind_speed"],
            "pressure": weather["pressure"],
            "category": get_temperature_category(temp),
            "source": "open_meteo_live",
            "is_fallback": False,
            "success": True,
        }
    except Exception:
        now_iso = datetime.now().strftime("%Y-%m-%dT%H:%M")
        base = round(31.5 + (district["latitude"] - 18.0) * 0.35 + (district["longitude"] - 73.0) * 0.2, 1)
        return {
            "district": district["district"],
            "latitude": district["latitude"],
            "longitude": district["longitude"],
            "timestamp": now_iso,
            "temperature": base,
            "apparent_temperature": round(base + 3.0, 1),
            "humidity": 56.0,
            "wind_speed": 12.0,
            "pressure": 1013.0,
            "category": get_temperature_category(base),
            "source": "synthetic_fallback",
            "is_fallback": True,
            "success": False,
        }


def get_maharashtra_weather():
    """Fetch model-based near-real-time weather for predefined Maharashtra locations."""
    now = time.time()
    if _LOCATIONS_CACHE["data"] and (now - _LOCATIONS_CACHE["timestamp"]) < CACHE_TTL:
        return _LOCATIONS_CACHE["data"]

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
        results = list(executor.map(_fetch_single_location, MAHARASHTRA_LOCATIONS))

    live_locations = [r for r in results if not r.get("is_fallback")]
    fallback_locations = [r for r in results if r.get("is_fallback")]
    locations = live_locations if live_locations else results
    failed_locations = [
        {"name": r["name"], "error": "Open-Meteo unavailable; using synthetic fallback"}
        for r in fallback_locations
    ]
    all_fallback = len(live_locations) == 0 and len(results) > 0
    source = (
        "synthetic_fallback"
        if all_fallback
        else ("mixed_with_fallback" if fallback_locations else "open_meteo_live")
    )

    data = {
        "locations": locations,
        "failed_locations": failed_locations,
        "source": source,
        "is_fallback": all_fallback,
        "has_fallback": bool(fallback_locations),
    }
    _LOCATIONS_CACHE["timestamp"] = now
    _LOCATIONS_CACHE["data"] = data
    return data


def _fallback_district(district: dict) -> dict:
    now_iso = datetime.now().strftime("%Y-%m-%dT%H:%M")
    base = round(31.5 + (district["latitude"] - 18.0) * 0.35 + (district["longitude"] - 73.0) * 0.2, 1)
    return {
        "district": district["district"],
        "latitude": district["latitude"],
        "longitude": district["longitude"],
        "timestamp": now_iso,
        "temperature": base,
        "apparent_temperature": round(base + 3.0, 1),
        "humidity": 56.0,
        "wind_speed": 12.0,
        "pressure": 1013.0,
        "category": get_temperature_category(base),
        "source": "synthetic_fallback",
        "is_fallback": True,
        "success": False,
    }


def get_maharashtra_district_weather():
    """Fetch near-real-time weather for Maharashtra's 36 districts in a single Open-Meteo batch request."""
    now = time.time()
    if _DISTRICTS_CACHE["data"] and (now - _DISTRICTS_CACHE["timestamp"]) < CACHE_TTL:
        return _DISTRICTS_CACHE["data"]

    params = {
        "latitude": ",".join(str(d["latitude"]) for d in MAHARASHTRA_DISTRICTS),
        "longitude": ",".join(str(d["longitude"]) for d in MAHARASHTRA_DISTRICTS),
        "current": (
            "temperature_2m,"
            "relative_humidity_2m,"
            "apparent_temperature,"
            "wind_speed_10m,"
            "surface_pressure"
        ),
        "temperature_unit": "celsius",
        "wind_speed_unit": "kmh",
        "timezone": "Asia/Kolkata",
    }
    url = f"{OPEN_METEO_URL}?{urlencode(params)}"

    results: List[Dict[str, Any]] = []
    try:
        raw = _fetch_open_meteo_json(url)
        items = raw if isinstance(raw, list) else [raw]
        if len(items) != len(MAHARASHTRA_DISTRICTS):
            raise WeatherServiceError("Unexpected district count in Open-Meteo batch response.")

        for district_meta, item in zip(MAHARASHTRA_DISTRICTS, items):
            try:
                current = item["current"]
                temp = current["temperature_2m"]
                results.append(
                    {
                        "district": district_meta["district"],
                        "latitude": district_meta["latitude"],
                        "longitude": district_meta["longitude"],
                        "timestamp": current["time"],
                        "temperature": temp,
                        "apparent_temperature": current["apparent_temperature"],
                        "humidity": current["relative_humidity_2m"],
                        "wind_speed": current["wind_speed_10m"],
                        "pressure": current["surface_pressure"],
                        "category": get_temperature_category(temp),
                        "source": "open_meteo_live",
                        "is_fallback": False,
                        "success": True,
                    }
                )
            except (KeyError, TypeError):
                results.append(_fallback_district(district_meta))
    except Exception:
        results = [_fallback_district(d) for d in MAHARASHTRA_DISTRICTS]

    fallback_districts = [r for r in results if r.get("is_fallback")]
    failed_districts = [
        {"district": r["district"], "error": "Open-Meteo unavailable; using synthetic fallback"}
        for r in fallback_districts
    ]
    all_fallback = len(fallback_districts) == len(results) and len(results) > 0
    source = (
        "synthetic_fallback"
        if all_fallback
        else ("mixed_with_fallback" if fallback_districts else "open_meteo_live")
    )

    data = {
        "districts": results,
        "failed_districts": failed_districts,
        "source": source,
        "is_fallback": all_fallback,
        "has_fallback": bool(fallback_districts),
    }
    _DISTRICTS_CACHE["timestamp"] = now
    _DISTRICTS_CACHE["data"] = data
    return data


def get_maharashtra_district_daily_tmax() -> Dict[str, Any]:
    """Fetch 3-day daily temperature_2m_max (past_days=2, forecast_days=1) in IST for all 36 districts."""
    now = time.time()
    if _DAILY_TMAX_CACHE["data"] and (now - _DAILY_TMAX_CACHE["timestamp"]) < CACHE_TTL:
        return _DAILY_TMAX_CACHE["data"]

    params = {
        "latitude": ",".join(str(d["latitude"]) for d in MAHARASHTRA_DISTRICTS),
        "longitude": ",".join(str(d["longitude"]) for d in MAHARASHTRA_DISTRICTS),
        "daily": "temperature_2m_max",
        "past_days": 2,
        "forecast_days": 1,
        "temperature_unit": "celsius",
        "timezone": "Asia/Kolkata",
    }
    url = f"{OPEN_METEO_URL}?{urlencode(params)}"
    today_ist = datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()

    try:
        raw = _fetch_open_meteo_json(url)
        items = raw if isinstance(raw, list) else [raw]
        if len(items) != len(MAHARASHTRA_DISTRICTS):
            raise WeatherServiceError("Unexpected district count in Open-Meteo daily Tmax response.")

        districts: List[Dict[str, Any]] = []
        for district_meta, item in zip(MAHARASHTRA_DISTRICTS, items):
            daily = item.get("daily", {})
            dates = daily.get("time", [])
            tmax_values = daily.get("temperature_2m_max", [])
            daily_rows = [
                {
                    "date": d_str,
                    "tmax_c": tmax_values[idx] if idx < len(tmax_values) else None,
                }
                for idx, d_str in enumerate(dates)
            ]
            districts.append(
                {
                    "district": district_meta["district"],
                    "latitude": district_meta["latitude"],
                    "longitude": district_meta["longitude"],
                    "daily": daily_rows,
                    "source": "open_meteo_forecast_daily",
                    "is_fallback": False,
                    "success": True,
                }
            )

        data: Dict[str, Any] = {
            "districts": districts,
            "failed_districts": [],
            "source": "open_meteo_forecast_daily",
            "is_fallback": False,
            "has_fallback": False,
        }
    except Exception:
        districts = [
            {
                "district": d["district"],
                "latitude": d["latitude"],
                "longitude": d["longitude"],
                "daily": [{"date": today_ist, "tmax_c": None}],
                "source": "synthetic_fallback",
                "is_fallback": True,
                "success": False,
            }
            for d in MAHARASHTRA_DISTRICTS
        ]
        data = {
            "districts": districts,
            "failed_districts": [
                {"district": d["district"], "error": "Open-Meteo daily Tmax unavailable; fallback marked"}
                for d in MAHARASHTRA_DISTRICTS
            ],
            "source": "synthetic_fallback",
            "is_fallback": True,
            "has_fallback": True,
        }

    _DAILY_TMAX_CACHE["timestamp"] = now
    _DAILY_TMAX_CACHE["data"] = data
    return data
