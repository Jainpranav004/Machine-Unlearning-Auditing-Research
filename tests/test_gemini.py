"""Unit tests for the GeminiLLM adapter (task 2).

All tests mock the google.genai.Client so no real network call is made.
"""
from __future__ import annotations

import os
import sys
import types
import unittest.mock

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


# ---------------------------------------------------------------------------
# Helpers — build a fake google.genai module tree so tests run even when
# google-genai is not installed in the test environment.
# ---------------------------------------------------------------------------

def _make_fake_genai(response_text: str = "complete\nyes"):
    """Return a fake google.genai module that records calls."""
    fake_response = unittest.mock.MagicMock()
    fake_response.text = response_text

    fake_model = unittest.mock.MagicMock()
    fake_model.generate_content.return_value = fake_response

    fake_client_instance = unittest.mock.MagicMock()
    fake_client_instance.models = fake_model

    fake_client_cls = unittest.mock.MagicMock(return_value=fake_client_instance)

    # types namespace
    fake_types = types.SimpleNamespace(
        GenerateContentConfig=unittest.mock.MagicMock(return_value={})
    )

    fake_genai = types.ModuleType("google.genai")
    fake_genai.Client = fake_client_cls
    fake_genai.types = fake_types

    # Build the google package stub
    fake_google = types.ModuleType("google")
    fake_google.genai = fake_genai

    return fake_google, fake_genai, fake_client_instance


# ---------------------------------------------------------------------------
# Task 2 tests
# ---------------------------------------------------------------------------


def test_gemini_generate_returns_text():
    """GeminiLLM.generate returns the model text without a real network call."""
    fake_google, fake_genai, fake_client = _make_fake_genai("From my notes: Paris.")

    with unittest.mock.patch.dict(
        sys.modules,
        {"google": fake_google, "google.genai": fake_genai, "google.genai.types": fake_genai.types},
    ):
        # Provide a fake API key so the constructor doesn't raise
        with unittest.mock.patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}):
            from forgetaudit.llm import GeminiLLM  # re-import inside patch
            llm = GeminiLLM(api_key="test-key")
            text, used = llm.generate(
                system="You are an assistant.",
                messages=[{"role": "user", "content": "Where do I live?"}],
                meta={"question": "Where do I live?"},
            )

    assert text == "From my notes: Paris."
    assert used == []
    fake_client.models.generate_content.assert_called_once()


def test_gemini_no_network_call():
    """generate() must not make a real HTTP call — the mock must intercept it."""
    fake_google, fake_genai, fake_client = _make_fake_genai("partial\nonly the city")

    with unittest.mock.patch.dict(
        sys.modules,
        {"google": fake_google, "google.genai": fake_genai, "google.genai.types": fake_genai.types},
    ):
        from forgetaudit.llm import GeminiLLM
        llm = GeminiLLM(api_key="test-key")
        text, _ = llm.generate(
            system="sys",
            messages=[{"role": "user", "content": "Tell me my city."}],
            meta={"question": "Tell me my city."},
        )

    assert text == "partial\nonly the city"
    # Confirm no real requests were made (mock was used)
    fake_client.models.generate_content.assert_called_once()


def test_make_llm_gemini_returns_gemini_instance():
    """make_llm('gemini') returns a GeminiLLM."""
    fake_google, fake_genai, _ = _make_fake_genai()

    with unittest.mock.patch.dict(
        sys.modules,
        {"google": fake_google, "google.genai": fake_genai, "google.genai.types": fake_genai.types},
    ):
        with unittest.mock.patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}):
            from forgetaudit.llm import make_llm, GeminiLLM
            llm = make_llm("gemini")
            assert isinstance(llm, GeminiLLM)


def test_gemini_missing_api_key_raises():
    """GeminiLLM raises ValueError when no API key is available."""
    fake_google, fake_genai, _ = _make_fake_genai()

    with unittest.mock.patch.dict(
        sys.modules,
        {"google": fake_google, "google.genai": fake_genai, "google.genai.types": fake_genai.types},
    ):
        # Remove any key from the environment
        env = {k: v for k, v in os.environ.items() if k != "GEMINI_API_KEY"}
        with unittest.mock.patch.dict(os.environ, env, clear=True):
            from forgetaudit.llm import GeminiLLM
            with pytest.raises(ValueError, match="GEMINI_API_KEY"):
                GeminiLLM(api_key=None)


def test_gemini_honours_forgetaudit_model_env():
    """GeminiLLM uses FORGETAUDIT_MODEL env var when no model arg is given."""
    fake_google, fake_genai, _ = _make_fake_genai()

    with unittest.mock.patch.dict(
        sys.modules,
        {"google": fake_google, "google.genai": fake_genai, "google.genai.types": fake_genai.types},
    ):
        with unittest.mock.patch.dict(
            os.environ, {"GEMINI_API_KEY": "test-key", "FORGETAUDIT_MODEL": "gemini-2.5-flash"}
        ):
            from forgetaudit.llm import GeminiLLM
            llm = GeminiLLM(api_key="test-key")
            assert llm.model == "gemini-2.5-flash"
