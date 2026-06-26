import json
import re
import requests

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VERSION = "2023-06-01"

SYSTEM_PROMPT = """You are a strength and hypertrophy programming assistant.
Output ONLY valid JSON matching this exact schema — no explanation, no markdown fences:

{
  "routines": [
    {
      "title": "string",
      "notes": "short cue",
      "exercises": [
        {
          "name": "Exercise Name (Equipment)",
          "sets": 4,
          "rep_low": 6,
          "rep_high": 10,
          "rest_seconds": 120
        }
      ]
    }
  ]
}

Rules:
- Use standard Hevy exercise names with equipment in parentheses, e.g. "Bench Press (Barbell)", "Curl (Dumbbell)".
- Rest 120-180s for heavy compounds, 60-90s for isolation work.
- 5-8 exercises per routine.
- Honour the user's stated priorities and structure exactly.
- Do not include any text outside the JSON object.
- Keep notes short (under 10 words) to avoid truncation."""


def _extract_json(raw: str) -> str:
    """Strip markdown fences, then extract the first complete {...} block."""
    raw = raw.strip()

    # Strip ```json ... ``` or ``` ... ``` fences
    if raw.startswith("```"):
        raw = re.sub(r"^```[a-z]*\n?", "", raw)
        raw = re.sub(r"\n?```$", "", raw)
        raw = raw.strip()

    # Find the outermost { ... } in case Claude added any preamble
    start = raw.find("{")
    if start == -1:
        return raw

    depth = 0
    for i, ch in enumerate(raw[start:], start):
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return raw[start : i + 1]

    # Brace never closed — return everything from first { and let json.loads report the error
    return raw[start:]


def generate_routines(
    api_key: str,
    model: str,
    user_brief: str,
    context: str = "",
    max_tokens: int = 8000,
) -> dict:
    user_content = user_brief
    if context:
        user_content = f"{user_brief}\n\nRecent best lifts context:\n{context}"

    headers = {
        "x-api-key": api_key,
        "anthropic-version": ANTHROPIC_VERSION,
        "content-type": "application/json",
    }
    body = {
        "model": model,
        "max_tokens": max_tokens,
        "system": SYSTEM_PROMPT,
        "messages": [{"role": "user", "content": user_content}],
    }

    r = requests.post(ANTHROPIC_URL, headers=headers, json=body, timeout=90)
    r.raise_for_status()
    data = r.json()

    # Check stop reason — warn if truncated
    stop_reason = data.get("stop_reason", "")

    raw = "".join(
        block["text"] for block in data.get("content", []) if block.get("type") == "text"
    )

    extracted = _extract_json(raw)

    try:
        result = json.loads(extracted)
    except json.JSONDecodeError as e:
        # Surface enough of the raw response to diagnose without leaking keys
        preview = raw[:500] + ("…" if len(raw) > 500 else "")
        raise ValueError(
            f"Claude returned invalid JSON ({e}). "
            f"Stop reason: '{stop_reason}'. "
            f"Raw response preview:\n{preview}"
        ) from e

    if stop_reason == "max_tokens":
        raise ValueError(
            "Claude's response was cut off (hit max_tokens). "
            "Try a shorter brief or switch to a model with larger output capacity."
        )

    return result
