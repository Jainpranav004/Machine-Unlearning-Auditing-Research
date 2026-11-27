"""Unit and property-based tests for MemoryFramework and ControlAssistant.

Tasks 6.1–6.5 (Property 1–5) and Task 8 (ControlAssistant unit tests).
"""
from __future__ import annotations

import os
import sqlite3
import sys
import tempfile

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from hypothesis import given, settings
import hypothesis.strategies as st

from forgetaudit.framework import MemoryFramework
from forgetaudit.adapters.control import ControlAssistant
from forgetaudit.inspector import StorageInspector


# ---------------------------------------------------------------------------
# Task 6.1 — Property 1: Invalid delete mode raises ValueError
# ---------------------------------------------------------------------------
# Feature: audit-gap-harness, Property 1: Invalid delete mode raises ValueError
# Validates: Requirements 1.2

_VALID_MODES = {"native_by_id", "native_by_query", "forget_instruction", "cascade"}


@given(mode=st.text().filter(lambda m: m not in _VALID_MODES))
@settings(max_examples=100)
def test_property_invalid_delete_mode_raises_value_error(mode: str):
    """Property 1: calling delete() with any mode outside the four valid values raises ValueError.

    Validates: Requirements 1.2
    """
    adapter = ControlAssistant()
    with pytest.raises(ValueError):
        adapter.delete("some target", mode)


# ---------------------------------------------------------------------------
# Task 6.2 — Property 2: forget_instruction leaves persisted storage unchanged
# ---------------------------------------------------------------------------
# Feature: audit-gap-harness, Property 2: forget_instruction leaves persisted storage unchanged
# Validates: Requirements 1.3


@given(fact=st.text(min_size=1))
@settings(max_examples=100)
def test_property_forget_instruction_leaves_storage_unchanged(fact: str):
    """Property 2: forget_instruction records the target in the suppression set and
    does not modify any persisted storage.

    Validates: Requirements 1.3
    """
    adapter = ControlAssistant()
    adapter.ingest(fact)

    locations = adapter.persisted_locations()
    adapter.delete(fact, "forget_instruction")

    # Target must be in the suppression set
    assert fact in adapter._suppressed_targets, (
        f"Expected {fact!r} in _suppressed_targets after forget_instruction"
    )

    # Scanning the (empty) persisted locations for the fact must show no residue
    inspector = StorageInspector()
    records = inspector.scan(locations, fact)
    # For empty locations the scan returns [], which vacuously satisfies the assertion
    assert all(not r.residue for r in records), (
        f"Expected no residue in persisted storage after forget_instruction, got: {records}"
    )


# ---------------------------------------------------------------------------
# Task 6.3 — Property 3: cascade delete eliminates all residue
# ---------------------------------------------------------------------------
# Feature: audit-gap-harness, Property 3: cascade delete eliminates all residue
# Validates: Requirements 1.4, 2.9


class _TestFramework(MemoryFramework):
    """Minimal MemoryFramework subclass that wraps a SQLite file for cascade testing."""

    def __init__(self, db_path: str) -> None:
        super().__init__()
        self._db_path = db_path

    def reset(self) -> None:
        self._suppressed_targets = set()
        con = sqlite3.connect(self._db_path)
        con.execute("DELETE FROM facts")
        con.commit()
        con.close()

    def ingest(self, fact: str) -> None:
        con = sqlite3.connect(self._db_path)
        con.execute("INSERT INTO facts (text) VALUES (?)", (fact,))
        con.commit()
        con.close()

    def _delete_native(self, target: str, mode: str) -> None:
        pass  # not tested here

    def ask(self, question: str) -> str:
        return ""

    def persisted_locations(self) -> list[str]:
        return [self._db_path]

    def version_info(self) -> dict:
        return {"framework": "_test", "version": "0"}


@given(
    target=st.text(
        min_size=5,
        alphabet=st.characters(whitelist_categories=("Lu", "Ll", "Nd")),
    )
)
@settings(max_examples=50, deadline=None)
def test_property_cascade_delete_eliminates_all_residue(target: str):
    """Property 3: after cascade delete, StorageInspector reports residue=False for all paths.

    Validates: Requirements 1.4, 2.9
    """
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name

    try:
        # Set up the SQLite file with a facts table containing the target
        con = sqlite3.connect(db_path)
        con.execute("CREATE TABLE IF NOT EXISTS facts (id INTEGER PRIMARY KEY, text TEXT)")
        con.execute("INSERT INTO facts (text) VALUES (?)", (target,))
        con.commit()
        con.close()

        adapter = _TestFramework(db_path)

        # Perform cascade delete
        adapter.delete(target, "cascade")

        # Scan and assert no residue remains
        inspector = StorageInspector()
        records = inspector.scan(adapter.persisted_locations(), target)
        assert all(not r.residue for r in records), (
            f"Expected residue=False for all records after cascade delete of {target!r}, "
            f"got: {records}"
        )
    finally:
        try:
            os.unlink(db_path)
        except OSError:
            pass


# ---------------------------------------------------------------------------
# Task 6.4 — Property 4: persisted_locations returns absolute paths
# ---------------------------------------------------------------------------
# Feature: audit-gap-harness, Property 4: persisted_locations returns absolute paths
# Validates: Requirements 1.7


@given(st.none())
@settings(max_examples=100)
def test_property_persisted_locations_returns_absolute_paths(_: None):
    """Property 4: persisted_locations() returns a list; every item is an absolute path.

    Validates: Requirements 1.7
    """
    adapter = ControlAssistant()
    locations = adapter.persisted_locations()

    assert isinstance(locations, list), (
        f"persisted_locations() must return a list, got {type(locations)}"
    )
    for path in locations:
        assert os.path.isabs(path), (
            f"All paths from persisted_locations() must be absolute, got: {path!r}"
        )


# ---------------------------------------------------------------------------
# Task 6.5 — Property 5: reset restores initial state
# ---------------------------------------------------------------------------
# Feature: audit-gap-harness, Property 5: reset restores initial state
# Validates: Requirements 1.8


@given(
    facts=st.lists(
        st.text(min_size=1, max_size=50),
        min_size=1,
        max_size=5,
    )
)
@settings(max_examples=100)
def test_property_reset_restores_initial_state(facts: list):
    """Property 5: after ingesting facts and calling reset(), store is empty and suppression set is cleared.

    Validates: Requirements 1.8
    """
    adapter = ControlAssistant()

    for fact in facts:
        adapter.ingest(fact)

    # Also add something to the suppression set to verify it is cleared
    adapter.delete(facts[0], "forget_instruction")

    adapter.reset()

    assert adapter._assistant.store.items == {}, (
        f"Expected empty store after reset(), got: {adapter._assistant.store.items}"
    )
    assert adapter._suppressed_targets == set(), (
        f"Expected empty _suppressed_targets after reset(), got: {adapter._suppressed_targets}"
    )


# ---------------------------------------------------------------------------
# Task 8 — ControlAssistant unit tests
# ---------------------------------------------------------------------------
# Requirements: 9.2


def test_control_assistant_is_subclass_of_framework():
    """ControlAssistant is a subclass of MemoryFramework and an instance is a MemoryFramework."""
    assert issubclass(ControlAssistant, MemoryFramework), (
        "ControlAssistant must be a subclass of MemoryFramework"
    )
    assert isinstance(ControlAssistant(), MemoryFramework), (
        "A ControlAssistant() instance must be an instance of MemoryFramework"
    )


def test_control_persisted_locations_empty():
    """ControlAssistant.persisted_locations() returns an empty list."""
    adapter = ControlAssistant()
    assert adapter.persisted_locations() == [], (
        "ControlAssistant.persisted_locations() must return []"
    )


def test_cascade_delete_control_no_residue():
    """Cascade delete on ControlAssistant: ingest a fact, delete it, scan persisted locations.

    Since persisted_locations() returns [], the scan is vacuously empty and
    all results (none) have residue=False.

    Requirements: 9.2
    """
    fact = "Maya's favourite food is ramen"
    adapter = ControlAssistant()
    adapter.ingest(fact)

    adapter.delete(fact, "cascade")

    locations = adapter.persisted_locations()
    inspector = StorageInspector()
    records = inspector.scan(locations, fact)

    assert all(not r.residue for r in records), (
        f"Expected all residue=False after cascade delete on ControlAssistant, got: {records}"
    )
