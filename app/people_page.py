import streamlit as st

from app import ui
from app.setup import get_app
from app.text import t
from parts.store import Card

# Each choice on the card, and the label for each value.
CHOICES = {
    "closeness": {"close": "close", "friendly": "friendly", "not_close": "not_close"},
    "senior": {"them": "them", "same": "same", "me": "me"},
    "register": {"casual": "casual", "polite": "polite", "formal": "formal"},
    "jokes": {"teasing": "teasing", "light": "light", "avoid": "avoid_jokes"},
}
TEMPLATES = {
    "friend": ("close", "same", "casual", "teasing"),
    "coworker": ("friendly", "same", "polite", "light"),
    "boss": ("not_close", "them", "polite", "avoid"),
    "teacher": ("friendly", "them", "polite", "light"),
}


def summary(card: Card) -> str:
    senior = {"them": "them_short", "same": "same", "me": "me_short"}[card.senior]
    return " · ".join(t(key) for key in (card.closeness, senior, card.register_))


def page() -> None:
    store = get_app().store
    cards, problems = store.cards()
    state = st.session_state
    if "open_card" in state:  # set by "Edit card" on the Check a message page
        wanted = state.pop("open_card")
        fill_form(next((card for card in cards if card.id == wanted), None))
    elif "card_name" not in state:
        fill_form(cards[0] if cards else None)

    left, right = st.columns([5, 7], gap="large")
    with left:
        st.title(t("people_title"), anchor=False)
        ui.show(t("people_intro"), "muted")
        for card in cards:
            with st.container(border=True, key=f"card_person_{card.id}"):
                about, edit = st.columns([4, 1], vertical_alignment="center")
                with about:
                    ui.labelled(summary(card), card.name, "big")
                edit.button(t("edit"), key=f"edit_{card.id}", on_click=fill_form, args=(card,))
        if not cards:
            st.caption(t("people_empty"))
        st.button(t("add_person"), on_click=fill_form, args=(None,))
        if problems:
            st.warning(t("skipped"))
            ui.show("\n".join(problems))
    with right, st.container(border=True, key="card_form"):
        show_form()


def fill_form(card: Card | None) -> None:
    state = st.session_state
    state.card_id = card.id if card else None
    state.card_name = card.name if card else ""
    state.card_avoid = card.avoid if card else ""
    state.card_template = None if card else "friend"
    values = card.model_dump(by_alias=True) if card else {}
    for field, starting in zip(CHOICES, TEMPLATES["friend"], strict=True):
        state[f"card_{field}"] = values.get(field, starting)


def use_template() -> None:
    if name := st.session_state.card_template:
        for field, value in zip(CHOICES, TEMPLATES[name], strict=True):
            st.session_state[f"card_{field}"] = value


def show_form() -> None:
    state = st.session_state
    store = get_app().store
    st.text_input(t("name"), key="card_name")
    st.pills(t("start_from"), TEMPLATES, key="card_template", format_func=t, on_change=use_template)
    for field, labels in CHOICES.items():
        st.segmented_control(
            t(field),
            labels,
            key=f"card_{field}",
            format_func=lambda value, labels=labels: t(labels[value]),
            required=True,
        )
    st.text_input(t("avoid"), key="card_avoid")

    save, delete, _ = st.columns([2, 2, 3])
    if save.button(t("save_card"), type="primary"):
        if not state.card_name.strip():
            st.warning(t("need_name"))
        else:
            known = {"id": state.card_id} if state.card_id else {}
            card = Card(
                **known,
                name=state.card_name.strip(),
                avoid=state.card_avoid.strip(),
                **{field: state[f"card_{field}"] for field in CHOICES},
            )
            store.save_card(card)
            state.open_card = card.id
            st.toast(t("saved"))
            st.rerun()
    if state.card_id and delete.button(t("delete_card"), type="tertiary"):
        store.delete_card(state.card_id)
        state.open_card = ""
        st.rerun()
    st.caption(t("card_note"))
