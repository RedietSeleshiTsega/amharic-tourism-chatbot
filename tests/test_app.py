"""Persisted UI behavior checks; the real server is also checked during development."""

from pathlib import Path
import pytest

from streamlit.testing.v1 import AppTest


APP = Path(__file__).resolve().parents[1] / "app.py"


def test_fitted_model_enables_default_automatic_chat():
    if not (APP.parent / "models/intent_classifier.joblib").exists():
        pytest.skip("Local trained model is intentionally not in public checkouts")
    a = AppTest.from_file(APP, default_timeout=60).run()
    assert not a.exception and a.segmented_control(key="interaction_mode").value == "Chat"
    a.chat_input(key="tourism_question").set_value("Tell me the history of Lalibela").run()
    assert not a.exception
    r = a.session_state["messages"][-1]["result"]
    assert r["intent_mechanism"] == "trained_ml" and r["entry_id"] == "KB001"


def test_chat_greeting_and_clear_preserve_session_isolation():
    a = AppTest.from_file(APP, default_timeout=60).run()
    assert not a.exception
    a.chat_input(key="tourism_question").set_value("hello").run()
    assert not a.exception and len(a.session_state["messages"]) == 2
    assert a.session_state["messages"][-1]["result"]["entry_id"] == "KB065"
    b = AppTest.from_file(APP, default_timeout=60).run()
    assert not b.exception and b.session_state["messages"] == []
    a.button(key="clear_chat").click().run()
    assert not a.exception and a.session_state["messages"] == []


def test_guided_lookup_sources_language_and_hidden_debug():
    a = AppTest.from_file(APP, default_timeout=60).run()
    a.segmented_control(key="interaction_mode").set_value("Guided lookup").run()
    assert not a.exception
    a.form_submit_button(key="lookup_submit").click().run()
    assert not a.exception
    result = a.session_state["messages"][-1]["result"]
    assert result["entry_id"] == "KB019" and result["intent_mechanism"] == "explicit_user_selection_not_ml"
    assert a.link_button and not a.expander
    a.segmented_control(key="answer_language").set_value("English").run()
    assert not a.exception and any("Harar lies" in m.value for m in a.markdown)
    a.toggle(key="debug_mode").set_value(True).run()
    assert not a.exception and a.expander
