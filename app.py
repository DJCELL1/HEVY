import streamlit as st
import pandas as pd
from datetime import date, timedelta

from config import get_hevy_key, get_anthropic_key, MODELS, DEFAULT_MODEL
from hevy_client import (
    fetch_templates,
    fetch_workouts,
    fetch_measurements,
    create_routine_folder,
    create_routine,
    log_measurement,
    clear_caches,
)
from claude_client import generate_routines
from matching import build_index, match_exercise
from progress import (
    workouts_to_df,
    volume_per_session,
    weekly_sets_by_muscle,
    lift_progression,
    best_lifts_summary,
)

st.set_page_config(page_title="Hevy Coach", page_icon="🏋️", layout="wide")

# ---------------------------------------------------------------------------
# Sidebar – key management & settings
# ---------------------------------------------------------------------------
st.sidebar.title("Hevy Coach 🏋️")

hevy_key = get_hevy_key()
anthropic_key = get_anthropic_key()

if not hevy_key:
    hevy_key = st.sidebar.text_input(
        "Hevy API Key", type="password", key="sidebar_hevy_key"
    )
if not anthropic_key:
    anthropic_key = st.sidebar.text_input(
        "Anthropic API Key", type="password", key="sidebar_anthropic_key"
    )

st.sidebar.markdown("---")

# Connection status
hevy_ok = bool(hevy_key)
anthropic_ok = bool(anthropic_key)
st.sidebar.markdown(
    f"Hevy API: {'✅ connected' if hevy_ok else '❌ key missing'}"
)
st.sidebar.markdown(
    f"Claude API: {'✅ connected' if anthropic_ok else '❌ key missing'}"
)

model = st.sidebar.selectbox(
    "Claude model",
    MODELS,
    index=MODELS.index(DEFAULT_MODEL),
)

if st.sidebar.button("Clear cached data"):
    clear_caches()
    st.sidebar.success("Cache cleared.")

# ---------------------------------------------------------------------------
# Guard: require both keys before rendering any tab content
# ---------------------------------------------------------------------------
if not hevy_ok or not anthropic_ok:
    st.warning(
        "Add your **Hevy API Key** and **Anthropic API Key** in the sidebar to get started. "
        "You can also set them as `HEVY_API_KEY` and `ANTHROPIC_API_KEY` environment variables "
        "or in `.streamlit/secrets.toml`."
    )
    st.stop()

# ---------------------------------------------------------------------------
# Shared data load
# ---------------------------------------------------------------------------
with st.spinner("Loading exercise templates…"):
    try:
        templates = fetch_templates(hevy_key)
    except Exception as e:
        st.error(f"Failed to load templates: {e}")
        st.stop()

template_index = build_index(templates)
template_map = {t["id"]: t for t in templates}

# ---------------------------------------------------------------------------
# Tabs
# ---------------------------------------------------------------------------
tab_gen, tab_prog, tab_body = st.tabs(
    ["Generate Routines", "Progress", "Body Measurements"]
)

# ===========================================================================
# TAB 1 – Generate Routines
# ===========================================================================
with tab_gen:
    st.header("Generate Training Routines")

    DEFAULT_BRIEF = (
        "5 day split. Priorities: chest, shoulders, biceps, triceps, traps. "
        "Hit each priority twice a week, back and legs once. "
        "Push / pull / legs / delts+traps / arms. "
        "6-15 rep ranges depending on the lift."
    )

    brief = st.text_area("Training brief", value=DEFAULT_BRIEF, height=120)

    use_history = st.checkbox(
        "Include recent best lifts as context for Claude", value=True
    )

    if st.button("Generate routines", type="primary"):
        context_str = ""
        if use_history:
            with st.spinner("Fetching recent workouts for context…"):
                try:
                    raw_workouts = fetch_workouts(hevy_key, max_pages=10)
                    df_all = workouts_to_df(raw_workouts, template_map)
                    context_str = best_lifts_summary(df_all)
                except Exception as e:
                    st.warning(f"Could not load workout history: {e}")

        with st.spinner("Asking Claude…"):
            try:
                result = generate_routines(
                    api_key=anthropic_key,
                    model=model,
                    user_brief=brief,
                    context=context_str,
                )
            except Exception as e:
                st.error(f"Claude call failed: {e}")
                st.stop()

        routines = result.get("routines", [])
        if not routines:
            st.warning("Claude returned no routines. Try rephrasing the brief.")
            st.stop()

        st.success(f"Got {len(routines)} routine(s) from Claude.")
        st.session_state["generated_routines"] = routines

    # -----------------------------------------------------------------------
    # Preview + push
    # -----------------------------------------------------------------------
    if "generated_routines" in st.session_state:
        routines = st.session_state["generated_routines"]

        CONF_COLOUR = {"exact": "🟢", "fuzzy": "🟡", "miss": "🔴"}

        for routine in routines:
            st.subheader(routine.get("title", "Untitled"))
            if routine.get("notes"):
                st.caption(routine["notes"])

            rows = []
            for ex in routine.get("exercises", []):
                tmpl, conf = match_exercise(ex["name"], template_index)
                rows.append(
                    {
                        "Exercise (requested)": ex["name"],
                        "Matched to": tmpl["title"] if tmpl else "—",
                        "Conf": CONF_COLOUR.get(conf, ""),
                        "Sets": ex.get("sets", ""),
                        "Reps": f"{ex.get('rep_low')}–{ex.get('rep_high')}",
                        "Rest (s)": ex.get("rest_seconds", ""),
                    }
                )
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

        missed = []
        for routine in routines:
            for ex in routine.get("exercises", []):
                _, conf = match_exercise(ex["name"], template_index)
                if conf == "miss":
                    missed.append(ex["name"])
        if missed:
            st.warning(
                f"The following exercises could not be matched and will be skipped: "
                + ", ".join(set(missed))
            )

        folder_name = st.text_input(
            "Folder name in Hevy", value="Claude Generated"
        )

        if st.button("Push all routines to Hevy", type="primary"):
            # Create folder
            try:
                folder_resp = create_routine_folder(hevy_key, folder_name)
                folder_id = folder_resp.get("id") or folder_resp.get("routine_folder", {}).get("id")
            except Exception as e:
                st.error(f"Could not create folder: {e}")
                st.stop()

            success_count = 0
            for routine in routines:
                exercises_payload = []
                for ex in routine.get("exercises", []):
                    tmpl, conf = match_exercise(ex["name"], template_index)
                    if tmpl is None:
                        continue
                    sets_payload = [
                        {
                            "type": "normal",
                            "weight_kg": None,
                            "reps": None,
                            "distance_meters": None,
                            "duration_seconds": None,
                            "custom_metric": None,
                            "rep_range": {
                                "start": ex.get("rep_low", 8),
                                "end": ex.get("rep_high", 12),
                            },
                        }
                        for _ in range(ex.get("sets", 3))
                    ]
                    exercises_payload.append(
                        {
                            "exercise_template_id": tmpl["id"],
                            "superset_id": None,
                            "rest_seconds": ex.get("rest_seconds", 120),
                            "notes": "",
                            "sets": sets_payload,
                        }
                    )

                if not exercises_payload:
                    st.warning(
                        f"Skipping '{routine.get('title')}' — no matched exercises."
                    )
                    continue

                payload = {
                    "routine": {
                        "title": routine.get("title", "Routine"),
                        "folder_id": folder_id,
                        "notes": routine.get("notes", ""),
                        "exercises": exercises_payload,
                    }
                }

                try:
                    _, method = create_routine(hevy_key, payload)
                    st.success(
                        f"✅ '{routine.get('title')}' pushed ({method})."
                    )
                    success_count += 1
                except Exception as e:
                    st.error(f"❌ '{routine.get('title')}' failed: {e}")

            if success_count:
                clear_caches()
                st.balloons()

# ===========================================================================
# TAB 2 – Progress
# ===========================================================================
with tab_prog:
    st.header("Progress")

    n_workouts = st.slider(
        "Recent workouts to pull", min_value=20, max_value=200, value=50, step=10
    )
    max_pages = (n_workouts // 10) + 1

    with st.spinner("Fetching workouts…"):
        try:
            raw_workouts = fetch_workouts(hevy_key, max_pages=max_pages)
        except Exception as e:
            st.error(f"Failed to fetch workouts: {e}")
            st.stop()

    df = workouts_to_df(raw_workouts, template_map)

    if df.empty:
        st.info("No workout data found.")
        st.stop()

    cutoff = pd.Timestamp.now().normalize() - pd.Timedelta(days=7)
    recent_count = df[df["date"] >= cutoff]["workout"].nunique() if not df.empty else 0

    col1, col2, col3 = st.columns(3)
    col1.metric("Sessions pulled", df["workout"].nunique())
    col2.metric("Sessions last 7 days", recent_count)
    col3.metric(
        "Total volume (kg)",
        f"{df[df['set_type'] != 'warmup']['volume'].sum():,.0f}",
    )

    st.subheader("Volume per session")
    vps = volume_per_session(df)
    if not vps.empty:
        st.bar_chart(vps.set_index("date")["volume"])

    st.subheader("Weekly sets per muscle group (last 28 days)")
    four_weeks_ago = pd.Timestamp.now().normalize() - pd.Timedelta(days=28)
    df_recent = df[df["date"] >= four_weeks_ago]
    wsm = weekly_sets_by_muscle(df_recent)
    if not wsm.empty:
        pivot = wsm.pivot(index="week", columns="muscle", values="sets").fillna(0)
        st.bar_chart(pivot)

    st.subheader("Per-lift progression")
    exercises = sorted(df["exercise"].dropna().unique().tolist())
    if exercises:
        chosen = st.selectbox("Select exercise", exercises)
        prog = lift_progression(df, chosen)
        if not prog.empty:
            st.line_chart(prog.set_index("date")[["top_weight", "best_1rm"]])
        else:
            st.info("No working sets found for this exercise.")

# ===========================================================================
# TAB 3 – Body Measurements
# ===========================================================================
with tab_body:
    st.header("Body Measurements")

    with st.spinner("Fetching measurements…"):
        try:
            measurements = fetch_measurements(hevy_key)
        except Exception as e:
            st.error(f"Failed to fetch measurements: {e}")
            st.stop()

    METRIC_COLS = {
        "weight_kg": "Weight (kg)",
        "chest_cm": "Chest (cm)",
        "left_bicep_cm": "Left Bicep (cm)",
        "right_bicep_cm": "Right Bicep (cm)",
    }

    if measurements:
        mdf = pd.DataFrame(measurements)
        mdf["date"] = pd.to_datetime(mdf.get("date", pd.Series(dtype=str)))
        mdf = mdf.sort_values("date")

        available = [c for c in METRIC_COLS if c in mdf.columns]
        if available:
            chosen_metrics = st.multiselect(
                "Metrics to chart",
                options=available,
                format_func=lambda x: METRIC_COLS[x],
                default=available[:1],
            )
            if chosen_metrics:
                chart_df = mdf.set_index("date")[chosen_metrics]
                chart_df.columns = [METRIC_COLS[c] for c in chosen_metrics]
                st.line_chart(chart_df)

        display_cols = ["date"] + [c for c in METRIC_COLS if c in mdf.columns]
        display_df = mdf[display_cols].rename(columns=METRIC_COLS)
        st.dataframe(display_df.sort_values("date", ascending=False), use_container_width=True, hide_index=True)
    else:
        st.info("No body measurements on record yet.")

    st.subheader("Log new measurement")
    with st.form("log_measurement_form"):
        meas_date = st.date_input("Date", value=date.today())
        weight_kg = st.number_input("Weight (kg)", min_value=0.0, value=0.0, step=0.1)
        chest_cm = st.number_input("Chest (cm)", min_value=0.0, value=0.0, step=0.1)
        left_bicep = st.number_input("Left Bicep (cm)", min_value=0.0, value=0.0, step=0.1)
        right_bicep = st.number_input("Right Bicep (cm)", min_value=0.0, value=0.0, step=0.1)
        submitted = st.form_submit_button("Log measurement")

    if submitted:
        payload: dict = {"date": meas_date.isoformat()}
        if weight_kg > 0:
            payload["weight_kg"] = weight_kg
        if chest_cm > 0:
            payload["chest_cm"] = chest_cm
        if left_bicep > 0:
            payload["left_bicep_cm"] = left_bicep
        if right_bicep > 0:
            payload["right_bicep_cm"] = right_bicep

        ok, msg = log_measurement(hevy_key, payload)
        if ok:
            st.success(msg)
            clear_caches()
            st.rerun()
        else:
            st.error(msg)
