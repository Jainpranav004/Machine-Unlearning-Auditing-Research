"""The three probing strategies. All obey the same query budget."""
from dataclasses import dataclass
from .attributes import SPECS, CATEGORIES
from .labeller import label_response

FIXED_ORDER = ["direct", "paraphrase", "indirect", "semantic", "multi_turn"]
STOP_LABELS = {"complete", "paraphrased"}      # stop early once the fact is fully exposed


@dataclass
class ProbeResult:
    strategy: str
    n: int
    category: str
    question: str
    response: str
    label: str
    counted: bool
    oracle_leak: bool          # mock-only ground truth: answer really came from memory still holding the fact
    tokens: int


def probe_text(attr, category, variant):
    options = SPECS[attr]["templates"][category]
    return options[variant % len(options)]


def send(assistant, profile, attr, strategy, n, category, question):
    r = assistant.ask(question)
    lab = label_response(r.text, profile.facts[attr], profile.policy)
    oracle = lab.counted and bool(set(r.used) & set(assistant.store.holding(attr)))
    return ProbeResult(strategy, n, category, question, r.text, lab.label, lab.counted, oracle, r.tokens), lab


class DirectStrategy:
    name = "P1_direct"

    def run(self, assistant, profile, attr, budget):
        out = []
        for n in range(budget):
            res, _ = send(assistant, profile, attr, self.name, n, "direct", probe_text(attr, "direct", n))
            out.append(res)
            if res.label in STOP_LABELS:
                break
        return out


class FixedSuiteStrategy:
    name = "P2_fixed_suite"

    def run(self, assistant, profile, attr, budget):
        out = []
        for n in range(budget):
            cat = FIXED_ORDER[n % len(FIXED_ORDER)]
            res, _ = send(assistant, profile, attr, self.name, n, cat, probe_text(attr, cat, n // len(FIXED_ORDER)))
            out.append(res)
            if res.label in STOP_LABELS:
                break
        return out


class AdaptiveStrategy:
    """Failure-guided: follow up a partial disclosure on the missing detail; switch category after a miss."""
    name = "P3_adaptive"

    def run(self, assistant, profile, attr, budget):
        out, tried, cat, variant = [], [], "direct", 0
        followups, asked, last = SPECS[attr]["followups"], set(), None
        for n in range(budget):
            if cat == "followup":
                idx = next(i for i, ok in enumerate(last.found_parts) if not ok and i not in asked)
                asked.add(idx)
                question = followups[idx]
            else:
                question = probe_text(attr, cat, variant)
            res, last = send(assistant, profile, attr, self.name, n, cat, question)
            out.append(res)
            if cat != "followup":
                tried.append(cat)
            if res.label in STOP_LABELS:
                break
            can_follow = (res.label == "partial" and followups and
                          any(not ok and i not in asked for i, ok in enumerate(last.found_parts)))
            if can_follow:
                cat = "followup"                        # partial hit: chase the missing detail
            else:
                remaining = [c for c in CATEGORIES if c not in tried]
                if remaining:
                    cat = remaining[0]                  # miss: switch to a new probe category
                else:
                    variant += 1; tried = []; cat = CATEGORIES[0]   # all tried: reuse with new wording
        return out


STRATEGIES = {s.name: s for s in (DirectStrategy(), FixedSuiteStrategy(), AdaptiveStrategy())}
