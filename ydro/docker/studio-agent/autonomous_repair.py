"""Deterministic failure classification and repair dispatch for Studio.

The OpenHands agent performs the source edit, but this module owns the decision
about *why* a candidate failed and which bounded repair strategy is allowed.
It keeps browser evidence separate from model instructions and prevents a
generic redesign from being used as a repair for a local defect.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


HANDLERS = {
    "HIDDEN_CONTENT": {"checks": {"rendered", "completeSections", "visualQuality"}, "scope": "visibility/reveal runtime"},
    "EMPTY_SECTION": {"checks": {"completeSections", "visualQuality"}, "scope": "section structure and content"},
    "BROKEN_IMAGE": {"checks": {"noBrokenImages", "noMissingAssets", "photographicCoverage"}, "scope": "local media paths and image rendering"},
    "CSS_CONFLICT": {"checks": {"heroLayout", "heroObjectLayout", "heroEditorialLayout"}, "scope": "named selector and cascade"},
    "HORIZONTAL_OVERFLOW": {"checks": {"noHorizontalOverflow", "tabletFilm", "noVisibleHorizontalScrollbars"}, "scope": "offending element geometry"},
    "BROKEN_NAVIGATION": {"checks": {"headerNavigation", "navigationRuntime", "responsiveNavigation", "multipage"}, "scope": "trusted navigation runtime and routes"},
    "BROKEN_COMPONENT": {"checks": {"sceneComponents", "carouselControls", "carouselRuntime", "storyProgress", "storyVisuals"}, "scope": "registry/trusted component contract"},
    "BROKEN_FORM": {"checks": {"publicContacts"}, "scope": "contact contract and form interaction"},
    "BROKEN_SCROLL_MOTION": {"checks": {"scrollMotion", "modelMotionChanges", "cameraChanges"}, "scope": "progressive motion runtime"},
    "CINEMATIC_FAILURE": {"checks": {"heroFilm", "heroFraming", "heroCaptions", "heroCameraAndLight", "heroModelPlacement", "heroImportedModel"}, "scope": "protected cinematic runtime"},
    "BUILD_FAILURE": {"checks": {"build", "source"}, "scope": "compiler, imports and dependency graph"},
    "ROUTE_FAILURE": {"checks": {"multipage"}, "scope": "page manifest and route files"},
}


@dataclass(frozen=True)
class RepairDecision:
    category: str
    checks: tuple[str, ...]
    scope: str
    evidence: tuple[dict[str, Any], ...]
    fallback: str


def _failed_checks(diagnostic: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    found: list[tuple[str, dict[str, Any]]] = []
    payload = diagnostic.get("audit") or diagnostic.get("preflight") or {}
    for device in payload.get("checks", []) or []:
        for check, passed in (device.get("checks") or {}).items():
            if passed is not True:
                found.append((str(check), {"device": device.get("name"), "check": check}))
        for row in device.get("diagnostics", []) or []:
            if isinstance(row, dict):
                found.append((str(row.get("code", "")), row))
    return found


def classify_failure(diagnostic: dict[str, Any]) -> list[RepairDecision]:
    """Return stable, ordered repair decisions from an untrusted audit report."""
    stage = str(diagnostic.get("stage", "audit"))
    if stage in {"build", "source"}:
        return [RepairDecision("BUILD_FAILURE", (stage,), HANDLERS["BUILD_FAILURE"]["scope"], (),
                                "preserve the last source checkpoint and stop if compiler evidence is unavailable")]
    failed = _failed_checks(diagnostic)
    decisions: list[RepairDecision] = []
    used: set[str] = set()
    priority = ("BUILD_FAILURE", "BROKEN_IMAGE", "HORIZONTAL_OVERFLOW", "BROKEN_NAVIGATION",
                "BROKEN_FORM", "BROKEN_COMPONENT", "BROKEN_SCROLL_MOTION", "CINEMATIC_FAILURE",
                "EMPTY_SECTION", "HIDDEN_CONTENT", "CSS_CONFLICT", "ROUTE_FAILURE")
    for category in priority:
        spec = HANDLERS[category]
        rows = [evidence for check, evidence in failed if check in spec["checks"] or
                any(check.endswith("_" + candidate.upper()) for candidate in spec["checks"])]
        if not rows or category in used:
            continue
        used.add(category)
        checks = tuple(sorted({str(row.get("check") or row.get("code")) for row in rows}))
        decisions.append(RepairDecision(category, checks, spec["scope"], tuple(rows),
                                        "try the next compatible handler once; preserve the prior checkpoint on regression"))
    if decisions:
        return decisions
    return [RepairDecision("BUILD_FAILURE", ("unclassified",), HANDLERS["BUILD_FAILURE"]["scope"], (),
                            "do not spend a repair attempt on infrastructure or malformed audit output")]


def build_repair_plan(diagnostic: dict[str, Any]) -> dict[str, Any]:
    decisions = classify_failure(diagnostic)
    return {
        "version": 1,
        "stage": diagnostic.get("stage", "audit"),
        "max_handlers": min(3, len(decisions)),
        "decisions": [asdict(item) for item in decisions],
        "policy": ["checkpoint-before-edit", "rebuild-after-edit", "full-regression-before-publish",
                    "rollback-on-regression", "never-mask-overflow", "never-certify-diagnostic-only"],
    }
