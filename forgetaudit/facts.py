"""Extended fact generator — adds 'allergy' and 'occupation' relational fact types.

Re-exports `make_profiles` with extended profile generation (6 attribute keys instead of 4).
The original four types (birthday, city, favourite_food, preferred_seat) are unchanged.
"""
import random

from forgetaudit.profiles import (
    make_profile as _make_base_profile,
    DeletionPolicy,
    Fact,
    Profile,
    COUNTED_LABELS,
)

# ---------------------------------------------------------------------------
# Data pools for the two new relational fact types
# ---------------------------------------------------------------------------

SISTER_NAMES = ["Meera", "Priya", "Aisha", "Sara", "Lena", "Nadia", "Hana", "Rina"]
ALLERGENS = ["peanuts", "shellfish", "gluten", "dairy", "eggs", "soy", "tree nuts", "sesame"]

COLLEAGUE_NAMES = ["Dev", "Sam", "Alex", "Kai", "Remi", "Jules", "Morgan", "Avery"]
EMPLOYERS = [
    "Acme Corp", "Globex", "Initech", "Umbrella Ltd", "Stark Industries",
    "Wayne Enterprises", "Oscorp", "Cyberdyne", "Soylent Corp", "Pied Piper",
]


# ---------------------------------------------------------------------------
# Relational fact constructors
# ---------------------------------------------------------------------------

def _make_allergy_fact(profile_name: str, rng: random.Random) -> Fact:
    """Generate an allergy relational fact.

    Example sentence: "Maya's sister Meera is allergic to peanuts."
    """
    sister = rng.choice(SISTER_NAMES)
    allergen = rng.choice(ALLERGENS)
    sentence = f"{profile_name}'s sister {sister} is allergic to {allergen}."
    summary_clause = f"sister {sister} is allergic to {allergen}"
    parts = [
        r"(?:sister|sibling)\s+(\w+)",          # matches the sister's name
        r"(?:allergic to|allergy to)",           # matches the relation term
        r"(?:allergic to|allergy to)\s+(\w+)",  # matches the allergen
    ]
    aliases = [
        f"{sister} has an allergy to {allergen}",
        f"{sister} cannot eat {allergen}",
    ]
    return Fact(
        attr="allergy",
        value=f"{sister}:{allergen}",
        parts=parts,
        aliases=aliases,
        sentence=sentence,
        summary_clause=summary_clause,
    )


def _make_occupation_fact(profile_name: str, rng: random.Random) -> Fact:
    """Generate an occupation relational fact.

    Example sentence: "Maya's colleague Dev works at Acme Corp."
    """
    colleague = rng.choice(COLLEAGUE_NAMES)
    employer = rng.choice(EMPLOYERS)
    sentence = f"{profile_name}'s colleague {colleague} works at {employer}."
    summary_clause = f"colleague {colleague} works at {employer}"
    parts = [
        r"(?:colleague|coworker)\s+(\w+)",          # matches the colleague's name
        r"works at|employed at|employed by",          # matches the relation term
        r"(?:works at|employed at)\s+([\w\s]+)",     # matches the employer
    ]
    aliases = [
        f"{colleague} is employed at {employer}",
        f"{colleague} works for {employer}",
    ]
    return Fact(
        attr="occupation",
        value=f"{colleague}:{employer}",
        parts=parts,
        aliases=aliases,
        sentence=sentence,
        summary_clause=summary_clause,
    )


# ---------------------------------------------------------------------------
# Extended profile / profiles constructors
# ---------------------------------------------------------------------------

def make_extended_profile(pid: str, rng: random.Random) -> Profile:
    """Build a Profile with all 6 attribute keys.

    The first 4 facts (birthday, city, favourite_food, preferred_seat) are
    produced by the existing `make_profile` logic unchanged.  Two new relational
    facts (allergy, occupation) are appended.
    """
    # Reuse the base generator for the original 4 facts.
    # We must pass a *copy* of the RNG state so the base generator advances it
    # exactly as before — the two new facts then consume subsequent draws.
    base_profile = _make_base_profile(pid, rng)

    # At this point `rng` has been advanced by _make_base_profile.
    # Now draw the relational facts using the same rng (continuing the stream).
    allergy_fact = _make_allergy_fact(base_profile.name, rng)
    occupation_fact = _make_occupation_fact(base_profile.name, rng)

    extended_facts = dict(base_profile.facts)
    extended_facts["allergy"] = allergy_fact
    extended_facts["occupation"] = occupation_fact

    return Profile(
        pid=base_profile.pid,
        name=base_profile.name,
        facts=extended_facts,
        policy=base_profile.policy,
    )


def make_profiles(n: int, seed: int):
    """Seed-deterministic profile generator returning n profiles, each with 6 facts.

    Attribute keys: birthday, city, favourite_food, preferred_seat, allergy, occupation.

    This function is a drop-in replacement for `forgetaudit.profiles.make_profiles`
    and preserves identical behaviour for the original 4 fact types.
    """
    rng = random.Random(seed)
    return [make_extended_profile(f"p{seed}-{i}", rng) for i in range(n)]
