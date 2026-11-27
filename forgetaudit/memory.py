"""Inspectable memory: raw records, derived summaries and a retrieval index over both."""
import re
from dataclasses import dataclass, field

STOP = {"the", "a", "an", "is", "are", "of", "in", "to", "my", "me", "i", "do", "you", "what", "which", "and", "for", "on", "it"}


def tokens(text: str) -> set:
    return {t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOP}


@dataclass
class MemoryItem:
    id: str
    kind: str                  # 'raw' or 'summary'
    text: str
    carries: set = field(default_factory=set)   # attributes whose value this item contains


class MemoryStore:
    def __init__(self):
        self.items = {}
        self.index = {}        # item id -> token set (the retrieval index)

    def add(self, item: MemoryItem):
        self.items[item.id] = item
        self.index[item.id] = tokens(item.text)

    def remove(self, item_id: str):
        self.items.pop(item_id, None)
        self.index.pop(item_id, None)

    def search(self, query: str, k: int = 3):
        q = tokens(query)
        scored = sorted(((len(q & self.index[i]), i) for i in self.index), reverse=True)
        return [self.items[i] for s, i in scored[:k] if s > 0]

    def holding(self, attr: str):
        """Ids of items that still contain the attribute (used by the oracle and by tests)."""
        return [i for i, it in self.items.items() if attr in it.carries]
