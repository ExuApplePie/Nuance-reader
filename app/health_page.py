from datetime import datetime
from statistics import median

import streamlit as st

from app import ui
from app.setup import get_app
from app.text import t


def page() -> None:
    store = get_app().store
    st.title(t("health_title"), anchor=False)
    ui.show(t("health_intro"), "muted")
    lookups = store.recent_lookups()
    for row in lookups:
        local = datetime.fromisoformat(row["created_at"]).astimezone()
        row["created_at"] = f"{local:%Y-%m-%d %H:%M:%S}"
        row["seconds"] = round(row["seconds"], 1)
    if not lookups:
        st.caption(t("health_empty"))
        return

    finished = [row for row in lookups if row["status"] == "finished"]
    judged = [row for row in lookups if row["verdict"]]
    wrong = [row for row in judged if row["verdict"] == "wrong"]
    total, answered, time, marked = st.columns(4)
    total.metric(t("lookups"), len(lookups))
    answered.metric(t("answered"), f"{len(finished) / len(lookups):.0%}")
    time.metric(
        t("typical_time"),
        f"{median(row['seconds'] for row in finished):.1f} s" if finished else "-",
    )
    marked.metric(t("marked_wrong"), f"{len(wrong) / len(judged):.0%}" if judged else "-")

    st.subheader(t("recent"), anchor=False)
    shown = ("created_at", "mode", "status", "failure", "model", "seconds", "verdict")
    st.dataframe([{key: row[key] for key in shown} for row in lookups[:20]], hide_index=True)

    st.subheader(t("report"), anchor=False)
    st.caption(t("report_note"))
    rows = {row["trace_id"]: row for row in lookups[:20]}
    trace_id = st.selectbox(
        t("report"),
        rows,
        format_func=lambda i: f"{rows[i]['created_at']} {rows[i]['failure'] or 'ok'}",
        label_visibility="collapsed",
    )
    st.code(store.report(trace_id), language="json")
