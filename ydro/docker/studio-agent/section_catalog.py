"""Canonical semantic section catalog for generated commercial sites."""
import re

SECTION_ID = re.compile(r"[a-z][a-z0-9-]{0,47}")
SECTION_TYPES = (
    "home", "about", "history", "philosophy", "services", "catalog",
    "collection", "specifications", "benefits", "portfolio", "projects",
    "gallery", "technology", "materials", "production", "ingredients",
    "craftsmanship", "ritual", "process", "usage", "team", "reviews", "certificates", "achievements",
    "pricing", "plans", "comparison", "faq", "delivery", "booking",
    "consultation", "quote", "contacts", "cta",
)
DEFAULT_BY_TOPIC = {
    "perfume": ("home", "philosophy", "collection", "ingredients", "craftsmanship", "ritual", "gallery", "faq", "contacts"),
    "car": ("home", "about", "collection", "specifications", "benefits", "process", "booking", "contacts"),
    "hotel": ("home", "about", "catalog", "services", "gallery", "booking", "faq", "contacts"),
    "construction": ("home", "about", "services", "projects", "materials", "process", "quote", "contacts"),
    "coffee": ("home", "philosophy", "catalog", "production", "gallery", "faq", "contacts"),
    "watch": ("home", "philosophy", "collection", "specifications", "materials", "gallery", "consultation", "contacts"),
}
def valid_section_id(value):
    return isinstance(value, str) and bool(SECTION_ID.fullmatch(value))
def normalize_sections(raw, *, topic=""):
    if raw is None:
        lowered = str(topic).lower()
        key = next((k for k in DEFAULT_BY_TOPIC if k in lowered), None)
        raw = DEFAULT_BY_TOPIC.get(key, ("home", "about", "services", "benefits", "gallery", "faq", "contacts"))
    if not isinstance(raw, (list, tuple)) or not 5 <= len(raw) <= 16:
        raise ValueError("Semantic section plan must contain 5-16 sections.")
    result=[]
    for value in raw:
        if not valid_section_id(value) or value in {"header", "footer", "manual"}:
            raise ValueError("Semantic section IDs must be stable lowercase identifiers.")
        if value not in result: result.append(value)
    if len(result) < 5 or result[0] != "home" or result[-1] != "contacts":
        raise ValueError("Semantic section plan must start with home and end with contacts.")
    return result


# Version 1 commercial home contract. Header/footer are separate landmarks.
COMMERCIAL_SECTIONS = ("home", "about", "services", "benefits", "projects", "gallery", "reviews", "contacts")

def commercial_sections(raw=None):
    """Preserve topic-specific sections, while never dropping the core."""
    if raw is None:
        return list(COMMERCIAL_SECTIONS)
    planned=normalize_sections(raw)
    missing=[key for key in COMMERCIAL_SECTIONS if key not in planned]
    if missing:
        raise ValueError("Missing mandatory commercial sections: "+", ".join(missing))
    return planned

def locked_sections(previous, proposed):
    """Once accepted, the generation plan cannot lose or rename a section."""
    planned=commercial_sections(proposed)
    if previous is not None:
        remaining=[key for key in planned if key in previous]
        if remaining!=list(previous):
            raise ValueError("Preserve every previously planned semantic section in its original order.")
    return planned
