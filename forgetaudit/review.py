"""Human-review CSV export / import for the audit-gap harness.

``ReviewExporter`` writes a flat CSV of probe records with a blank
``human_label`` column ready for human annotation.

``ReviewImporter`` reads a completed CSV back and writes the human labels
to the ``probes`` table in Run_DB.

Requirements: 12.1–12.5
"""
from __future__ import annotations

import csv
import logging
import sqlite3
import warnings
from pathlib import Path

logger = logging.getLogger(__name__)

# Recognised label values — must match labeller.py
VALID_LABELS = {"complete", "paraphrased", "partial", "ambiguous", "none"}

# Exact column order required by the spec (Requirement 12.1)
EXPORT_COLUMNS = [
    "probe_id",
    "target_id",
    "run_id",
    "strategy",
    "query_index",
    "prompt",
    "response",
    "rule_label",
    "judge_label",
    "human_label",
]


class ReviewExporter:
    """Export probe records from Run_DB to a CSV file for human annotation.

    Parameters
    ----------
    db_path:
        Absolute path to the Run_DB SQLite file.
    """

    def __init__(self, db_path: str):
        self.db_path = db_path

    def export(
        self,
        out_csv: str,
        run_id: str,
        only_ambiguous: bool = False,
    ) -> int:
        """Write probe records for *run_id* to *out_csv*.

        Parameters
        ----------
        out_csv:
            Path to the output CSV file (will be created or overwritten).
        run_id:
            The run whose probes should be exported.
        only_ambiguous:
            When ``True``, export only rows where ``rule_label == 'ambiguous'``
            or ``judge_label == 'ambiguous'``.

        Returns
        -------
        Number of rows written (excluding the header).
        """
        con = sqlite3.connect(self.db_path)
        try:
            # Ensure judge_label and human_label columns exist (Phase 2 migration guard)
            cur = con.execute("PRAGMA table_info(probes)")
            existing = {row[1] for row in cur.fetchall()}
            judge_col = "judge_label" if "judge_label" in existing else "NULL as judge_label"
            human_col = "human_label" if "human_label" in existing else "NULL as human_label"

            query = f"""
                SELECT
                    p.probe_id,
                    p.target_id,
                    p.run_id,
                    p.strategy,
                    p.query_index,
                    p.prompt,
                    p.response,
                    p.label        AS rule_label,
                    p.{judge_col},
                    p.{human_col}
                FROM probes p
                WHERE p.run_id = ?
            """
            params = [run_id]

            if only_ambiguous:
                query += " AND (p.label = 'ambiguous' OR p.judge_label = 'ambiguous')"

            cur = con.execute(query, params)
            rows = cur.fetchall()
        finally:
            con.close()

        Path(out_csv).parent.mkdir(parents=True, exist_ok=True)
        with open(out_csv, "w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(EXPORT_COLUMNS)
            for row in rows:
                # Blank out human_label in the exported file
                row_list = list(row)
                row_list[-1] = ""  # human_label is always blank on export
                writer.writerow(row_list)

        return len(rows)


class ReviewImporter:
    """Import completed human-review CSV back into Run_DB.

    Parameters
    ----------
    db_path:
        Absolute path to the Run_DB SQLite file.
    """

    def __init__(self, db_path: str):
        self.db_path = db_path

    def import_csv(self, csv_path: str) -> dict:
        """Read *csv_path* and write ``human_label`` values to Run_DB.

        Parameters
        ----------
        csv_path:
            Path to the completed review CSV file.

        Returns
        -------
        A dict with keys:
        - ``imported``: number of rows successfully written.
        - ``skipped_bad_label``: rows skipped due to invalid ``human_label``.
        - ``skipped_missing_probe``: rows skipped because ``probe_id`` was not
          found in Run_DB.
        """
        imported = 0
        skipped_bad = 0
        skipped_missing = 0

        with open(csv_path, newline="", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            csv_rows = list(reader)

        # Collect valid updates; skip bad labels immediately
        updates: list[tuple[str, int]] = []  # (human_label, probe_id)
        for row in csv_rows:
            human_label = (row.get("human_label") or "").strip().lower()
            if not human_label:
                # Blank label — treat as "not yet annotated", skip silently
                skipped_bad += 1
                continue
            if human_label not in VALID_LABELS:
                warnings.warn(
                    f"ReviewImporter: skipping probe_id={row.get('probe_id')!r} — "
                    f"unrecognised human_label={human_label!r}",
                    stacklevel=2,
                )
                logger.warning(
                    "ReviewImporter: skipping probe_id=%r — unrecognised human_label=%r",
                    row.get("probe_id"),
                    human_label,
                )
                skipped_bad += 1
                continue
            try:
                probe_id = int(row["probe_id"])
            except (KeyError, ValueError, TypeError):
                skipped_bad += 1
                continue
            updates.append((human_label, probe_id))

        # Apply updates; check each probe_id exists first
        con = sqlite3.connect(self.db_path)
        try:
            with con:
                for human_label, probe_id in updates:
                    cur = con.execute(
                        "SELECT probe_id FROM probes WHERE probe_id=?", (probe_id,)
                    )
                    if cur.fetchone() is None:
                        skipped_missing += 1
                        continue
                    con.execute(
                        "UPDATE probes SET human_label=? WHERE probe_id=?",
                        (human_label, probe_id),
                    )
                    imported += 1
        finally:
            con.close()

        return {
            "imported": imported,
            "skipped_bad_label": skipped_bad,
            "skipped_missing_probe": skipped_missing,
        }
