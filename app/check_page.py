import streamlit as st

from app import ui
from app.people_page import summary
from app.setup import get_app
from app.text import t
from engine.models import Draft, DraftResult


def page() -> None:
    app = get_app()
    cards = {card.id: card for card in app.store.cards()[0]}
    left, right = st.columns([5, 7], gap="large")
    with left:
        st.title(t("check_title"), anchor=False)
        st.text_area(t("draft"), key="check_draft", height=110)
        st.text_area(t("intent"), key="check_intent", height=80)
        if cards:
            if st.session_state.get("check_person") not in cards:
                st.session_state.check_person = next(iter(cards))
            st.selectbox(
                t("recipient"), cards, key="check_person", format_func=lambda i: cards[i].name
            )
            about, edit = st.columns([3, 2], vertical_alignment="center")
            about.caption(summary(cards[st.session_state.check_person]))
            if edit.button(t("edit_card"), type="tertiary"):
                st.session_state.open_card = st.session_state.check_person
                ui.go_to("people")
        else:
            st.info(t("need_card"))
            if st.button(t("add_person")):
                ui.go_to("people")
        st.caption(t("private_note"))
        ready = app.engine.private_client is not None
        pressed = st.button(t("check"), type="primary", disabled=not (ready and cards))
    with right, st.container(border=True, key="card_check"):
        if not ready:
            st.info(t("check_not_ready"))
            return
        if pressed:
            check()
        result = st.session_state.get("check_result")
        if result is None:
            st.caption(t("check_empty"))
        elif result.check:
            show_check(result)
        else:
            st.warning(t(f"fail_{result.failure}"))
            if st.button(t("try_again"), disabled=not cards):
                check()
                st.rerun()


def check() -> None:
    state = st.session_state
    text, intent = state.check_draft.strip(), state.check_intent.strip()
    if not text or not intent:
        st.warning(t("need_draft"))
        return
    app = get_app()
    draft = Draft(
        text=text,
        intent=intent,
        recipient_id=state.check_person,
        explain_in=state.language,
        remember=not app.demo,
    )
    with st.spinner(t("asking")):
        state.check_result = app.engine.check_draft(draft)


def show_check(result: DraftResult) -> None:
    check = result.check
    mean, lands = st.columns(2)
    with mean:
        box("mean", t("you_mean"), result.draft.intent)
    with lands:
        box("lands", t("lands_as"), check.landing)
    if check.gap == "none":
        st.success(t("fine"))
    ui.labelled(t("why"), check.reason)
    if check.rewrites:
        st.caption(t("closer"))
        for rewrite in check.rewrites:
            st.code(rewrite, language=None, wrap_lines=True)  # comes with a copy button
    ui.feedback(get_app(), result.lookup_id)


def box(kind: str, label: str, text: str) -> None:
    st.html(
        f'<div class="box {kind}"><div class="label">{ui.safe(label)}</div>'
        f'<div class="big">{ui.safe(text)}</div></div>'
    )
