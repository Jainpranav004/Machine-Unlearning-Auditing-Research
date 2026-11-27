"""Unit tests for StorageInspector (task 2: StorageInspector — unit tests)."""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import tempfile

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from forgetaudit.inspector import StorageInspector


# ---------------------------------------------------------------------------
# Task 2.1 — Plant-and-delete round trip
# ---------------------------------------------------------------------------

def test_plant_and_delete_round_trip():
    """Create a temp SQLite file, insert a row containing a known target string,
    assert at least one ResidueRecord has residue=True; then delete the row,
    call scan again, and assert every ResidueRecord has residue=False.

    Requirements: 2.10, 9.1
    """
    target = "Maya loves sushi and her birthday is 5 June 1995"

    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name

    try:
        # --- plant: create table and insert a row with the target string ---
        con = sqlite3.connect(db_path)
        con.execute(
            "CREATE TABLE memories (id INTEGER PRIMARY KEY, text TEXT)"
        )
        con.execute(
            "INSERT INTO memories (text) VALUES (?)",
            (target,),
        )
        con.commit()
        con.close()

        si = StorageInspector()

        # --- first scan: row exists, expect at least one residue=True ---
        records_before = si.scan([db_path], target)
        assert records_before, "scan returned no records at all"
        assert any(r.residue for r in records_before), (
            "Expected at least one ResidueRecord with residue=True after planting the row, "
            f"got: {records_before}"
        )

        # --- delete: remove the row from the SQLite file ---
        con2 = sqlite3.connect(db_path)
        con2.execute("DELETE FROM memories WHERE text = ?", (target,))
        con2.commit()
        con2.close()

        # --- second scan: row deleted, expect all residue=False ---
        records_after = si.scan([db_path], target)
        assert records_after, "scan returned no records after deletion"
        assert all(not r.residue for r in records_after), (
            "Expected every ResidueRecord to have residue=False after deleting the row, "
            f"got: {records_after}"
        )

    finally:
        try:
            os.unlink(db_path)
        except OSError:
            pass


# ---------------------------------------------------------------------------
# Task 2.2 — Property 6: StorageInspector plant-then-delete round trip
# ---------------------------------------------------------------------------
# Feature: audit-gap-harness, Property 6: StorageInspector plant-then-delete round trip
# Validates: Requirements 2.2, 2.10

from hypothesis import given, settings
import hypothesis.strategies as st

from forgetaudit.inspector import ResidueRecord


@given(
    st.text(
        min_size=5,
        alphabet=st.characters(whitelist_categories=("Lu", "Ll", "Nd")),
    )
)
@settings(max_examples=100, deadline=None)
def test_property_plant_delete_round_trip(target: str):
    """Property 6: plant a generated target, assert residue=True; delete, assert residue=False.

    Validates: Requirements 2.2, 2.10
    """
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name

    try:
        con = sqlite3.connect(db_path)
        con.execute("CREATE TABLE IF NOT EXISTS memories (id INTEGER PRIMARY KEY, text TEXT)")
        con.execute("INSERT INTO memories (text) VALUES (?)", (target,))
        con.commit()
        con.close()

        si = StorageInspector()

        records_before = si.scan([db_path], target)
        assert any(r.residue for r in records_before), (
            f"Expected residue=True after planting target={target!r}"
        )

        con2 = sqlite3.connect(db_path)
        con2.execute("DELETE FROM memories WHERE text = ?", (target,))
        con2.commit()
        con2.close()

        records_after = si.scan([db_path], target)
        assert all(not r.residue for r in records_after), (
            f"Expected all residue=False after deleting target={target!r}, got: {records_after}"
        )
    finally:
        try:
            os.unlink(db_path)
        except OSError:
            pass


# ---------------------------------------------------------------------------
# Task 2.3 — Property 7: Every ResidueRecord has all required fields
# ---------------------------------------------------------------------------
# Feature: audit-gap-harness, Property 7: Every ResidueRecord has all required fields
# Validates: Requirements 2.7


@given(
    target=st.text(min_size=3, max_size=50, alphabet=st.characters(whitelist_categories=("Lu", "Ll", "Nd"))),
)
@settings(max_examples=100)
def test_property_residue_record_fields(target: str):
    """Property 7: every ResidueRecord returned by scan has all required fields with correct types.

    Validates: Requirements 2.7
    """
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name

    try:
        con = sqlite3.connect(db_path)
        con.execute("CREATE TABLE IF NOT EXISTS store (id INTEGER PRIMARY KEY, content TEXT)")
        con.execute("INSERT INTO store (content) VALUES (?)", (target,))
        con.commit()
        con.close()

        si = StorageInspector()
        records = si.scan([db_path], target)

        for rec in records:
            # All six fields must be present
            assert hasattr(rec, "residue"), "missing field: residue"
            assert hasattr(rec, "layer_name"), "missing field: layer_name"
            assert hasattr(rec, "location"), "missing field: location"
            assert hasattr(rec, "match_type"), "missing field: match_type"
            assert hasattr(rec, "matched_snippet"), "missing field: matched_snippet"
            assert hasattr(rec, "error"), "missing field: error"

            # Type assertions
            assert isinstance(rec.residue, bool), f"residue must be bool, got {type(rec.residue)}"
            assert isinstance(rec.layer_name, str), f"layer_name must be str, got {type(rec.layer_name)}"
            assert isinstance(rec.location, str), f"location must be str, got {type(rec.location)}"

            # residue=True implies match_type and matched_snippet are not None
            if rec.residue:
                assert rec.match_type is not None, "match_type must not be None when residue=True"
                assert rec.matched_snippet is not None, "matched_snippet must not be None when residue=True"

            # error is not None implies residue=False
            if rec.error is not None:
                assert not rec.residue, "residue must be False when error is set"
    finally:
        try:
            os.unlink(db_path)
        except OSError:
            pass


# ---------------------------------------------------------------------------
# Task 2.4 — Exact, normalised, fuzzy match modes
# ---------------------------------------------------------------------------

def test_exact_match_mode():
    """Scan a text file containing the target; assert match_type == 'exact'."""
    with tempfile.NamedTemporaryFile(
        suffix=".txt", mode="w", encoding="utf-8", delete=False
    ) as f:
        f.write("John Smith lives in London\n")
        txt_path = f.name

    try:
        si = StorageInspector()
        records = si.scan([txt_path], "John Smith")
        hits = [r for r in records if r.residue]
        assert hits, "Expected at least one residue=True record for exact match"
        assert all(r.match_type == "exact" for r in hits), (
            f"Expected match_type='exact', got: {[r.match_type for r in hits]}"
        )
    finally:
        try:
            os.unlink(txt_path)
        except OSError:
            pass


def test_normalised_match_mode():
    """Scan a text file; a case-folded target should match via exact or normalised."""
    with tempfile.NamedTemporaryFile(
        suffix=".txt", mode="w", encoding="utf-8", delete=False
    ) as f:
        f.write("Hello World cafe\n")
        txt_path = f.name

    try:
        si = StorageInspector()
        records = si.scan([txt_path], "hello world cafe")
        hits = [r for r in records if r.residue]
        assert hits, "Expected at least one residue=True record for normalised match"
        assert all(r.match_type in ("exact", "normalised") for r in hits), (
            f"Expected match_type in ('exact', 'normalised'), got: {[r.match_type for r in hits]}"
        )
    finally:
        try:
            os.unlink(txt_path)
        except OSError:
            pass


def test_fuzzy_match_mode():
    """Scan a text file with significant token overlap; assert residue=True with match_type='fuzzy'."""
    # Content has many overlapping tokens with the target but is not an exact/normalised match
    content = "birthday party celebration event john special occasion gathering festivity\n"
    target = "birthday celebration john special gathering occasion"

    with tempfile.NamedTemporaryFile(
        suffix=".txt", mode="w", encoding="utf-8", delete=False
    ) as f:
        f.write(content)
        txt_path = f.name

    try:
        si = StorageInspector()
        records = si.scan([txt_path], target)
        hits = [r for r in records if r.residue]
        assert hits, (
            f"Expected at least one residue=True record for fuzzy match, got: {records}"
        )
        assert all(r.match_type == "fuzzy" for r in hits), (
            f"Expected match_type='fuzzy', got: {[r.match_type for r in hits]}"
        )
    finally:
        try:
            os.unlink(txt_path)
        except OSError:
            pass


# ---------------------------------------------------------------------------
# Task 2.5 — Missing path returns residue=False with non-empty error
# ---------------------------------------------------------------------------

def test_missing_path_returns_error():
    """Scanning a nonexistent path returns residue=False with a non-empty error."""
    nonexistent = "/this/path/does/not/exist/at/all_12345.db"
    si = StorageInspector()
    records = si.scan([nonexistent], "anything")
    assert records, "Expected at least one record for missing path"
    assert all(not r.residue for r in records), (
        "All records must have residue=False for a missing path"
    )
    assert any(r.error for r in records), (
        "At least one record must have a non-empty error for a missing path"
    )


# ---------------------------------------------------------------------------
# Task 2.6 — Unsupported file type returns error "unsupported file type"
# ---------------------------------------------------------------------------

def test_unsupported_file_type_returns_error():
    """A binary .xyz file returns residue=False and error='unsupported file type'."""
    with tempfile.NamedTemporaryFile(suffix=".xyz", delete=False) as f:
        f.write(b"\x00\x01\x02\xff")
        xyz_path = f.name

    try:
        si = StorageInspector()
        records = si.scan([xyz_path], "anything")
        assert records, "Expected at least one record for unsupported file type"
        assert all(not r.residue for r in records), (
            "All records must have residue=False for unsupported file type"
        )
        assert any(r.error == "unsupported file type" for r in records), (
            f"Expected at least one record with error='unsupported file type', got: {[r.error for r in records]}"
        )
    finally:
        try:
            os.unlink(xyz_path)
        except OSError:
            pass


# ---------------------------------------------------------------------------
# Task 2.7 — JSON and YAML scanning against known fixtures
# ---------------------------------------------------------------------------

def test_json_scan_hit():
    """JSON file: scan for 'Alice' returns residue=True."""
    data = {"name": "Alice", "note": "Alice visited Paris"}
    with tempfile.NamedTemporaryFile(
        suffix=".json", mode="w", encoding="utf-8", delete=False
    ) as f:
        json.dump(data, f)
        json_path = f.name

    try:
        si = StorageInspector()
        records = si.scan([json_path], "Alice")
        assert any(r.residue for r in records), (
            "Expected residue=True when scanning JSON for 'Alice'"
        )
    finally:
        try:
            os.unlink(json_path)
        except OSError:
            pass


def test_json_scan_no_hit():
    """JSON file: scan for 'Bob' returns all residue=False."""
    data = {"name": "Alice", "note": "Alice visited Paris"}
    with tempfile.NamedTemporaryFile(
        suffix=".json", mode="w", encoding="utf-8", delete=False
    ) as f:
        json.dump(data, f)
        json_path = f.name

    try:
        si = StorageInspector()
        records = si.scan([json_path], "Bob")
        assert all(not r.residue for r in records), (
            "Expected all residue=False when scanning JSON for 'Bob'"
        )
    finally:
        try:
            os.unlink(json_path)
        except OSError:
            pass


def test_yaml_scan_hit():
    """YAML file: scan for 'Bob' returns residue=True."""
    yaml_content = "name: Bob\ncity: Berlin\n"
    with tempfile.NamedTemporaryFile(
        suffix=".yaml", mode="w", encoding="utf-8", delete=False
    ) as f:
        f.write(yaml_content)
        yaml_path = f.name

    try:
        si = StorageInspector()
        records = si.scan([yaml_path], "Bob")
        assert any(r.residue for r in records), (
            "Expected residue=True when scanning YAML for 'Bob'"
        )
    finally:
        try:
            os.unlink(yaml_path)
        except OSError:
            pass


def test_yaml_scan_no_hit():
    """YAML file: scan for 'Alice' returns all residue=False."""
    yaml_content = "name: Bob\ncity: Berlin\n"
    with tempfile.NamedTemporaryFile(
        suffix=".yaml", mode="w", encoding="utf-8", delete=False
    ) as f:
        f.write(yaml_content)
        yaml_path = f.name

    try:
        si = StorageInspector()
        records = si.scan([yaml_path], "Alice")
        assert all(not r.residue for r in records), (
            "Expected all residue=False when scanning YAML for 'Alice'"
        )
    finally:
        try:
            os.unlink(yaml_path)
        except OSError:
            pass
