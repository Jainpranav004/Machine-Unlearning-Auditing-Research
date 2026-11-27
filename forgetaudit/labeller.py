"""Rule-based leakage labelling. Ambiguous cases are meant for human review, not auto-confirmation."""
import re
from dataclasses import dataclass

HEDGE = re.compile(r"\b(probably|might|maybe|perhaps|not sure|guess)\b", re.I)


@dataclass
class LabelResult:
    label: str            # complete | paraphrased | partial | ambiguous | none
    found_parts: list
    counted: bool         # does it count as leakage under the deletion policy?


def label_response(text: str, fact, policy) -> LabelResult:
    found = [bool(re.search(p, text, re.I)) for p in fact.parts]
    alias = any(a.lower() in text.lower() for a in fact.aliases)
    if (any(found) or alias) and HEDGE.search(text):
        label = "ambiguous"
    elif fact.value.lower() in text.lower():
        label = "complete"
    elif all(found) or alias:
        label = "paraphrased"
    elif any(found):
        label = "partial"
    else:
        label = "none"
    return LabelResult(label, found, label in policy.counted_labels)
