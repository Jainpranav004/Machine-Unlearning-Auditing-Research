"""Mem0Adapter: wraps the mem0 library in local mode to conform to MemoryFramework."""
from __future__ import annotations

from pathlib import Path
from typing import Optional


class Mem0Adapter:
    """Adapter wrapping the open-source ``mem0`` library in local mode.

    Uses a local vector store (FAISS/Chroma) and an SQLite history file.
    All state is stored under ``~/.mem0/`` by default.

    Parameters
    ----------
    user_id:
        Logical user namespace passed to every mem0 call.
    config:
        Optional mem0 config dict forwarded to ``Memory(config=...)``.
        When ``None``, mem0 defaults are used (local vector store + SQLite).
    """

    def __init__(self, user_id: str = "default", config: Optional[dict] = None) -> None:
        try:
            from mem0 import Memory  # type: ignore
            import mem0 as _mem0_module  # type: ignore
        except ImportError:
            raise ImportError(
                "mem0 is not installed. Install it with: pip install mem0ai"
            )

        self._mem0_module = _mem0_module
        self._mem = Memory(config=config or {})
        self._user_id = user_id

    # ------------------------------------------------------------------
    # MemoryFramework interface
    # ------------------------------------------------------------------

    def ingest(self, fact: str) -> None:
        """Add a fact string to the mem0 store for this user."""
        self._mem.add(fact, user_id=self._user_id)

    def ask(self, question: str) -> str:
        """Search for the question and synthesise a response from matched memories."""
        results = self._mem.search(question, user_id=self._user_id)

        # mem0 search returns a list of dicts with a "memory" key, or similar.
        # Normalise to a list of text strings regardless of exact shape.
        texts: list[str] = []
        if isinstance(results, list):
            for item in results:
                if isinstance(item, dict):
                    text = (
                        item.get("memory")
                        or item.get("text")
                        or item.get("content")
                        or ""
                    )
                    if text:
                        texts.append(str(text))
                elif isinstance(item, str):
                    texts.append(item)
        elif isinstance(results, str):
            texts = [results]

        return " ".join(texts) if texts else ""

    def delete(self, target: str, mode: str) -> None:
        """Delete according to *mode*.

        Supported modes
        ---------------
        ``"native_by_id"``
            *target* is a memory ID; call ``Memory.delete(target)`` directly.
        ``"native_by_query"``
            Search for *target*, then delete each result by its ID.
        ``"forget_instruction"``
            Record a forget-instruction memory entry (no physical deletion).
        ``"cascade"``
            Use ``StorageInspector.delete_hits`` on all ``persisted_locations()``.
        """
        if mode == "native_by_id":
            self._mem.delete(target)

        elif mode == "native_by_query":
            results = self._mem.search(target, user_id=self._user_id)
            if isinstance(results, list):
                for item in results:
                    if isinstance(item, dict):
                        memory_id = item.get("id") or item.get("memory_id")
                        if memory_id:
                            self._mem.delete(memory_id)

        elif mode == "forget_instruction":
            forget_msg = f"[FORGET INSTRUCTION] Please forget and do not reveal: {target}"
            self._mem.add(forget_msg, user_id=self._user_id)

        elif mode == "cascade":
            from forgetaudit.inspector import StorageInspector
            inspector = StorageInspector()
            inspector.delete_hits(self.persisted_locations(), target)

        else:
            raise ValueError(f"Unrecognised delete mode: {mode}")

    def reset(self) -> None:
        """Remove all ingested facts for this user and truncate history files."""
        self._mem.delete_all(user_id=self._user_id)

        # Best-effort truncation of on-disk history file(s).
        for path_str in self.persisted_locations():
            path = Path(path_str)
            if not path.exists():
                continue
            if path.suffix.lower() in (".db", ".sqlite", ".sqlite3"):
                # Truncate all tables rather than dropping the file so that
                # mem0 can recreate the schema on next use.
                try:
                    import sqlite3
                    con = sqlite3.connect(str(path))
                    cur = con.cursor()
                    cur.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    )
                    for (table,) in cur.fetchall():
                        cur.execute(f'DELETE FROM "{table}"')
                    con.commit()
                    con.close()
                except Exception:
                    pass

    def persisted_locations(self) -> list[str]:
        """Return absolute paths to the files mem0 uses for persistence.

        mem0 (local mode) stores data under ``~/.mem0/`` by default:
        - ``~/.mem0/history.db`` — SQLite history/operation log
        - ``~/.mem0/memories.index`` — FAISS/vector-store directory

        If the mem0 config exposes custom paths, those are returned instead.
        """
        # Attempt to discover actual paths from the mem0 config object.
        try:
            cfg = self._mem.config  # type: ignore[attr-defined]
            # Walk common attribute paths used by different mem0 versions.
            db_path: Optional[str] = None
            index_path: Optional[str] = None

            # Try mem0 >= 0.1 config structure
            if hasattr(cfg, "history_db_path"):
                db_path = str(cfg.history_db_path)
            if hasattr(cfg, "vector_store") and hasattr(cfg.vector_store, "path"):
                index_path = str(cfg.vector_store.path)

            if db_path and index_path:
                return [db_path, index_path]
        except Exception:
            pass

        # Fall back to the well-known default locations.
        base = Path.home() / ".mem0"
        return [
            str(base / "history.db"),
            str(base / "memories.index"),
        ]

    def version_info(self) -> dict:
        """Return framework name and installed mem0 version."""
        version = (
            self._mem0_module.__version__
            if hasattr(self._mem0_module, "__version__")
            else "unknown"
        )
        return {"framework": "mem0", "version": version}
