# Hevy Coach

A local Streamlit app that connects Claude AI with the Hevy workout tracker.

**What it does:**
- **Generate routines** — describe a training split, Claude designs it, preview matched exercises, push to Hevy in one click.
- **Track progress** — volume per session, weekly sets by muscle, per-lift progression and estimated 1RM charts.
- **Log body measurements** — chart and record weight, chest, bicep measurements over time.

## Setup

```bash
pip install -r requirements.txt
```

Copy the example secrets file and add your keys:

```bash
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
# Edit .streamlit/secrets.toml with your real keys
```

Run:

```bash
streamlit run app.py
```

> ⚠️ **Never commit `.streamlit/secrets.toml` or `.env` to version control.** These files are in `.gitignore` for this reason.

## Keys

- `HEVY_API_KEY` — from the Hevy app settings
- `ANTHROPIC_API_KEY` — from [console.anthropic.com](https://console.anthropic.com)

Keys can also be passed as environment variables instead of using `secrets.toml`.
