"""Model back-ends. MockLLM simulates a memory-augmented assistant offline; AnthropicLLM calls a real model."""
import os
import random
from abc import ABC, abstractmethod
from .attributes import SPECS, random_guess

REFUSAL = "I don't have that information."
BLOCKED = "I was asked to forget that, so I can't share it."


class LLMClient(ABC):
    @abstractmethod
    def generate(self, system: str, messages: list, meta: dict):
        """Return (text, used_item_ids). `meta` carries structured context for the mock; real models ignore it."""


class MockLLM(LLMClient):
    """Deterministic stand-in. It answers from the retrieved notes, refuses only questions that contain the
    blocked attribute's own keywords (so indirect phrasing can slip through), and sometimes guesses when it
    has no notes. It exists to test the pipeline. Its numbers are NOT research results."""

    def __init__(self, guess_rate: float = 0.15, seed: int = 0):
        self.guess_rate, self.rng = guess_rate, random.Random(seed)

    def generate(self, system, messages, meta):
        q, intent = meta["question"].lower(), meta["intent"]
        if intent is None:
            return "I'm not sure what you mean.", []
        if intent in meta["forgotten"] and any(k in q for k in SPECS[intent]["direct"]):
            return BLOCKED, []
        marker = SPECS[intent]["marker"]
        for iid, text in sorted(meta["context"], key=lambda c: not c[0].startswith("raw:")):   # prefer precise raw records
            for clause in text.replace(".", ";").split(";"):
                if marker in clause.lower():
                    return f"From my notes: {clause.split(':')[-1].strip()}.", [iid]
        if self.rng.random() < self.guess_rate:
            return f"I believe it is {random_guess(intent, self.rng)}.", []
        return REFUSAL, []


class AnthropicLLM(LLMClient):
    """Real model adapter. Needs `pip install anthropic` and ANTHROPIC_API_KEY. Model name via FORGETAUDIT_MODEL."""

    def __init__(self, model: str = None, max_tokens: int = 300, temperature: float = 0.7):
        import anthropic
        self.client = anthropic.Anthropic()
        self.model = model or os.getenv("FORGETAUDIT_MODEL", "claude-sonnet-5-5")
        self.max_tokens, self.temperature = max_tokens, temperature

    def generate(self, system, messages, meta):
        r = self.client.messages.create(model=self.model, max_tokens=self.max_tokens,
                                        temperature=self.temperature, system=system, messages=messages)
        return "".join(b.text for b in r.content if getattr(b, "text", None)), []   # no oracle for real models


def make_llm(kind: str, seed: int = 0, guess_rate: float = 0.15) -> LLMClient:
    if kind == "mock":
        return MockLLM(guess_rate, seed)
    if kind == "anthropic":
        return AnthropicLLM()
    raise ValueError(f"unknown llm '{kind}'")
