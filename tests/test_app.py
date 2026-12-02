"""Interface Streamlit, testée sans navigateur."""

from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).parent.parent / "app.py")


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_ENGINE", "sqlite")
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "app.db"))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    st.cache_resource.clear()
    return AppTest.from_file(APP, default_timeout=30).run()


def test_full_consultation(app):
    assert not app.exception
    assert not app.subheader
    for answer in ("Ma peau est sèche", "Elle tiraille", "J'ai des squames"):
        app.chat_input[0].set_value(answer).run()
    assert not app.exception
    assert app.metric[0].value == "Peau Sèche"
    assert {"Votre routine", "Conseils d'entretien"} <= {title.value for title in app.subheader}


def test_new_consultation_clears_the_profile(app):
    app.chat_input[0].set_value("Ma peau est sèche").run()
    assert app.metric
    app.sidebar.button[0].click().run()
    assert not app.metric
    assert len(app.chat_message) == 1


def test_html_typed_by_the_user_is_not_interpreted(app):
    app.chat_input[0].set_value("<b>sèche</b>").run()
    assert not any(markdown.allow_html for markdown in app.markdown)
