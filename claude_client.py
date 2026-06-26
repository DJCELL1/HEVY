import json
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
- Do not include any text outside the JSON object."""


def generate_routines(
    api_key: str,
    model: str,
    user_brief: str,
    context: str = "",
    max_tokens: int = 4000,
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

    r = requests.post(ANTHROPIC_URL, headers=headers, json=body, timeout=60)
    r.raise_for_status()
    data = r.json()

    raw = "".join(
        block["text"] for block in data.get("content", []) if block.get("type") == "text"
    )

    # Strip markdown fences if present
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[-1]
        raw = raw.rsplit("```", 1)[0]
    raw = raw.strip()

    return json.loads(raw)
