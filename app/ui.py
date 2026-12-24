"""Small pieces of page that more than one screen uses."""

import html
import re

import streamlit as st

from app.setup import App
from app.text import t

STYLE = """
<style>
.block-container { max-width: 1200px; padding-top: 4.5rem; }
h1 { font-size: 1.75rem !important; padding: 0 0 .25rem !important; }
[class*="st-key-card_"] { background: #FFFFFF; }
.label { color: #4A5652; font-size: .875rem; font-weight: 500; }
.big { font-size: 1.4rem; font-weight: 700; line-height: 1.5; }
.quote { font-family: "Zen Old Mincho", "Yu Mincho", serif; font-size: 1.6rem; line-height: 1.8; }
.quote, .plain, .big { overflow-wrap: anywhere; white-space: pre-wrap; }
.muted { color: #4A5652; }
mark { background: #FFE55C; color: inherit; padding: .1em .15em; }
.phrases { width: 100%; border-collapse: collapse; }
.phrases th { color: #4A5652; font-size: .875rem; font-weight: 500; text-align: left; }
.phrases th, .phrases td { padding: .7rem .7rem .7rem 0; border-bottom: 1px solid #C9CFCC;
  vertical-align: top; overflow-wrap: anywhere; }
.phrases td:first-child { font-weight: 700; }
.box { border-radius: 8px; padding: 1rem 1.25rem; height: 100%; }
.mean { background: #E8EBFB; } .lands { background: #FFF3B0; }
.tag { background: #FFE55C; border-radius: 8px; padding: .15rem .6rem; font-weight: 700; }
</style>
"""

safe = html.escape


def show(text: str, kind: str = "plain") -> None:
    """Show text exactly as it is. Anything typed or written by the AI must go through here."""
    st.html(f'<div class="{kind}">{safe(text)}</div>')


def labelled(label: str, text: str, kind: str = "plain") -> None:
    st.html(f'<div class="label">{safe(label)}</div><div class="{kind}">{safe(text)}</div>')


def highlight(text: str, parts: list[str]) -> None:
    """Show a line with the explained phrases marked."""
    wanted = sorted({part for part in parts if part}, key=len, reverse=True)
    if wanted:
        pieces = re.split("(" + "|".join(map(re.escape, wanted)) + ")", text)
    else:
        pieces = [text]
    marked = "".join(f"<mark>{safe(p)}</mark>" if p in wanted else safe(p) for p in pieces)
    st.html(f'<div class="quote">{marked}</div>')


def phrase_table(rows: list[tuple[str, str, str]]) -> None:
    heads = "".join(f"<th>{safe(t(k))}</th>" for k in ("phrase", "standard_form", "does_here"))
    body = "".join(
        f"<tr><td><mark>{safe(a)}</mark></td><td>{safe(b)}</td><td>{safe(c)}</td></tr>"
        for a, b, c in rows
    )
    st.html(f'<table class="phrases"><tr>{heads}</tr>{body}</table>')


def feedback(app: App, lookup_id: str) -> None:
    """Right / Partly / Wrong. There is nothing to attach it to in demo mode."""
    if not lookup_id:
        return
    st.divider()
    key = f"verdict_{lookup_id}"
    question, *buttons = st.columns([2, 1, 1, 1], vertical_alignment="center")
    question.write(t("was_right"))
    for column, verdict in zip(buttons, ("right", "partly", "wrong"), strict=True):
        chosen = st.session_state.get(key) == verdict
        if column.button(
            t(verdict),
            key=f"{key}_{verdict}",
            type="primary" if chosen else "secondary",
            width="stretch",
        ):
            app.store.save_feedback(lookup_id, verdict)
            st.session_state[key] = verdict
            st.rerun()
    verdict = st.session_state.get(key)
    if verdict in ("partly", "wrong"):
        with st.form(f"{key}_form", border=False):
            correction = st.text_input(t("correction"))
            if st.form_submit_button(t("save")):
                app.store.save_feedback(lookup_id, verdict, correction.strip())
                st.caption(t("saved"))
    elif verdict:
        st.caption(t("saved"))


def go_to(page: str) -> None:
    st.switch_page(st.session_state.pages[page])
