"""Query-aware routing to relevant enterprise data silos."""

from __future__ import annotations

import re

from enterprise_rag.models import DataSource, RoutingDecision

INTENT_RULES: list[tuple[str, list[str], list[DataSource]]] = [
    (
        "hr_policy",
        [r"\b(remote|hr|policy|contractor|vacation|leave|mfa)\b", r"\bhr\b"],
        [DataSource.DOCUMENTS, DataSource.OPERATIONAL],
    ),
    (
        "incident_engineering",
        [r"\b(incident|sev-|outage|on-?call|postmortem|payments-api|runbook)\b"],
        [DataSource.DOCUMENTS, DataSource.SQL, DataSource.JSON_LOGS, DataSource.REPORTS, DataSource.OPERATIONAL],
    ),
    (
        "security_audit",
        [r"\b(audit|auth_failure|lockout|vpn|security|sox|compliance)\b"],
        [DataSource.JSON_LOGS, DataSource.COMPLIANCE, DataSource.DOCUMENTS],
    ),
    (
        "finance_sales",
        [r"\b(revenue|sales|quarter|forecast|financial|compensation|salary)\b"],
        [DataSource.SQL, DataSource.DOCUMENTS, DataSource.REPORTS],
    ),
    (
        "workforce_data",
        [r"\b(employee|headcount|department|manager)\b"],
        [DataSource.SQL, DataSource.DOCUMENTS],
    ),
]

DEFAULT_SOURCES = [
    DataSource.DOCUMENTS,
    DataSource.REPORTS,
    DataSource.OPERATIONAL,
]


def route_query(question: str, rbac_allowed_sources: list[str]) -> RoutingDecision:
    q = question.lower()
    matched_intent = "general"
    selected: set[DataSource] = set()
    keywords: list[str] = []

    for intent, patterns, sources in INTENT_RULES:
        for pat in patterns:
            if re.search(pat, q, re.I):
                matched_intent = intent
                selected.update(sources)
                keywords.extend(re.findall(r"\w+", pat))
                break

    if not selected:
        selected = set(DEFAULT_SOURCES)
        matched_intent = "general"

    # Intersect with RBAC-allowed silos
    allowed_set = set(rbac_allowed_sources)
    filtered = [s for s in selected if s.value in allowed_set]
    if not filtered:
        filtered = [DataSource(s) for s in allowed_set] if allowed_set else []

    reasoning = (
        f"Classified intent as '{matched_intent}'. "
        f"Selected silos: {[s.value for s in filtered]}. "
        f"Restricted to RBAC-allowed sources: {rbac_allowed_sources}."
    )

    return RoutingDecision(
        intent=matched_intent,
        selected_sources=filtered,
        reasoning=reasoning,
        keywords=list(dict.fromkeys(keywords))[:10],
    )
