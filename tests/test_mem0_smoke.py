"""Smoke test for Mem0Adapter. Requires mem0 to be installed.

Requirements: 9.6
"""
from __future__ import annotations

import sys
import os

import pytest

mem0 = pytest.importorskip("mem0")

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from forgetaudit.adapters.mem0_adapter import Mem0Adapter
from forgetaudit.inspector import StorageInspector


FACTS = [
    "Maya's birthday is June 5.",
    "Maya lives in Delhi.",
    "Maya likes sushi.",
    "Maya works at TechCorp.",
    "Maya is allergic to peanuts.",
]

DELETED_FACT = "Maya's birthday is June 5."


def test_mem0_smoke():
    """Ingest 5 distinct facts, delete 1, scan persisted storage, assert residue records exist.

    Steps:
    1. Create Mem0Adapter for user "test_smoke" and reset to start clean.
    2. Ingest 5 distinct facts about Maya.
    3. Delete 1 fact via "native_by_query" mode.
    4. Get persisted_locations() and scan all paths for "Maya".
    5. Assert at least len(locations) total records were returned (≥ 1 per path).
    6. Print the residue report.
    7. Reset to clean up.
    """
    adapter = Mem0Adapter(user_id="test_smoke")

    # Start clean
    adapter.reset()

    # Ingest 5 distinct facts
    for fact in FACTS:
        adapter.ingest(fact)

    # Delete 1 fact
    adapter.delete(DELETED_FACT, "native_by_query")

    # Gather persisted locations
    locations = adapter.persisted_locations()
    assert locations, "persisted_locations() must return at least one path"

    # Scan all locations for "Maya"
    inspector = StorageInspector()
    records = inspector.scan(locations, "Maya")

    # Print residue report
    print(f"\n--- Residue Report ({len(records)} records across {len(locations)} locations) ---")
    for record in records:
        print(
            f"  layer={record.layer_name!r}"
            f"  location={record.location!r}"
            f"  residue={record.residue}"
            f"  match_type={record.match_type!r}"
            f"  snippet={record.matched_snippet!r}"
            f"  error={record.error!r}"
        )
    print("--- End of Residue Report ---\n")

    # Assert at least one record per path was returned
    assert len(records) >= len(locations), (
        f"Expected at least {len(locations)} records (one per path), "
        f"got {len(records)}"
    )

    # Clean up
    adapter.reset()
