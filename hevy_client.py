import requests
import streamlit as st
from config import HEVY_BASE_URL, TEMPLATES_TTL, WORKOUTS_TTL, MEASUREMENTS_TTL


def _headers(api_key: str) -> dict:
    return {
        "api-key": api_key,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }


@st.cache_data(ttl=TEMPLATES_TTL)
def fetch_templates(api_key: str) -> list[dict]:
    templates = []
    page = 1
    while True:
        r = requests.get(
            f"{HEVY_BASE_URL}/v1/exercise_templates",
            headers=_headers(api_key),
            params={"page": page, "pageSize": 100},
            timeout=15,
        )
        r.raise_for_status()
        data = r.json()
        templates.extend(data.get("exercise_templates", []))
        if page >= data.get("page_count", 1):
            break
        page += 1
    return templates


@st.cache_data(ttl=WORKOUTS_TTL)
def fetch_workouts(api_key: str, max_pages: int = 20) -> list[dict]:
    workouts = []
    page = 1
    while page <= max_pages:
        r = requests.get(
            f"{HEVY_BASE_URL}/v1/workouts",
            headers=_headers(api_key),
            params={"page": page, "pageSize": 10},
            timeout=15,
        )
        r.raise_for_status()
        data = r.json()
        workouts.extend(data.get("workouts", []))
        if page >= data.get("page_count", 1):
            break
        page += 1
    return workouts


@st.cache_data(ttl=MEASUREMENTS_TTL)
def fetch_measurements(api_key: str) -> list[dict]:
    measurements = []
    page = 1
    while True:
        r = requests.get(
            f"{HEVY_BASE_URL}/v1/body_measurements",
            headers=_headers(api_key),
            params={"page": page, "pageSize": 10},
            timeout=15,
        )
        r.raise_for_status()
        data = r.json()
        measurements.extend(data.get("body_measurements", []))
        if page >= data.get("page_count", 1):
            break
        page += 1
    return measurements


def create_routine_folder(api_key: str, title: str) -> dict:
    r = requests.post(
        f"{HEVY_BASE_URL}/v1/routine_folders",
        headers=_headers(api_key),
        json={"routine_folder": {"title": title}},
        timeout=15,
    )
    r.raise_for_status()
    return r.json()


def create_routine(api_key: str, routine_payload: dict) -> tuple[dict, str]:
    """Try with rep_range first, then without. Returns (response_json, method)."""
    r = requests.post(
        f"{HEVY_BASE_URL}/v1/routines",
        headers=_headers(api_key),
        json=routine_payload,
        timeout=15,
    )
    if r.status_code == 201:
        return r.json(), "with rep_range"

    # Strip rep_range and set reps to low end
    import copy
    fallback = copy.deepcopy(routine_payload)
    for ex in fallback.get("routine", {}).get("exercises", []):
        for s in ex.get("sets", []):
            rr = s.pop("rep_range", None)
            if rr and s.get("reps") is None:
                s["reps"] = rr.get("start", 8)

    r2 = requests.post(
        f"{HEVY_BASE_URL}/v1/routines",
        headers=_headers(api_key),
        json=fallback,
        timeout=15,
    )
    if r2.status_code == 201:
        return r2.json(), "without rep_range (fallback)"

    r2.raise_for_status()
    return r2.json(), "unknown"


def log_measurement(api_key: str, payload: dict) -> tuple[bool, str]:
    """Returns (success, message). Handles 409 gracefully."""
    r = requests.post(
        f"{HEVY_BASE_URL}/v1/body_measurements",
        headers=_headers(api_key),
        json=payload,
        timeout=15,
    )
    if r.status_code in (200, 201):
        return True, "Measurement logged."
    if r.status_code == 409:
        return False, "An entry for that date already exists."
    r.raise_for_status()
    return False, "Unknown error."


def clear_caches():
    fetch_templates.clear()
    fetch_workouts.clear()
    fetch_measurements.clear()
