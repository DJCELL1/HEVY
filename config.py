import streamlit as st
import os

HEVY_BASE_URL = "https://api.hevyapp.com"

MODELS = [
    "claude-sonnet-4-6",
    "claude-opus-4-8",
    "claude-haiku-4-5-20251001",
]
DEFAULT_MODEL = "claude-sonnet-4-6"

TEMPLATES_TTL = 600
WORKOUTS_TTL = 300
MEASUREMENTS_TTL = 300


def get_hevy_key() -> str:
    try:
        return st.secrets.get("HEVY_API_KEY", "")
    except Exception:
        return os.environ.get("HEVY_API_KEY", "")


def get_anthropic_key() -> str:
    try:
        return st.secrets.get("ANTHROPIC_API_KEY", "")
    except Exception:
        return os.environ.get("ANTHROPIC_API_KEY", "")
