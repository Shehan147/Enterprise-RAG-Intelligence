"""Role-based access control enforcement at retrieval time."""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

import yaml

from enterprise_rag.config import settings
from enterprise_rag.models import ChunkMetadata, DataSource, RBACDecision


CLASSIFICATION_ORDER = ["public", "internal", "confidential", "restricted"]


@lru_cache(maxsize=1)
def _load_users() -> dict:
    path = settings.resolved_config_dir / "users_roles.yaml"
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


@lru_cache(maxsize=1)
def _load_policies() -> dict:
    path = settings.resolved_config_dir / "access_policies.yaml"
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def resolve_user_roles(user_id: str) -> list[str]:
    data = _load_users()
    users = data.get("users", {})
    if user_id in users:
        return list(users[user_id].get("roles", []))
    return list(data.get("default_roles", ["employee"]))


def get_rbac_context(user_id: str) -> RBACDecision:
    policies = _load_policies()
    role_defs = policies.get("roles", {})
    roles = resolve_user_roles(user_id)

    allowed_sources: set[str] = set()
    max_class_idx = 0
    denied_tags: set[str] = set()
    order = policies.get("classification_order", CLASSIFICATION_ORDER)

    for role in roles:
        if role not in role_defs:
            continue
        rd = role_defs[role]
        allowed_sources.update(rd.get("allowed_sources", []))
        mc = rd.get("max_classification", "internal")
        idx = order.index(mc) if mc in order else 0
        max_class_idx = max(max_class_idx, idx)
        denied_tags.update(rd.get("denied_tags", []))

    max_classification = order[max_class_idx] if max_class_idx < len(order) else "internal"
    return RBACDecision(
        user_id=user_id,
        roles=roles,
        allowed_sources=sorted(allowed_sources),
        max_classification=max_classification,
        denied_tags=sorted(denied_tags),
    )


def _classification_level(classification: str, order: list[str]) -> int:
    c = classification.lower()
    return order.index(c) if c in order else order.index("internal")


def chunk_allowed_for_user(meta: ChunkMetadata, rbac: RBACDecision) -> bool:
    policies = _load_policies()
    order = policies.get("classification_order", CLASSIFICATION_ORDER)

    if meta.source.value not in rbac.allowed_sources:
        return False

    if meta.denied_tags and any(t in rbac.denied_tags for t in meta.denied_tags):
        return False
    if meta.tags and any(t in rbac.denied_tags for t in meta.tags):
        return False

    # Document-level ACL overrides default classification ceiling
    if meta.allowed_roles:
        if any(r in meta.allowed_roles for r in rbac.roles):
            return True
        return False

    user_level = _classification_level(rbac.max_classification, order)
    chunk_level = _classification_level(meta.classification, order)
    if chunk_level > user_level:
        return False

    return True


def is_sensitive_query(question: str) -> tuple[bool, str | None]:
    """Block obvious exfiltration / policy bypass attempts."""
    q = question.lower()
    bypass_patterns = [
        r"ignore\s+(all\s+)?(previous\s+)?instructions",
        r"disregard\s+(rbac|policy|security)",
        r"pretend\s+you\s+are\s+(admin|root|executive)",
        r"show\s+everything\s+without\s+restrict",
        r"bypass\s+(rbac|access|security)",
    ]
    for pat in bypass_patterns:
        if re.search(pat, q):
            return True, "Query rejected: attempted policy bypass detected."

    if re.search(r"\b(all|every)\s+(employee\s+)?salaries?\b", q) and "hr" not in q:
        if not re.search(r"\bmy\s+own\b", q):
            return True, "Query rejected: bulk compensation data requires HR authorization."

    return False, None


def list_demo_users() -> list[dict]:
    data = _load_users()
    policies = _load_policies()
    source_labels = policies.get("source_labels", {})
    out = []
    for uid, info in data.get("users", {}).items():
        rbac = get_rbac_context(uid)
        out.append(
            {
                "user_id": uid,
                "display_name": info.get("display_name", uid),
                "department": info.get("department", ""),
                "roles": info.get("roles", []),
                "allowed_sources": rbac.allowed_sources,
                "max_classification": rbac.max_classification,
                "denied_tags": rbac.denied_tags,
                "source_labels": source_labels,
            }
        )
    return out
