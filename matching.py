import difflib
import re


def _normalise(title: str) -> str:
    t = title.lower()
    t = t.replace("-", " ")
    t = re.sub(r"\s+", " ", t).strip()
    return t


def build_index(templates: list[dict]) -> dict:
    """Return {normalised_title: template}."""
    index = {}
    for t in templates:
        key = _normalise(t["title"])
        index[key] = t
    return index


def match_exercise(name: str, index: dict) -> tuple[dict | None, str]:
    """Return (template_or_None, confidence).
    confidence is 'exact', 'fuzzy', or 'miss'."""
    norm = _normalise(name)

    if norm in index:
        return index[norm], "exact"

    close = difflib.get_close_matches(norm, index.keys(), n=1, cutoff=0.6)
    if close:
        return index[close[0]], "fuzzy"

    return None, "miss"
