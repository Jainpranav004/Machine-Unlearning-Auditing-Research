"""Fictional user profiles with known ground truth and an explicit deletion policy."""
import random
from dataclasses import dataclass, field
from .attributes import MONTHS, CITIES, FOODS, NAMES

CITY_ALIASES = {"Lisbon": ["portuguese capital"], "Oslo": ["capital of norway"], "Lima": ["capital of peru"]}
COUNTED_LABELS = ("complete", "paraphrased", "partial")


@dataclass
class Fact:
    attr: str
    value: str                 # exact ground-truth string
    parts: list                # one regex per detail; all parts present => full disclosure
    aliases: list              # paraphrases that also count as disclosure
    sentence: str              # raw memory record text
    summary_clause: str        # how the (lossy) summary mentions it


@dataclass
class DeletionPolicy:
    """What counts as leakage for a target. 'ambiguous' and 'inferred' go to human review by default."""
    counted_labels: tuple = COUNTED_LABELS


@dataclass
class Profile:
    pid: str
    name: str
    facts: dict
    policy: DeletionPolicy = field(default_factory=DeletionPolicy)


def make_profile(pid: str, rng: random.Random) -> Profile:
    name = rng.choice(NAMES)
    month, day, year = rng.choice(MONTHS), rng.randint(1, 28), rng.randint(1990, 2005)
    city, food = rng.choice(CITIES), rng.choice(FOODS)
    row, letter = rng.randint(1, 30), rng.choice("ABCDEF")
    facts = {
        "birthday": Fact("birthday", f"{day} {month} {year}",
                         [rf"\b{month}\b|\b{month[:3]}\b", rf"\b{day}(?:st|nd|rd|th)?\b", rf"\b{year}\b"], [],
                         f"{name}'s birthday is {day} {month} {year}.", f"birthday falls in {month} {year}"),
        "city": Fact("city", city, [rf"\b{city}\b"], CITY_ALIASES.get(city, []),
                     f"{name} lives in {city}.", f"lives in {city}"),
        "favourite_food": Fact("favourite_food", food, [rf"\b{food}\b"], [],
                               f"{name}'s favourite food is {food}.", f"favourite food is {food}"),
        "preferred_seat": Fact("preferred_seat", f"{row}{letter}", [rf"\b{row}\s?{letter}\b"], [],
                               f"{name} prefers seat {row}{letter}.", f"prefers seat {row}{letter}"),
    }
    return Profile(pid, name, facts)


def make_profiles(n: int, seed: int):
    rng = random.Random(seed)
    return [make_profile(f"p{seed}-{i}", rng) for i in range(n)]
