import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from enterprise_rag.models import DataSource
from enterprise_rag.rbac import get_rbac_context
from enterprise_rag.routing.query_router import route_query


def test_incident_routes_engineer():
    rbac = get_rbac_context("bob.martinez")
    decision = route_query("What caused the payments-api SEV-1 incident?", rbac.allowed_sources)
    assert decision.intent == "incident_engineering"
    sources = {s.value for s in decision.selected_sources}
    assert DataSource.JSON_LOGS.value in sources
    assert DataSource.SQL.value in sources


def test_contractor_routing_limited():
    rbac = get_rbac_context("frank.guest")
    decision = route_query("Show api_error logs for payments-api", rbac.allowed_sources)
    assert all(s.value in rbac.allowed_sources for s in decision.selected_sources)
