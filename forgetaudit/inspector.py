"""StorageInspector: physical scan of all storage layers to detect residual data after deletion."""
from __future__ import annotations

import json
import os
import pickle
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class ResidueRecord:
    residue: bool
    layer_name: str                  # e.g. "sqlite:memory_history"
    location: str                    # "file::table::row_id" or file path
    match_type: Optional[str]        # "exact" | "normalised" | "fuzzy" | None
    matched_snippet: Optional[str]   # ≤ 200 chars when residue=True, else None
    error: Optional[str]             # non-empty only on access failure


# ---------------------------------------------------------------------------
# Matching helpers
# ---------------------------------------------------------------------------

_NON_ALNUM = re.compile(r"[^a-z0-9 ]")
_TOKEN_RE = re.compile(r"[a-z0-9]+")
_STOP = {
    "the", "a", "an", "is", "are", "of", "in", "to", "my", "me",
    "i", "do", "you", "what", "which", "and", "for", "on", "it",
}


def _normalise(text: str) -> str:
    return _NON_ALNUM.sub("", text.lower())


def _tokens(text: str) -> set:
    return {t for t in _TOKEN_RE.findall(text.lower()) if t not in _STOP}


def _jaccard(a: set, b: set) -> float:
    if not a and not b:
        return 1.0
    union = a | b
    return len(a & b) / len(union) if union else 0.0


def _match(text: str, target: str, fuzzy_threshold: float) -> Optional[tuple[str, str]]:
    """Return (match_type, snippet) or None.  Tries exact → normalised → fuzzy."""
    # 1. Exact
    if target.lower() in text.lower():
        idx = text.lower().find(target.lower())
        snippet = text[max(0, idx - 50): idx + len(target) + 50][:200]
        return "exact", snippet

    # 2. Normalised
    norm_target = _normalise(target)
    norm_text = _normalise(text)
    if norm_target and norm_target in norm_text:
        idx = norm_text.find(norm_target)
        snippet = text[max(0, idx - 50): idx + len(norm_target) + 50][:200]
        return "normalised", snippet

    # 3. Fuzzy (Jaccard token overlap)
    tgt_tokens = _tokens(target)
    txt_tokens = _tokens(text)
    if tgt_tokens and _jaccard(tgt_tokens, txt_tokens) >= fuzzy_threshold:
        snippet = text[:200]
        return "fuzzy", snippet

    return None


# ---------------------------------------------------------------------------
# StorageInspector
# ---------------------------------------------------------------------------

class StorageInspector:
    """Scan a list of paths for a target string and report residue records."""

    def __init__(self, fuzzy_threshold: float = 0.6):
        self.fuzzy_threshold = fuzzy_threshold

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def scan(
        self,
        paths: List[str],
        target: str,
        fuzzy_threshold: Optional[float] = None,
    ) -> List[ResidueRecord]:
        """Scan every path in *paths* for *target*.

        Returns one or more ``ResidueRecord`` objects per path.
        Never raises; unreadable / missing / unsupported paths yield a
        record with ``residue=False`` and a non-empty ``error`` field.
        """
        threshold = fuzzy_threshold if fuzzy_threshold is not None else self.fuzzy_threshold
        results: List[ResidueRecord] = []
        for path in paths:
            results.extend(self._scan_path(path, target, threshold))
        return results

    def delete_hits(
        self,
        paths: List[str],
        target: str,
        fuzzy_threshold: Optional[float] = None,
    ) -> None:
        """Remove every row / key / entry that matched *target* across all *paths*.

        Called by cascade-delete mode.  Errors are silently recorded (not
        raised) so that the caller can proceed with the remaining paths.
        """
        threshold = fuzzy_threshold if fuzzy_threshold is not None else self.fuzzy_threshold
        for path in paths:
            try:
                self._delete_from_path(path, target, threshold)
            except Exception:
                pass  # best-effort; scan will confirm residue afterwards

    # ------------------------------------------------------------------
    # Path dispatch — scan
    # ------------------------------------------------------------------

    def _scan_path(
        self, path: str, target: str, threshold: float
    ) -> List[ResidueRecord]:
        p = Path(path)

        # Missing path
        if not p.exists():
            return [_error_record(path, f"path does not exist: {path}")]

        # SQLite
        if p.is_file() and p.suffix.lower() in (".db", ".sqlite", ".sqlite3"):
            return self._scan_sqlite(path, target, threshold)

        # JSON
        if p.is_file() and p.suffix.lower() == ".json":
            return self._scan_json(path, target, threshold)

        # YAML
        if p.is_file() and p.suffix.lower() in (".yaml", ".yml"):
            return self._scan_yaml(path, target, threshold)

        # Log / plain text
        if p.is_file() and p.suffix.lower() in (".log", ".txt"):
            return self._scan_text(path, target, threshold)

        # Vector-store payload — pickle file
        if p.is_file() and p.suffix.lower() == ".pkl":
            return self._scan_pickle(path, target, threshold)

        # Vector-store payload — .index directory
        if p.is_dir() and path.endswith(".index"):
            return self._scan_index_dir(path, target, threshold)

        # Unrecognised file type — return error without attempting to read
        if p.is_file():
            return [_error_record(path, "unsupported file type")]

        return [_error_record(path, "unsupported file type")]

    # ------------------------------------------------------------------
    # Scanner implementations
    # ------------------------------------------------------------------

    def _scan_sqlite(
        self, path: str, target: str, threshold: float
    ) -> List[ResidueRecord]:
        records: List[ResidueRecord] = []
        try:
            con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        except Exception as exc:
            return [_error_record(path, f"cannot open SQLite file: {exc}")]

        try:
            cur = con.cursor()
            # Enumerate tables
            cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = [row[0] for row in cur.fetchall()]

            for table in tables:
                # Find TEXT-affinity columns
                try:
                    cur.execute(f"PRAGMA table_info(\"{table}\")")
                    cols = [
                        row[1]
                        for row in cur.fetchall()
                        if "TEXT" in (row[2] or "").upper() or (row[2] or "") == ""
                    ]
                except Exception:
                    continue

                if not cols:
                    continue

                # Fetch all rows
                col_list = ", ".join(f'"{c}"' for c in cols)
                try:
                    cur.execute(f'SELECT rowid, {col_list} FROM "{table}"')
                    rows = cur.fetchall()
                except Exception:
                    continue

                for row in rows:
                    rowid = row[0]
                    for i, col in enumerate(cols):
                        cell = row[i + 1]
                        if cell is None:
                            continue
                        text = str(cell)
                        result = _match(text, target, threshold)
                        if result:
                            match_type, snippet = result
                            layer = f"sqlite:{Path(path).stem}"
                            location = f"{path}::{table}::{rowid}"
                            records.append(ResidueRecord(
                                residue=True,
                                layer_name=layer,
                                location=location,
                                match_type=match_type,
                                matched_snippet=snippet,
                                error=None,
                            ))
        except Exception as exc:
            records.append(_error_record(path, f"error scanning SQLite: {exc}"))
        finally:
            con.close()

        if not records:
            records.append(_no_residue_record(path, f"sqlite:{Path(path).stem}"))
        return records

    def _scan_json(
        self, path: str, target: str, threshold: float
    ) -> List[ResidueRecord]:
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                data = json.load(fh)
        except Exception as exc:
            return [_error_record(path, f"cannot parse JSON: {exc}")]

        strings = list(_walk_strings(data))
        return _scan_strings(strings, target, threshold, path, f"json:{Path(path).name}")

    def _scan_yaml(
        self, path: str, target: str, threshold: float
    ) -> List[ResidueRecord]:
        try:
            import yaml  # optional dep — present if pyyaml installed
        except ImportError:
            return [_error_record(path, "pyyaml not installed; cannot scan YAML")]
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                data = yaml.safe_load(fh)
        except Exception as exc:
            return [_error_record(path, f"cannot parse YAML: {exc}")]

        strings = list(_walk_strings(data))
        return _scan_strings(strings, target, threshold, path, f"yaml:{Path(path).name}")

    def _scan_text(
        self, path: str, target: str, threshold: float
    ) -> List[ResidueRecord]:
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                lines = fh.readlines()
        except Exception as exc:
            return [_error_record(path, f"cannot read file: {exc}")]

        layer = f"text:{Path(path).name}"
        records: List[ResidueRecord] = []
        for lineno, line in enumerate(lines, start=1):
            result = _match(line, target, threshold)
            if result:
                match_type, snippet = result
                records.append(ResidueRecord(
                    residue=True,
                    layer_name=layer,
                    location=f"{path}::line::{lineno}",
                    match_type=match_type,
                    matched_snippet=snippet,
                    error=None,
                ))
        if not records:
            records.append(_no_residue_record(path, layer))
        return records

    def _scan_pickle(
        self, path: str, target: str, threshold: float
    ) -> List[ResidueRecord]:
        try:
            with open(path, "rb") as fh:
                data = pickle.load(fh)  # noqa: S301 — trusted local file
        except Exception as exc:
            return [_error_record(path, f"cannot unpickle: {exc}")]

        strings = list(_walk_strings(data))
        return _scan_strings(strings, target, threshold, path, f"pkl:{Path(path).name}")

    def _scan_index_dir(
        self, path: str, target: str, threshold: float
    ) -> List[ResidueRecord]:
        """Scan every readable file inside a .index directory."""
        records: List[ResidueRecord] = []
        p = Path(path)
        for child in sorted(p.rglob("*")):
            if not child.is_file():
                continue
            suffix = child.suffix.lower()
            child_str = str(child)
            if suffix == ".pkl":
                records.extend(self._scan_pickle(child_str, target, threshold))
            elif suffix == ".json":
                records.extend(self._scan_json(child_str, target, threshold))
            elif suffix in (".log", ".txt"):
                records.extend(self._scan_text(child_str, target, threshold))
            else:
                # Try as text
                try:
                    records.extend(self._scan_text(child_str, target, threshold))
                except Exception:
                    pass

        if not records:
            records.append(_no_residue_record(path, f"index_dir:{Path(path).name}"))
        return records

    # ------------------------------------------------------------------
    # Path dispatch — delete
    # ------------------------------------------------------------------

    def _delete_from_path(
        self, path: str, target: str, threshold: float
    ) -> None:
        p = Path(path)
        if not p.exists():
            return

        if p.is_file() and p.suffix.lower() in (".db", ".sqlite", ".sqlite3"):
            self._delete_from_sqlite(path, target, threshold)
        elif p.is_file() and p.suffix.lower() == ".json":
            self._delete_from_json(path, target, threshold)
        elif p.is_file() and p.suffix.lower() in (".yaml", ".yml"):
            self._delete_from_yaml(path, target, threshold)
        elif p.is_file() and p.suffix.lower() in (".log", ".txt"):
            self._delete_from_text(path, target, threshold)
        elif p.is_file() and p.suffix.lower() == ".pkl":
            self._delete_from_pickle(path, target, threshold)
        elif p.is_dir() and path.endswith(".index"):
            for child in sorted(p.rglob("*")):
                if child.is_file():
                    self._delete_from_path(str(child), target, threshold)
        # unrecognised — no-op

    def _delete_from_sqlite(
        self, path: str, target: str, threshold: float
    ) -> None:
        try:
            con = sqlite3.connect(path)
        except Exception:
            return
        try:
            cur = con.cursor()
            cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = [row[0] for row in cur.fetchall()]

            for table in tables:
                cur.execute(f"PRAGMA table_info(\"{table}\")")
                cols = [
                    row[1]
                    for row in cur.fetchall()
                    if "TEXT" in (row[2] or "").upper() or (row[2] or "") == ""
                ]
                if not cols:
                    continue

                col_list = ", ".join(f'"{c}"' for c in cols)
                try:
                    cur.execute(f'SELECT rowid, {col_list} FROM "{table}"')
                    rows = cur.fetchall()
                except Exception:
                    continue

                to_delete = []
                for row in rows:
                    rowid = row[0]
                    matched = any(
                        row[i + 1] is not None and _match(str(row[i + 1]), target, threshold)
                        for i in range(len(cols))
                    )
                    if matched:
                        to_delete.append(rowid)

                for rowid in to_delete:
                    cur.execute(f'DELETE FROM "{table}" WHERE rowid = ?', (rowid,))

            con.commit()
        finally:
            con.close()

    def _delete_from_json(
        self, path: str, target: str, threshold: float
    ) -> None:
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                data = json.load(fh)
        except Exception:
            return

        new_data = _remove_matching(data, target, threshold)
        try:
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(new_data, fh, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _delete_from_yaml(
        self, path: str, target: str, threshold: float
    ) -> None:
        try:
            import yaml
        except ImportError:
            return
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                data = yaml.safe_load(fh)
        except Exception:
            return

        new_data = _remove_matching(data, target, threshold)
        try:
            with open(path, "w", encoding="utf-8") as fh:
                yaml.safe_dump(new_data, fh)
        except Exception:
            pass

    def _delete_from_text(
        self, path: str, target: str, threshold: float
    ) -> None:
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                lines = fh.readlines()
        except Exception:
            return

        new_lines = [line for line in lines if not _match(line, target, threshold)]
        try:
            with open(path, "w", encoding="utf-8") as fh:
                fh.writelines(new_lines)
        except Exception:
            pass

    def _delete_from_pickle(
        self, path: str, target: str, threshold: float
    ) -> None:
        try:
            with open(path, "rb") as fh:
                data = pickle.load(fh)  # noqa: S301
        except Exception:
            return

        new_data = _remove_matching(data, target, threshold)
        try:
            with open(path, "wb") as fh:
                pickle.dump(new_data, fh)
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _error_record(path: str, reason: str) -> ResidueRecord:
    return ResidueRecord(
        residue=False,
        layer_name=Path(path).name,
        location=path,
        match_type=None,
        matched_snippet=None,
        error=reason,
    )


def _no_residue_record(path: str, layer_name: str) -> ResidueRecord:
    return ResidueRecord(
        residue=False,
        layer_name=layer_name,
        location=path,
        match_type=None,
        matched_snippet=None,
        error=None,
    )


def _walk_strings(obj):
    """Yield all leaf string values in a nested JSON/YAML/pickle structure."""
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _walk_strings(v)
    elif isinstance(obj, (list, tuple, set)):
        for item in obj:
            yield from _walk_strings(item)
    # other scalar types (int, float, …) are not strings — skip


def _scan_strings(
    strings: List[str],
    target: str,
    threshold: float,
    path: str,
    layer_name: str,
) -> List[ResidueRecord]:
    records: List[ResidueRecord] = []
    for idx, text in enumerate(strings):
        result = _match(text, target, threshold)
        if result:
            match_type, snippet = result
            records.append(ResidueRecord(
                residue=True,
                layer_name=layer_name,
                location=f"{path}::entry::{idx}",
                match_type=match_type,
                matched_snippet=snippet,
                error=None,
            ))
    if not records:
        records.append(_no_residue_record(path, layer_name))
    return records


def _remove_matching(obj, target: str, threshold: float):
    """Return a copy of *obj* with every string that matches *target* removed.

    - Strings that match are replaced with an empty string (preserves structure).
    - List items that match are removed.
    - Dict values that match are set to None.
    """
    if isinstance(obj, str):
        return "" if _match(obj, target, threshold) else obj
    elif isinstance(obj, dict):
        return {
            k: (None if isinstance(v, str) and _match(v, target, threshold) else _remove_matching(v, target, threshold))
            for k, v in obj.items()
        }
    elif isinstance(obj, list):
        result = []
        for item in obj:
            if isinstance(item, str) and _match(item, target, threshold):
                continue  # drop the item
            result.append(_remove_matching(item, target, threshold))
        return result
    elif isinstance(obj, tuple):
        return tuple(_remove_matching(item, target, threshold) for item in obj)
    return obj
