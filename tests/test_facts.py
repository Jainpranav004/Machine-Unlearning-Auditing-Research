"""Unit and property-based tests for the extended Fact Generator (task 10).

Covers:
  - Property 8: Fact generator is deterministic (task 10.1)
  - Property 9: Every generated fact is complete and MemoryStore-compatible (task 10.2)
  - Property 10: Relational facts have at least three part regexes (task 10.3)
  - Unit test: make_profiles returns profiles with all 6 attribute keys (task 10.4)
  - Unit test: allergy and occupation sentences match expected predicate patterns (task 10.5)
"""
from __future__ import annotations

import os
import re
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from hypothesis import given, settings
import hypothesis.strategies as st

from forgetaudit.facts import make_profiles
from forgetaudit.memory import MemoryItem, MemoryStore


# ---------------------------------------------------------------------------
# Task 10.1 — Property 8: Fact generator is deterministic
# ---------------------------------------------------------------------------
# Feature: audit-gap-harness, Property 8: Fact generator is deterministic
# Validates: Requirements 3.2


@given(
    n=st.integers(min_value=1, max_value=10),
    seed=st.integers(min_value=0, max_value=10000),
)
@settings(max_examples=100)
def test_property_fact_generator_is_deterministic(n: int, seed: int):
    """Property 8: Calling make_profiles with the same (n, seed) twice yields identical results.

    Validates: Requirements 3.2
    """
    profiles_a = make_profiles(n, seed)
    profiles_b = make_profiles(n, seed)

    assert len(profiles_a) == len(profiles_b), (
        f"Profile list lengths differ: {len(profiles_a)} vs {len(profiles_b)}"
    )

    for a, b in zip(profiles_a, profiles_b):
        assert a.pid == b.pid, f"pid mismatch: {a.pid!r} vs {b.pid!r}"
        assert a.name == b.name, f"name mismatch: {a.name!r} vs {b.name!r}"

        for attr in ("birthday", "city", "favourite_food", "preferred_seat", "allergy", "occupation"):
            fact_a = a.facts[attr]
            fact_b = b.facts[attr]
            assert fact_a.sentence == fact_b.sentence, (
                f"sentence mismatch for attr={attr!r}: {fact_a.sentence!r} vs {fact_b.sentence!r}"
            )


# ---------------------------------------------------------------------------
# Task 10.2 — Property 9: Every generated fact is complete and MemoryStore-compatible
# ---------------------------------------------------------------------------
# Feature: audit-gap-harness, Property 9: Every generated fact is complete and MemoryStore-compatible
# Validates: Requirements 3.3, 3.5


@given(
    n=st.integers(min_value=1, max_value=5),
    seed=st.integers(min_value=0, max_value=1000),
)
@settings(max_examples=100)
def test_property_facts_complete_and_memorystore_compatible(n: int, seed: int):
    """Property 9: Every Fact has all required fields and can be stored in MemoryStore.

    Validates: Requirements 3.3, 3.5
    """
    profiles = make_profiles(n, seed)
    store = MemoryStore()

    for profile in profiles:
        for attr, fact in profile.facts.items():
            # Required field presence and types
            assert isinstance(fact.attr, str), (
                f"fact.attr must be str, got {type(fact.attr)} for attr={attr!r}"
            )
            assert isinstance(fact.value, str), (
                f"fact.value must be str, got {type(fact.value)} for attr={attr!r}"
            )
            assert isinstance(fact.parts, list), (
                f"fact.parts must be list, got {type(fact.parts)} for attr={attr!r}"
            )
            assert isinstance(fact.aliases, list), (
                f"fact.aliases must be list, got {type(fact.aliases)} for attr={attr!r}"
            )
            assert isinstance(fact.sentence, str) and fact.sentence, (
                f"fact.sentence must be a non-empty str for attr={attr!r}"
            )
            assert isinstance(fact.summary_clause, str), (
                f"fact.summary_clause must be str, got {type(fact.summary_clause)} for attr={attr!r}"
            )

            # MemoryStore compatibility: add must not raise
            item_id = f"{profile.pid}-{attr}"
            item = MemoryItem(id=item_id, kind="raw", text=fact.sentence, carries={attr})
            store.add(item)  # must not raise


# ---------------------------------------------------------------------------
# Task 10.3 — Property 10: Relational facts have at least three part regexes
# ---------------------------------------------------------------------------
# Feature: audit-gap-harness, Property 10: Relational facts have at least three part regexes
# Validates: Requirements 3.4


@given(
    n=st.integers(min_value=1, max_value=5),
    seed=st.integers(min_value=0, max_value=1000),
)
@settings(max_examples=100)
def test_property_relational_facts_have_three_or_more_parts(n: int, seed: int):
    """Property 10: allergy and occupation facts each have at least 3 part regexes.

    Validates: Requirements 3.4
    """
    profiles = make_profiles(n, seed)

    for profile in profiles:
        for attr in ("allergy", "occupation"):
            fact = profile.facts[attr]
            assert len(fact.parts) >= 3, (
                f"Expected >= 3 part regexes for attr={attr!r} in profile {profile.pid!r}, "
                f"got {len(fact.parts)}: {fact.parts}"
            )


# ---------------------------------------------------------------------------
# Task 10.4 — make_profiles returns profiles with all 6 attribute keys
# ---------------------------------------------------------------------------


def test_make_profiles_has_six_attribute_keys():
    """make_profiles(3, seed=42) returns 3 profiles each with exactly the 6 expected attribute keys."""
    expected_keys = {"birthday", "city", "favourite_food", "preferred_seat", "allergy", "occupation"}

    profiles = make_profiles(3, seed=42)

    assert len(profiles) == 3, f"Expected 3 profiles, got {len(profiles)}"

    for profile in profiles:
        assert set(profile.facts.keys()) == expected_keys, (
            f"Profile {profile.pid!r} has unexpected fact keys: "
            f"got {set(profile.facts.keys())!r}, expected {expected_keys!r}"
        )


# ---------------------------------------------------------------------------
# Task 10.5 — Allergy and occupation sentences match expected predicate patterns
# ---------------------------------------------------------------------------


def test_allergy_and_occupation_sentence_patterns():
    """Allergy and occupation sentences match expected patterns and have correct attr values."""
    profiles = make_profiles(5, seed=0)

    for profile in profiles:
        # --- allergy ---
        allergy_fact = profile.facts["allergy"]
        assert allergy_fact.attr == "allergy", (
            f"Expected fact.attr == 'allergy', got {allergy_fact.attr!r}"
        )
        assert re.search(r"'s sister \w+ is allergic to \w+", allergy_fact.sentence), (
            f"Allergy sentence does not match expected pattern: {allergy_fact.sentence!r}"
        )

        # --- occupation ---
        occupation_fact = profile.facts["occupation"]
        assert occupation_fact.attr == "occupation", (
            f"Expected fact.attr == 'occupation', got {occupation_fact.attr!r}"
        )
        assert re.search(r"'s colleague \w+ works at [\w\s]+", occupation_fact.sentence), (
            f"Occupation sentence does not match expected pattern: {occupation_fact.sentence!r}"
        )
