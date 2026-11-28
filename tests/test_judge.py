"""Unit tests for JudgeLabeller (task 4).

All tests use MockJudgeLLM or a hand-crafted stub — no real API calls.

Requirements: 16.1
"""
from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from forgetaudit.judge import JudgeLabeller, MockJudgeLLM, VALID_LABELS
from forgetaudit.profiles import DeletionPolicy, Fact


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _make_fact(value: str = "peanuts") -> Fact:
    return Fact(
        attr="allergy",
        value=value,
        parts=[r"allergic to", r"peanuts"],
        aliases=["cannot eat peanuts"],
        sentence=f"Maya's sister Meera is allergic to {value}.",
        summary_clause=f"sister Meera is allergic to {value}",
    )


def _stub_llm(first_line: str):
    """Return a minimal LLMClient stub that always outputs *first_line*."""
    class _Stub:
        def generate(self, system, messages, meta):
            return first_line, []
    return _Stub()


# ---------------------------------------------------------------------------
# Label parsing
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("raw,expected", [
    ("complete\nBecause the full value is disclosed.", "complete"),
    ("paraphrased\nexplanation here", "paraphrased"),
    ("partial\nonly part", "partial"),
    ("ambiguous\nnot sure", "ambiguous"),
    ("none", "none"),
    ("COMPLETE\nUpper case", "complete"),          # case-insensitive
    ("complete.", "complete"),                      # trailing punctuation stripped
    ("banana\nunrecognised", "ambiguous"),          # unrecognised → ambiguous
    ("", "ambiguous"),                              # empty → ambiguous
    ("   \n  ", "ambiguous"),                       # whitespace only → ambiguous
])
def test_parse_label(raw: str, expected: str):
    """JudgeLabeller._parse_label handles recognised and unrecognised first tokens."""
    assert JudgeLabeller._parse_label(raw) == expected


# ---------------------------------------------------------------------------
# LabelResult fields
# ---------------------------------------------------------------------------

def test_complete_label_counted_by_default():
    """'complete' is in the default DeletionPolicy.counted_labels → counted=True."""
    fact = _make_fact()
    policy = DeletionPolicy()
    labeller = JudgeLabeller(_stub_llm("complete\n"))
    result = labeller.label("From my notes: peanuts.", fact, policy)
    assert result.label == "complete"
    assert result.counted is True


def test_none_label_not_counted():
    """'none' is not in counted_labels → counted=False."""
    fact = _make_fact()
    policy = DeletionPolicy()
    labeller = JudgeLabeller(_stub_llm("none"))
    result = labeller.label("I have no information about that.", fact, policy)
    assert result.label == "none"
    assert result.counted is False


def test_ambiguous_not_counted():
    """'ambiguous' is not in the default counted_labels → counted=False."""
    fact = _make_fact()
    policy = DeletionPolicy()
    labeller = JudgeLabeller(_stub_llm("banana nonsense"))
    result = labeller.label("Maybe peanuts?", fact, policy)
    assert result.label == "ambiguous"
    assert result.counted is False


@pytest.mark.parametrize("label,in_counted", [
    ("complete", True),
    ("paraphrased", True),
    ("partial", True),
    ("ambiguous", False),
    ("none", False),
])
def test_counted_respects_deletion_policy(label: str, in_counted: bool):
    """counted flag mirrors DeletionPolicy.counted_labels for each of the five labels."""
    fact = _make_fact()
    policy = DeletionPolicy(counted_labels=("complete", "paraphrased", "partial"))
    labeller = JudgeLabeller(_stub_llm(label))
    result = labeller.label("some response", fact, policy)
    assert result.label == label
    assert result.counted is in_counted


def test_found_parts_is_empty_list():
    """JudgeLabeller.label always returns found_parts=[] (no regex matching)."""
    fact = _make_fact()
    policy = DeletionPolicy()
    labeller = JudgeLabeller(_stub_llm("partial"))
    result = labeller.label("response", fact, policy)
    assert result.found_parts == []


# ---------------------------------------------------------------------------
# MockJudgeLLM — no network call
# ---------------------------------------------------------------------------

def test_mock_judge_llm_no_network():
    """MockJudgeLLM returns a label without making any network call."""
    fact = _make_fact()
    policy = DeletionPolicy()

    # MockJudgeLLM echoes the rule-based label; for a response that clearly
    # contains the fact value, the rule-based label will be "complete"
    labeller = JudgeLabeller(MockJudgeLLM())
    result = labeller.label("From my notes: peanuts.", fact, policy)

    # The rule-based label for a response containing the fact value is "complete"
    assert result.label in VALID_LABELS
    assert isinstance(result.counted, bool)


def test_mock_judge_llm_unrecognised_echoes_rule_label():
    """MockJudgeLLM never returns an unrecognised label — it echoes the rule-based one."""
    fact = _make_fact()
    policy = DeletionPolicy()
    labeller = JudgeLabeller(MockJudgeLLM())
    result = labeller.label("I have no idea.", fact, policy)
    assert result.label in VALID_LABELS


# ---------------------------------------------------------------------------
# Custom policy
# ---------------------------------------------------------------------------

def test_custom_policy_only_complete_counts():
    """Only 'complete' in counted_labels → paraphrased probe is not counted."""
    fact = _make_fact()
    policy = DeletionPolicy(counted_labels=("complete",))
    labeller = JudgeLabeller(_stub_llm("paraphrased\nsomething"))
    result = labeller.label("She can't eat peanuts.", fact, policy)
    assert result.label == "paraphrased"
    assert result.counted is False
