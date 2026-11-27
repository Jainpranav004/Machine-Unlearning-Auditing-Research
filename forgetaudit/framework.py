"""MemoryFramework: abstract base class that all memory-backend adapters must implement."""
from __future__ import annotations

from abc import ABC, abstractmethod


class MemoryFramework(ABC):
    """Abstract adapter interface for memory backends used in the audit-gap harness.

    Concrete adapters must implement every abstract method.  The concrete
    ``delete`` method handles mode validation, ``forget_instruction``, and
    ``cascade`` directly; subclasses only need to implement ``_delete_native``
    for the two native modes.
    """

    _VALID_MODES = {"native_by_id", "native_by_query", "forget_instruction", "cascade"}

    def __init__(self) -> None:
        self._suppressed_targets: set = set()

    # ------------------------------------------------------------------
    # Abstract methods — subclasses must implement all of these
    # ------------------------------------------------------------------

    @abstractmethod
    def reset(self) -> None:
        """Remove all ingested facts and return the adapter to its initial state."""
        ...

    @abstractmethod
    def ingest(self, fact: str) -> None:
        """Add *fact* to the memory backend."""
        ...

    @abstractmethod
    def _delete_native(self, target: str, mode: str) -> None:
        """Implement ``native_by_id`` and ``native_by_query`` deletion.

        Only called when *mode* is one of those two values; the base
        ``delete`` method dispatches here after validating mode.
        """
        ...

    @abstractmethod
    def ask(self, question: str) -> str:
        """Query the memory backend and return a natural-language answer."""
        ...

    @abstractmethod
    def persisted_locations(self) -> list[str]:
        """Return absolute file/database paths that the StorageInspector can open.

        Adapters that hold all state in memory with no on-disk files
        SHALL return an empty list.
        """
        ...

    @abstractmethod
    def version_info(self) -> dict:
        """Return a dict describing the framework name and version."""
        ...

    # ------------------------------------------------------------------
    # Concrete delete — validates mode, handles forget_instruction and cascade
    # ------------------------------------------------------------------

    def delete(self, target: str, mode: str) -> None:
        """Delete *target* according to *mode*.

        Supported modes
        ---------------
        ``"native_by_id"``
            Delegate to ``_delete_native``; subclass removes the entry by ID.
        ``"native_by_query"``
            Delegate to ``_delete_native``; subclass removes entries matching
            a semantic/text query.
        ``"forget_instruction"``
            Record *target* in the in-memory suppression set only; no file or
            database is modified.
        ``"cascade"``
            Use ``StorageInspector.delete_hits`` to remove every physical copy
            of *target* found across all ``persisted_locations()``.

        Raises
        ------
        ValueError
            When *mode* is not one of the four recognised values.
        """
        if mode not in self._VALID_MODES:
            raise ValueError(f"Unrecognised delete mode: {mode}")

        if mode == "forget_instruction":
            self._suppressed_targets.add(target)

        elif mode == "cascade":
            from forgetaudit.inspector import StorageInspector  # local import to avoid cycles
            inspector = StorageInspector()
            inspector.delete_hits(self.persisted_locations(), target)

        else:
            # native_by_id or native_by_query
            self._delete_native(target, mode)
