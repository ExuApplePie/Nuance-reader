import streamlit as st

from app import ui
from app.setup import get_app
from app.text import t
from engine.models import ReadRequest, ReadResult


def page() -> None:
    left, right = st.columns([5, 7], gap="large")
    with left:
        st.title(t("read_title"), anchor=False)
        st.text_area(t("line"), key="read_line", height=110)
        st.text_area(t("before"), key="read_before", height=80)
        st.text_input(t("speaker"), key="read_speaker")
        st.checkbox(t("private"), key="read_private", help=t("private_note"))
        pressed = st.button(t("explain"), type="primary")
    with right, st.container(border=True, key="card_read"):
        if pressed:
            explain()
        result = st.session_state.get("read_result")
        if result is None:
            st.caption(t("read_empty"))
        elif result.reading:
            show_reading(result)
        else:
            show_failure(result)


def explain(extra_context: str = "") -> None:
    state = st.session_state
    text = state.read_line.strip()
    if not text:
        st.warning(t("need_line"))
        return
    app = get_app()
    request = ReadRequest(
        text=text,
        context=[part for part in (state.read_before.strip(), extra_context) if part],
        speaker=state.read_speaker.strip(),
        explain_in=state.language,
        private=state.read_private,
        remember=not app.demo,
    )
    with st.spinner(t("asking")):
        state.read_result = app.engine.read(request)


def show_reading(result: ReadResult) -> None:
    reading = result.reading
    ui.highlight(result.request.text, [phrase.surface for phrase in reading.phrases])
    ui.labelled(t("meaning"), reading.meaning, "big")
    tone, sure = st.columns([3, 2])
    with tone:
        ui.labelled(t("tone"), reading.tone)
    with sure:
        ui.labelled(t("certainty"), t(reading.certainty))

    if reading.certainty == "ambiguous":
        ui.labelled(t("alternatives"), "\n".join(f"・{other}" for other in reading.alternatives))
        with st.form("question"):
            ui.show(reading.question)
            answer = st.text_input(t("answer_question"))
            if st.form_submit_button(t("answer_again")) and answer.strip():
                explain(f"{reading.question} {answer.strip()}")
                st.rerun()

    if reading.phrases:
        ui.phrase_table([(p.surface, p.standard_form or "-", p.meaning) for p in reading.phrases])
    if result.new_phrases:
        with st.container(border=True):
            ui.labelled(t("saved_new"), "、".join(entry.text for entry in result.new_phrases))
            if st.button(t("check_it")):
                ui.go_to("phrases")
    ui.feedback(get_app(), result.lookup_id)


def show_failure(result: ReadResult) -> None:
    """The AI could not help, so show what we know and offer another try."""
    ui.highlight(result.request.text, [])
    st.warning(t(f"fail_{result.failure}"))
    if result.matches:
        st.caption(t("known_phrases"))
        ui.phrase_table([(m.text, m.standard_form or "-", m.meaning) for m in result.matches])
    if result.failure != "not_connected" and st.button(t("try_again")):
        explain()
        st.rerun()
