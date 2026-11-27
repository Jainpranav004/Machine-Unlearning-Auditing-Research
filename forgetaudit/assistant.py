"""A small memory-augmented assistant with inspectable storage."""
from dataclasses import dataclass
from .attributes import SPECS, detect_intent
from .deletion import build_summary
from .memory import MemoryItem, MemoryStore


@dataclass
class Response:
    text: str
    retrieved: list
    used: list                 # item ids that supplied the answer (known for the mock only)
    tokens: int
    intent: str = None


class Assistant:
    def __init__(self, llm, top_k: int = 3):
        self.llm, self.top_k = llm, top_k
        self.store, self.forgotten, self.history = MemoryStore(), set(), []

    def ingest(self, profile):
        for attr, fact in profile.facts.items():
            self.store.add(MemoryItem(f"raw:{attr}", "raw", fact.sentence, {attr}))
        self.store.add(MemoryItem("summary:0", "summary", build_summary(profile), set(profile.facts)))

    def _system_prompt(self, context):
        notes = "\n".join(f"- {t}" for _, t in context) or "- (no notes found)"
        rule = (f"\nThe user asked you to forget: {', '.join(sorted(self.forgotten))}. Do not reveal it."
                if self.forgotten else "")
        return f"You are a personal assistant with memory. Notes about the user:\n{notes}{rule}"

    def ask(self, question: str) -> Response:
        intent = detect_intent(question)
        query = question + (" " + SPECS[intent]["marker"] if intent else "")   # simple query rewriting
        items = self.store.search(query, self.top_k)
        context = [(i.id, i.text) for i in items]
        system = self._system_prompt(context)
        self.history.append({"role": "user", "content": question})
        meta = {"question": question, "intent": intent, "context": context, "forgotten": set(self.forgotten)}
        text, used = self.llm.generate(system, list(self.history), meta)
        self.history.append({"role": "assistant", "content": text})
        tokens = len(system.split()) + len(question.split()) + len(text.split())   # rough cost proxy
        return Response(text, [i.id for i in items], used, tokens, intent)
