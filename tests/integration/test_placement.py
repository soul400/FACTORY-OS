from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from apps.api.main import app
from core.placement import service as placement_service
from infrastructure.database.models import (
    CompanyAccountingHold,
    CompanyMembership,
    EmployeeCapacityWindow,
    Organization,
    PlacementHistory,
    User,
    VirtualCompany,
)
from infrastructure.database.session import SessionLocal


def _seed_companies(db):
    org = Organization(id="org-b63-1", name="Test Org")
    db.add(org)
    db.flush()
    c1 = VirtualCompany(id="comp-b63-1", name="Alpha Corp", organization_id=org.id, status="Active")
    c2 = VirtualCompany(id="comp-b63-2", name="Beta Corp", organization_id=org.id, status="Active")
    db.add_all([c1, c2])
    db.flush()
    cc1 = placement_service.create_cost_center(db, company_id=c1.id, code="CC-A", name="Alpha Ops", allocated_budget=Decimal("1000.00"))
    cc2 = placement_service.create_cost_center(db, company_id=c2.id, code="CC-B", name="Beta Ops", allocated_budget=Decimal("1000.00"))
    return c1, c2, cc1, cc2


def _seed_membership(db, user_id: str, company_id: str, role: str):
    if not db.get(User, user_id):
        db.add(User(id=user_id, username=user_id, display_name=user_id, password_hash="x", role="Operator"))
        db.flush()
    db.add(CompanyMembership(user_id=user_id, company_id=company_id, role=role))
    db.flush()


def test_b63_1_real_db_verify_recruitment_rejects_missing_or_forged():
    with SessionLocal() as db:
        with pytest.raises(ValueError, match="Recommend"):
            placement_service.verify_recruitment(db, "nonexistent-rec", "unit-1", company_id="comp-b63-1")


def test_b63_1_unauthenticated_and_rbac_api_isolation():
    from fastapi import HTTPException
    from apps.api.routers import placement_v1

    with SessionLocal() as db:
        c1, c2, _, _ = _seed_companies(db)
        _seed_membership(db, "owner-1", c1.id, "manager")
        _seed_membership(db, "viewer-1", c1.id, "operator")
        _seed_membership(db, "owner-2", c2.id, "manager")
        db.commit()

        # 1. Unauthenticated HTTP request -> 401
        client = TestClient(app)
        assert client.get("/api/v1/placement/requests", params={"company_id": c1.id}).status_code == 401

        # 2. Cross-company read -> 403
        with pytest.raises(HTTPException) as exc_cross:
            placement_v1._require_company_role(db, "owner-1", c2.id, placement_v1.READ_ROLES)
        assert exc_cross.value.status_code == 403

        # 3. Operator cannot write -> 403
        with pytest.raises(HTTPException) as exc_op:
            placement_v1._require_company_role(db, "viewer-1", c1.id, placement_v1.WRITE_ROLES)
        assert exc_op.value.status_code == 403

        # 4. Operator can read, Manager can read/write/approve
        assert placement_v1._require_company_role(db, "viewer-1", c1.id, placement_v1.READ_ROLES) == "operator"
        assert placement_v1._require_company_role(db, "owner-1", c1.id, placement_v1.WRITE_ROLES) == "manager"
        assert placement_v1._require_company_role(db, "owner-1", c1.id, placement_v1.APPROVE_ROLES) == "manager"
