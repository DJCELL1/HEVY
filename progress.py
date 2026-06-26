import pandas as pd
from datetime import datetime, timezone


def _epley(weight_kg: float, reps: int) -> float:
    return weight_kg * (1 + reps / 30)


def workouts_to_df(workouts: list[dict], template_map: dict) -> pd.DataFrame:
    """Flatten workouts into a set-level dataframe.
    template_map: {exercise_template_id: template_dict}
    """
    rows = []
    for w in workouts:
        raw_date = w.get("start_time", "")
        try:
            date = datetime.fromisoformat(raw_date.replace("Z", "+00:00")).date()
        except Exception:
            date = None

        for ex in w.get("exercises", []):
            tmpl_id = ex.get("exercise_template_id", "")
            tmpl = template_map.get(tmpl_id, {})
            muscle = tmpl.get("primary_muscle_group", "Unknown")
            ex_title = ex.get("title") or tmpl.get("title", "Unknown")

            for s in ex.get("sets", []):
                set_type = s.get("type", "normal")
                weight = s.get("weight_kg")
                reps = s.get("reps")

                volume = None
                est_1rm = None
                if weight is not None and reps is not None:
                    volume = weight * reps
                    est_1rm = _epley(weight, reps)

                rows.append(
                    {
                        "date": date,
                        "workout": w.get("title", ""),
                        "exercise": ex_title,
                        "muscle": muscle,
                        "set_type": set_type,
                        "weight_kg": weight,
                        "reps": reps,
                        "volume": volume,
                        "est_1rm": est_1rm,
                    }
                )

    df = pd.DataFrame(rows)
    if not df.empty:
        df["date"] = pd.to_datetime(df["date"])
    return df


def working_sets(df: pd.DataFrame) -> pd.DataFrame:
    """Exclude warmup sets."""
    if df.empty:
        return df
    return df[df["set_type"] != "warmup"].copy()


def volume_per_session(df: pd.DataFrame) -> pd.DataFrame:
    ws = working_sets(df)
    if ws.empty:
        return pd.DataFrame(columns=["date", "volume"])
    return (
        ws.groupby("date")["volume"]
        .sum()
        .reset_index()
        .sort_values("date")
    )


def weekly_sets_by_muscle(df: pd.DataFrame) -> pd.DataFrame:
    ws = working_sets(df)
    if ws.empty:
        return pd.DataFrame()
    ws = ws.copy()
    ws["week"] = ws["date"].dt.to_period("W").apply(lambda p: p.start_time)
    return (
        ws.groupby(["week", "muscle"])
        .size()
        .reset_index(name="sets")
        .sort_values("week")
    )


def lift_progression(df: pd.DataFrame, exercise: str) -> pd.DataFrame:
    ws = working_sets(df)
    if ws.empty:
        return pd.DataFrame()
    ex_df = ws[ws["exercise"] == exercise].copy()
    if ex_df.empty:
        return pd.DataFrame()
    return (
        ex_df.groupby("date")
        .agg(top_weight=("weight_kg", "max"), best_1rm=("est_1rm", "max"))
        .reset_index()
        .sort_values("date")
    )


def best_lifts_summary(df: pd.DataFrame) -> str:
    ws = working_sets(df)
    if ws.empty:
        return ""
    best = (
        ws.dropna(subset=["est_1rm"])
        .groupby("exercise")["est_1rm"]
        .max()
        .sort_values(ascending=False)
        .head(15)
    )
    lines = [f"- {ex}: {rm:.1f} kg estimated 1RM" for ex, rm in best.items()]
    return "\n".join(lines)
