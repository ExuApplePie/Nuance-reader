import streamlit as st

from app import ui
from app.setup import get_app
from app.text import t
from parts.phrase_list import PhraseEntry, new_id, normalize, split_variants

MOST_ROWS = 50
WIDTHS = [3, 3, 4, 1.5, 3.5]


def page() -> None:
    phrases = get_app().phrases
    title, search, add = st.columns([6, 3, 2], vertical_alignment="bottom")
    with title:
        st.title(t("phrases_title"), anchor=False)
        ui.show(t("phrases_intro"), "muted")
    wanted = normalize(search.text_input(t("search"), key="phrase_search"))
    if add.button(t("add_phrase"), type="primary", width="stretch"):
        edit_dialog(None)
    st.caption(t("public_note"))
    if phrases.problems:
        st.warning(t("skipped"))
        ui.show("\n".join(phrases.problems))

    entries = [
        entry
        for entry in phrases.all()
        if wanted in normalize(" ".join([*entry.spellings, entry.standard_form, entry.meaning]))
    ]
    entries.sort(key=lambda entry: entry.status != "new")  # new ones need a person, so they lead
    with st.container(border=True, key="card_phrases"):
        if not entries:
            st.caption(t("phrases_empty"))
            return
        heads = ("phrase", "standard_form", "means", "language", "status")
        for column, key in zip(st.columns(WIDTHS), heads, strict=True):
            with column:
                ui.show(t(key), "label")
        for entry in entries[:MOST_ROWS]:
            show_row(entry)
        if len(entries) > MOST_ROWS:
            st.caption(t("showing").format(shown=MOST_ROWS, total=len(entries)))


def show_row(entry: PhraseEntry) -> None:
    app = get_app()
    text, standard, meaning, language, status = st.columns(WIDTHS, vertical_alignment="center")
    with text:
        ui.show(entry.text, "big")
    with standard:
        ui.show(entry.standard_form or "-")
    with meaning:
        ui.show(entry.meaning)
    with language:
        ui.show(t(entry.language))
    with status, st.container(horizontal=True, vertical_alignment="center"):
        if entry.status == "new":
            st.html(f'<span class="tag">{ui.safe(t("new"))}</span>', width="content")
            if st.button(t("confirm"), key=f"confirm_{entry.id}"):
                app.phrases.confirm(entry.id, app.settings.person)
                st.rerun()
        else:
            st.html(ui.safe(t("confirmed")), width="content")
        if st.button(t("edit"), key=f"edit_{entry.id}", type="tertiary"):
            edit_dialog(entry)


def edit_dialog(entry: PhraseEntry | None) -> None:
    @st.dialog(t("edit") if entry else t("add_phrase"))
    def dialog() -> None:
        phrases = get_app().phrases
        text = st.text_input(t("phrase"), entry.text if entry else "")
        variants = st.text_input(t("variants"), "|".join(entry.variants) if entry else "")
        standard = st.text_input(t("standard_form"), entry.standard_form if entry else "")
        meaning = st.text_area(t("means"), entry.meaning if entry else "")
        languages = ["ja", "en"]
        language = st.segmented_control(
            t("language"),
            languages,
            default=entry.language if entry else "ja",
            format_func=t,
            required=True,
        )
        save, delete = st.columns(2)
        if save.button(t("save"), type="primary", key="dialog_save"):
            if not text.strip() or not meaning.strip():
                st.warning(t("need_phrase"))
                return
            changed = PhraseEntry(
                id=entry.id if entry else new_id(),
                text=text.strip(),
                variants=split_variants(variants),
                standard_form=standard.strip(),
                meaning=meaning.strip(),
                language=language,
                status=entry.status if entry else "new",
                confirmed_by=entry.confirmed_by if entry else "",
            )
            if entry:
                phrases.update(changed)
            elif not phrases.add_new([changed]):
                st.warning(t("already_there"))
                return
            st.rerun()
        if entry and delete.button(t("delete"), type="tertiary", key="dialog_delete"):
            phrases.delete(entry.id)
            st.rerun()

    dialog()
