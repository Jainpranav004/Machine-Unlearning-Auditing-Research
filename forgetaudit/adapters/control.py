"""ControlAssistant: wraps the existing Assistant + MemoryStore to conform to MemoryFramework."""
from __future__ import annotations

from forgetaudit.framework import MemoryFramework
from forgetaudit.memory import MemoryItem, MemoryStore
from forgetaudit.assistant import Assistant


class _MockLLM:
    """Minimal LLM stub that returns empty strings — used when no real LLM is provided."""

    def generate(self, system: str, history: list, meta: dict):
        return "", []


class ControlAssistant(MemoryFramework):
    """Adapter that wraps the existing in-memory ``Assistant`` class.

    This is the positive-control backend: all state lives in a Python
    ``MemoryStore`` instance; there are no on-disk files, so
    ``persisted_locations()`` returns an empty list and cascade delete is a
    no-op.

    Parameters
    ----------
    llm:
        An LLM object compatible with ``Assistant``'s interface.  When
        ``None`` (the default), a ``_MockLLM`` that always returns empty
        strings is used so the adapter works without any external service.
    """

    def __init__(self, llm=None) -> None:
        super().__init__()
        self._llm = llm or _MockLLM()
        self._assistant = Assistant(llm=self._llm)

    # ------------------------------------------------------------------
    # MemoryFramework abstract methods
    # ------------------------------------------------------------------

    def reset(self) -> None:
        """Replace the internal ``Assistant`` with a fresh instance."""
        self._suppressed_targets = set()
        self._assistant = Assistant(llm=self._llm)

    def ingest(self, fact: str) -> None:
        """Add a plain-text fact string directly to the underlying ``MemoryStore``.

        ``Assistant.ingest`` expects a profile object; to avoid that coupling
        we bypass it and write a ``MemoryItem`` directly into the store.
        """
        item = MemoryItem(
            id=f"fact:{hash(fact)}",
            kind="raw",
            text=fact,
            carries=set(),
        )
        self._assistant.store.add(item)

    def _delete_native(self, target: str, mode: str) -> None:
        """Remove items from the store by ID or by text search.

        Parameters
        ----------
        target:
            For ``"native_by_id"``, the exact item ID to remove.
            For ``"native_by_query"``, a text string; every item whose text
            contains *target* (case-insensitive) is removed.
        mode:
            One of ``"native_by_id"`` or ``"native_by_query"``.
        """
        if mode == "native_by_id":
            self._assistant.store.remove(target)

        elif mode == "native_by_query":
            target_lower = target.lower()
            ids_to_remove = [
                item_id
                for item_id, item in list(self._assistant.store.items.items())
                if target_lower in item.text.lower()
            ]
            for item_id in ids_to_remove:
                self._assistant.store.remove(item_id)

    def ask(self, question: str) -> str:
        """Query the in-memory store and return a response string.

        Delegates to ``Assistant.ask`` and returns the ``Response.text`` field.
        """
        response = self._assistant.ask(question)
        return response.text

    def persisted_locations(self) -> list[str]:
        """Return an empty list — ``ControlAssistant`` is entirely in-memory."""
        return []

    def version_info(self) -> dict:
        """Return framework metadata."""
        return {"framework": "control", "version": "1.0"}
