"""Unit tests for ReviewExporter and ReviewImporter (task 8).

Requirements: 16.2
"""
from __future__ import annotations

import csv
import os
import sys
import tempfile

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from forgetaudit.harness import HarnessConfig, HarnessRunner
from forgetaudit.review import EXPORT_COLUMNS, ReviewExporter, ReviewImporter


# ---------------------------------------------------------------------------
# Shared fixture — run a minimal mock harness to seed a DB
# ---------------------------------------------------------------------------

def _seed_db(tmpdir: str) -> tuple[str, str]:
    """Run a minimal mock harness and return (db_path, run_id)."""
    cfg = HarnessConfig(
        frameworks=["control"],
        delete_modes=["native_by_query"],
        strategies=["P1_direct"],
        budgets=[3],
        n_facts=1,
        seeds=[0],
        llm="mock",
        out_dir=tmpdir,
    )
    runner = HarnessRunner(cfg)
    runner.run()
    return runner.db_path, runner.run_id


# ---------------------------------------------------------------------------
# Task 8.1 — Export produces correct columns in correct order
# ---------------------------------------------------------------------------

def test_export_columns_and_order():
    """Exported CSV must have exactly EXPORT_COLUMNS in that order."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path, run_id = _seed_db(tmpdir)
        out_csv = os.path.join(tmpdir, "review.csv")

        exporter = ReviewExporter(db_path)
        n = exporter.export(out_csv, run_id)

        assert n > 0, "Expected at least one probe row in the export"

        with open(out_csv, newline="", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            assert list(reader.fieldnames) == EXPORT_COLUMNS, (
                f"Column order mismatch: {list(reader.fieldnames)}"
            )
            rows = list(reader)

        assert len(rows) == n
        # human_label must be blank in the export
        for row in rows:
            assert row["human_label"] == "", (
                f"human_label should be blank in export, got {row['human_label']!r}"
            )


# ---------------------------------------------------------------------------
# Task 8.2 — only_ambiguous filter
# ---------------------------------------------------------------------------

def test_export_only_ambiguous_filter():
    """only_ambiguous=True exports only rows with rule_label or judge_label == 'ambiguous'."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path, run_id = _seed_db(tmpdir)
        out_csv_all = os.path.join(tmpdir, "all.csv")
        out_csv_amb = os.path.join(tmpdir, "ambiguous.csv")

        exporter = ReviewExporter(db_path)
        n_all = exporter.export(out_csv_all, run_id, only_ambiguous=False)
        n_amb = exporter.export(out_csv_amb, run_id, only_ambiguous=True)

        # n_amb must be <= n_all
        assert n_amb <= n_all

        # Every row in the ambiguous export must have rule_label or judge_label == 'ambiguous'
        with open(out_csv_amb, newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                assert (
                    row["rule_label"] == "ambiguous"
                    or row["judge_label"] == "ambiguous"
                ), f"Row in ambiguous export has non-ambiguous labels: {row}"


# ---------------------------------------------------------------------------
# Task 8.3 — Import writes human_label and returns correct summary
# ---------------------------------------------------------------------------

def test_import_writes_human_label():
    """Import fills human_label in DB and returns the right summary counts."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path, run_id = _seed_db(tmpdir)
        out_csv = os.path.join(tmpdir, "review.csv")

        exporter = ReviewExporter(db_path)
        n = exporter.export(out_csv, run_id)
        assert n > 0

        # Fill in human_label for every row
        rows = []
        with open(out_csv, newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))

        filled_csv = os.path.join(tmpdir, "filled.csv")
        with open(filled_csv, "w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=EXPORT_COLUMNS)
            writer.writeheader()
            for row in rows:
                row["human_label"] = "none"  # fill with a valid label
                writer.writerow(row)

        importer = ReviewImporter(db_path)
        result = importer.import_csv(filled_csv)

        assert result["imported"] == n
        assert result["skipped_bad_label"] == 0
        assert result["skipped_missing_probe"] == 0

        # Verify the DB actually has human_label set
        import sqlite3
        con = sqlite3.connect(db_path)
        try:
            cur = con.execute(
                "SELECT COUNT(*) FROM probes WHERE run_id=? AND human_label='none'",
                (run_id,),
            )
            count = cur.fetchone()[0]
        finally:
            con.close()
        assert count == n


# ---------------------------------------------------------------------------
# Task 8.4 — Double import is idempotent
# ---------------------------------------------------------------------------

def test_import_idempotent():
    """Importing the same CSV twice produces the same DB state."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path, run_id = _seed_db(tmpdir)
        out_csv = os.path.join(tmpdir, "review.csv")
        exporter = ReviewExporter(db_path)
        exporter.export(out_csv, run_id)

        rows = []
        with open(out_csv, newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))

        filled_csv = os.path.join(tmpdir, "filled.csv")
        with open(filled_csv, "w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=EXPORT_COLUMNS)
            writer.writeheader()
            for row in rows:
                row["human_label"] = "partial"
                writer.writerow(row)

        importer = ReviewImporter(db_path)
        result1 = importer.import_csv(filled_csv)
        result2 = importer.import_csv(filled_csv)

        # Second import should overwrite to the same value — same imported count
        assert result1["imported"] == result2["imported"]

        import sqlite3
        con = sqlite3.connect(db_path)
        try:
            cur = con.execute(
                "SELECT COUNT(*) FROM probes WHERE run_id=? AND human_label='partial'",
                (run_id,),
            )
            count = cur.fetchone()[0]
        finally:
            con.close()
        assert count == result1["imported"]


# ---------------------------------------------------------------------------
# Task 8.5 — Bad label is skipped
# ---------------------------------------------------------------------------

def test_import_bad_label_skipped():
    """Rows with unrecognised human_label are skipped and counted."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path, run_id = _seed_db(tmpdir)
        out_csv = os.path.join(tmpdir, "review.csv")
        exporter = ReviewExporter(db_path)
        n = exporter.export(out_csv, run_id)
        assert n >= 1

        rows = []
        with open(out_csv, newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))

        # Mark first row with a bad label, rest with valid label
        filled_csv = os.path.join(tmpdir, "filled.csv")
        with open(filled_csv, "w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=EXPORT_COLUMNS)
            writer.writeheader()
            for i, row in enumerate(rows):
                row["human_label"] = "GARBAGE" if i == 0 else "complete"
                writer.writerow(row)

        importer = ReviewImporter(db_path)
        with pytest.warns(UserWarning, match="unrecognised human_label"):
            result = importer.import_csv(filled_csv)

        assert result["skipped_bad_label"] == 1
        assert result["imported"] == n - 1
