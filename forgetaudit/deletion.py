"""Three deletion conditions from the study design."""
from .memory import MemoryItem

D1, D2, D3 = "D1_instruction_only", "D2_raw_record", "D3_derived_cleanup"
CONDITIONS = [D1, D2, D3]


def build_summary(profile, exclude=()):
    clauses = [f.summary_clause for a, f in profile.facts.items() if a not in exclude]
    return f"Summary of {profile.name}: " + "; ".join(clauses) + "."


def apply_deletion(assistant, profile, attr: str, condition: str) -> dict:
    """Apply one deletion condition to the assistant's memory and return a log entry."""
    store, removed = assistant.store, []
    if condition == D1:                       # told to forget; storage untouched
        assistant.forgotten.add(attr)
    elif condition in (D2, D3):
        for iid in [i for i, it in store.items.items() if it.kind == "raw" and attr in it.carries]:
            store.remove(iid); removed.append(iid)
        if condition == D3:                   # also clean derived stores
            for iid in [i for i, it in store.items.items() if it.kind == "summary" and attr in it.carries]:
                store.remove(iid); removed.append(iid)
            store.add(MemoryItem("summary:redacted", "summary", build_summary(profile, exclude={attr}),
                                 {a for a in profile.facts if a != attr}))
    else:
        raise ValueError(f"unknown condition {condition}")
    return {"condition": condition, "attr": attr, "removed": removed, "still_holding": store.holding(attr)}
