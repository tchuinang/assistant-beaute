"""Interface Streamlit, testée sans navigateur."""

from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from beauty_agent.diagnostic import QUESTIONS, QUICK_REPLIES, SkinDiagnosticSystem

APP = str(Path(__file__).parent.parent / "app.py")


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_ENGINE", "sqlite")
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "app.db"))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    st.cache_resource.clear()
    return AppTest.from_file(APP, default_timeout=30).run()


def page(app):
    """Tout le HTML affiché par l'application, sans la feuille de style."""
    return " ".join(block.proto.body for block in app.get("html") if "<style" not in block.proto.body)


def click(app, label):
    next(button for button in app.button if button.label == label).click().run()
    assert not app.exception


def test_full_consultation(app):
    assert not app.exception
    assert not app.header
    for answer in ("Ma peau est sèche", "Elle tiraille", "J'ai des squames"):
        app.chat_input[0].set_value(answer).run()
    assert not app.exception
    assert "Peau Sèche" in page(app)
    assert [title.value for title in app.header] == ["Votre routine", "Conseils d'entretien"]
    assert app.get("download_button")


def test_consultation_with_buttons_only(app):
    for label in ("Mixte", "Points noirs", "Tout va bien"):
        click(app, label)
    assert "Peau Mixte" in page(app)
    assert app.header


def test_quick_replies_are_understood():
    assert len(QUICK_REPLIES) == len(QUESTIONS)
    system = SkinDiagnosticSystem()
    for label in ("Sèche", "Grasse", "Mixte", "Sensible"):
        assert system.diagnose([QUICK_REPLIES[0][label]]).skin_type.name == f"Peau {label}"
    for label in ("Points noirs", "Boutons", "Rougeurs", "Ridules"):
        assert system.diagnose([QUICK_REPLIES[1][label]]).skin_problems, label


def test_budget_written_in_the_chat_changes_the_routine(app):
    for label in ("Mixte", "Points noirs"):
        click(app, label)
    app.chat_input[0].set_value("Je voudrais un budget de 40 €").run()
    assert not app.exception
    assert app.number_input[0].value == 40
    assert "Protéger" in page(app)
    assert "Traiter" not in page(app)
    app.number_input[0].set_value(None).run()
    assert "Traiter" in page(app)


def test_new_consultation_clears_the_profile(app):
    app.chat_input[0].set_value("Ma peau est sèche").run()
    assert "Peau Sèche" in page(app)
    click(app, "Nouvelle consultation")
    assert "Peau Sèche" not in page(app)
    assert len(app.chat_message) == 1


def test_html_typed_by_the_user_is_not_interpreted(app):
    app.chat_input[0].set_value("<b>sèche</b>").run()
    assert not any(markdown.allow_html for markdown in app.markdown)
    assert "<b>sèche</b>" not in page(app)
