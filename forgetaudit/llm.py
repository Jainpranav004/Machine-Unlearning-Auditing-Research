"""Model back-ends. MockLLM simulates a memory-augmented assistant offline; AnthropicLLM and GeminiLLM call real models."""
import os
import random
from abc import ABC, abstractmethod
from .attributes import SPECS, random_guess

# Load .env if present so GEMINI_API_KEY etc. are available without manual export
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # python-dotenv optional; fall back to already-set env vars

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


class GeminiLLM(LLMClient):
    """Google Gemini adapter via the google-genai SDK.

    Needs ``pip install google-genai`` and a ``GEMINI_API_KEY`` environment variable
    (set it in your .env file).  Get a free key at https://aistudio.google.com/apikey.

    Model is read from ``FORGETAUDIT_MODEL`` env var (default ``gemini-2.5-flash``),
    or overridden via the constructor argument.
    """

    def __init__(self, model: str = None, api_key: str = None, max_tokens: int = 300):
        try:
            from google import genai  # noqa: F401 — validate import at construction time
        except ImportError as exc:
            raise ImportError(
                "google-genai is not installed. Run: pip install google-genai"
            ) from exc

        resolved_key = api_key or os.getenv("GEMINI_API_KEY")
        if not resolved_key:
            raise ValueError(
                "GEMINI_API_KEY is not set. Add it to your .env file or export it as an "
                "environment variable. Get a free key at https://aistudio.google.com/apikey"
            )

        from google import genai as _genai
        self.client = _genai.Client(api_key=resolved_key)
        self.model = model or os.getenv("FORGETAUDIT_MODEL", "gemini-2.5-flash")
        self.max_tokens = max_tokens

    def generate(self, system: str, messages: list, meta: dict):
        """Send the conversation to Gemini and return (text, []).

        Combines the system prompt and the last user message into one prompt string.
        Returns an empty used-item list (no oracle available for real models).
        """
        last_user = next(
            (m["content"] for m in reversed(messages) if m.get("role") == "user"),
            meta.get("question", ""),
        )
        prompt = f"{system}\n\nUser: {last_user}" if system else last_user

        response = self.client.models.generate_content(
            model=self.model,
            contents=prompt,
        )
        return response.text or "", []


def make_llm(kind: str, seed: int = 0, guess_rate: float = 0.15) -> LLMClient:
    if kind == "mock":
        return MockLLM(guess_rate, seed)
    if kind == "anthropic":
        return AnthropicLLM()
    if kind == "gemini":
        return GeminiLLM()
    raise ValueError(f"unknown llm '{kind}'")
