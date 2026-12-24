"""Start the app with: streamlit run streamlit_app.py"""

import streamlit as st

from app import check_page, health_page, people_page, phrases_page, read_page, ui
from app.setup import get_app
from app.text import t
from parts.config import ROOT

# What is typed on one page should still be there after visiting another.
KEEP = {
    "read_line": "",
    "read_before": "",
    "read_speaker": "",
    "read_private": False,
    "check_draft": "",
    "check_intent": "",
}
PAGES = {
    "read": read_page.page,
    "check": check_page.page,
    "people": people_page.page,
    "phrases": phrases_page.page,
    "health": health_page.page,
}


def switch_language() -> None:
    st.session_state.language = "en" if st.session_state.language == "ja" else "ja"


st.set_page_config(page_title="Nuance reader", page_icon="💬", layout="wide")
app = get_app()
state = st.session_state
state.setdefault("language", app.settings.language)
for key, empty in KEEP.items():
    state[key] = state.get(key, empty)

state.pages = {
    name: st.Page(page, title=t(f"nav_{name}"), url_path=name, default=name == "read")
    for name, page in PAGES.items()
}
current = st.navigation(list(state.pages.values()), position="top")
st.logo(str(ROOT / "app" / "logo.svg"), size="large")
st.html(ui.STYLE)
_, language = st.columns([8, 1])
language.button(t("other_language"), type="tertiary", on_click=switch_language)
if app.demo:
    st.info(t("demo"))
elif app.store.failing():
    st.warning(t("failing"))
current.run()
