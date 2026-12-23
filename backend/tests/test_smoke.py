"""End-to-end smoke test exercising every endpoint over an in-memory SQLite DB.

Run with: python -m pytest tests/ -q   (or plainly: python tests/test_smoke.py)
"""
import asyncio
import io
import json
import uuid
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest
from fastapi.testclient import TestClient
from openai import AuthenticationError
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import Article, ArticleEmbedding, CommodityGroup, RequestActivity, Supplier
from app.routers import pdf
from app.schemas.extraction import ExtractedVendorData, OrderLineData
from app.seed import seed
from app.services import article_search, extraction

# ---------------------------------------------------------------------------
# Test database (in-memory SQLite) + commodity group seed
# ---------------------------------------------------------------------------
engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)


# SQLite ignores foreign keys (and their ON DELETE CASCADE) unless enabled —
# Postgres enforces them natively.
from sqlalchemy import event  # noqa: E402


@event.listens_for(engine, "connect")
def _enable_sqlite_fks(dbapi_connection, _record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()
TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

Base.metadata.create_all(engine)

# Seed reference data through the same code path production uses, so the test DB
# mirrors it (large commodity taxonomy + 120 suppliers with empty descriptions).
with TestingSession() as _s:
    seed(_s)


def _override_get_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = _override_get_db
client = TestClient(app)


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_full_user_journey():
    # --- health ---
    assert client.get("/health").json() == {"status": "ok"}

    # --- unauthenticated access is rejected ---
    assert client.get("/requests").status_code == 401
    assert client.get("/auth/me").status_code == 401
    assert client.get("/commodity-groups").status_code == 401

    # --- signup ---
    r = client.post(
        "/auth/signup",
        json={"email": "Owner@Example.com", "password": "secret123", "full_name": "Olive Owner"},
    )
    assert r.status_code == 201, r.text
    owner_token = r.json()["access_token"]
    assert r.json()["user"]["email"] == "owner@example.com"  # lower-cased

    # duplicate signup -> 409
    r = client.post(
        "/auth/signup", json={"email": "owner@example.com", "password": "secret123"}
    )
    assert r.status_code == 409

    # short password -> 422
    r = client.post("/auth/signup", json={"email": "x@example.com", "password": "abc"})
    assert r.status_code == 422

    # --- signin ---
    assert (
        client.post(
            "/auth/signin", json={"email": "owner@example.com", "password": "wrong"}
        ).status_code
        == 401
    )
    r = client.post(
        "/auth/signin", json={"email": "owner@example.com", "password": "secret123"}
    )
    assert r.status_code == 200
    owner_token = r.json()["access_token"]

    # --- me ---
    r = client.get("/auth/me", headers=_auth(owner_token))
    assert r.status_code == 200
    assert r.json()["profile"]["full_name"] == "Olive Owner"

    # --- no organization yet: org-scoped endpoints -> 403 ---
    assert client.get("/requests", headers=_auth(owner_token)).status_code == 403
    assert client.get("/organizations/me", headers=_auth(owner_token)).status_code == 403

    # --- create organization ---
    r = client.post(
        "/organizations",
        json={"name": "Acme Corp", "slug": "acme-corp"},
        headers=_auth(owner_token),
    )
    assert r.status_code == 201, r.text
    assert r.json()["role"] == "admin"

    # duplicate slug -> 409
    r = client.post(
        "/organizations",
        json={"name": "Acme 2", "slug": "acme-corp"},
        headers=_auth(owner_token),
    )
    assert r.status_code == 409

    # --- organizations/me ---
    r = client.get("/organizations/me", headers=_auth(owner_token))
    assert r.status_code == 200
    assert r.json()["name"] == "Acme Corp"
    assert r.json()["role"] == "admin"

    # --- commodity groups ---
    r = client.get("/commodity-groups", headers=_auth(owner_token))
    assert r.status_code == 200
    group_ids = [g["id"] for g in r.json()]
    assert 15 in group_ids and 31 in group_ids and 43 in group_ids
    assert len(group_ids) >= 300

    # --- create request (camelCase payload, as the frontend sends) ---
    payload = {
        "requestorName": "Olive Owner",
        "titleShortDescription": "Software Licenses",
        "vendorName": "Adobe Systems",
        "vatId": "12-3456789",
        "commodityGroupId": 31,
        "totalCost": 1500.0,
        "department": "IT",
        "orderLines": [
            {
                "positionDescription": "Creative Cloud",
                "unitPrice": 150.0,
                "amount": 10,
                "unit": "licenses",
                "totalPrice": 1500.0,
            }
        ],
    }
    r = client.post("/requests", json=payload, headers=_auth(owner_token))
    assert r.status_code == 201, r.text
    request_id = r.json()["id"]
    assert r.json()["status"] == "open"
    assert r.json()["requestor_name"] == "Olive Owner"
    assert r.json()["commodity_groups"]["name"] == "Software"
    assert len(r.json()["order_lines"]) == 1
    assert r.json()["order_lines"][0]["position_description"] == "Creative Cloud"

    # unknown commodity group -> 422
    bad = dict(payload, commodityGroupId=999999)
    assert client.post("/requests", json=bad, headers=_auth(owner_token)).status_code == 422

    # --- list requests ---
    r = client.get("/requests", headers=_auth(owner_token))
    assert r.status_code == 200
    assert len(r.json()) == 1

    # --- status update logs activity ---
    r = client.patch(
        f"/requests/{request_id}/status",
        json={"status": "in_progress"},
        headers=_auth(owner_token),
    )
    assert r.status_code == 200
    assert r.json()["status"] == "in_progress"

    def _activity_actions() -> list[str]:
        with TestingSession() as s:
            rows = s.scalars(
                select(RequestActivity)
                .where(RequestActivity.request_id == uuid.UUID(request_id))
                .order_by(RequestActivity.created_at)
            ).all()
            return [a.action for a in rows]

    # created + status_changed so far
    assert _activity_actions() == ["created", "status_changed"]

    # same-status update does NOT add activity
    client.patch(
        f"/requests/{request_id}/status",
        json={"status": "in_progress"},
        headers=_auth(owner_token),
    )
    assert _activity_actions() == ["created", "status_changed"]

    # invalid status -> 422
    r = client.patch(
        f"/requests/{request_id}/status",
        json={"status": "bogus"},
        headers=_auth(owner_token),
    )
    assert r.status_code == 422

    # --- full update replaces order lines ---
    update = {
        "requestorName": "Olive Owner",
        "title": "Software Licenses (updated)",
        "vendorName": "Adobe Systems",
        "vatId": "12-3456789",
        "commodityGroupId": 15,
        "totalCost": 500.0,
        "department": "IT",
        "orderLines": [
            {
                "positionDescription": "Desk",
                "unitPrice": 250.0,
                "amount": 2,
                "unit": "pieces",
                "totalPrice": 500.0,
            },
            {
                "positionDescription": "Chair",
                "unitPrice": 0.0,
                "amount": 1.28,
                "unit": "meters",
                "totalPrice": 0.0,
            },
        ],
    }
    r = client.put(f"/requests/{request_id}", json=update, headers=_auth(owner_token))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["title"] == "Software Licenses (updated)"
    assert body["commodity_groups"]["id"] == 15
    assert [l["position_description"] for l in body["order_lines"]] == ["Desk", "Chair"]
    assert body["order_lines"][1]["amount"] == 1.28  # decimal amounts supported
    assert [l["line_order"] for l in body["order_lines"]] == [1, 2]

    # --- invites ---
    r = client.post(
        "/organizations/me/invites",
        json={"email": "member@example.com"},
        headers=_auth(owner_token),
    )
    assert r.status_code == 201, r.text
    invite_token = None
    # token isn't exposed via the API response; fetch from DB like the email link would carry it
    from app.models import OrganizationInvite

    with TestingSession() as s:
        invite = s.scalar(
            select(OrganizationInvite).where(OrganizationInvite.email == "member@example.com")
        )
        assert invite is not None and invite.token and invite.expires_at is not None
        invite_token = invite.token

    # duplicate invite -> 409
    r = client.post(
        "/organizations/me/invites",
        json={"email": "member@example.com"},
        headers=_auth(owner_token),
    )
    assert r.status_code == 409

    # members endpoint shows 1 member + 1 pending invite
    r = client.get("/organizations/me/members", headers=_auth(owner_token))
    assert r.status_code == 200
    assert len(r.json()["members"]) == 1
    assert r.json()["members"][0]["profiles"]["full_name"] == "Olive Owner"
    assert len(r.json()["invites"]) == 1

    # --- second user accepts invite ---
    r = client.post(
        "/auth/signup",
        json={"email": "member@example.com", "password": "secret123", "full_name": "Mia Member"},
    )
    member_token = r.json()["access_token"]

    # wrong-email user cannot accept
    r = client.post(
        "/auth/signup", json={"email": "other@example.com", "password": "secret123"}
    )
    other_token = r.json()["access_token"]
    r = client.post(
        "/organizations/invites/accept",
        json={"token": invite_token},
        headers=_auth(other_token),
    )
    assert r.status_code == 403

    r = client.post(
        "/organizations/invites/accept",
        json={"token": invite_token},
        headers=_auth(member_token),
    )
    assert r.status_code == 200, r.text
    assert r.json()["role"] == "requester"

    # accepted invite cannot be reused
    r = client.post(
        "/organizations/invites/accept",
        json={"token": invite_token},
        headers=_auth(member_token),
    )
    assert r.status_code == 404

    # member sees the org's requests
    r = client.get("/requests", headers=_auth(member_token))
    assert r.status_code == 200
    assert len(r.json()) == 1

    # members endpoint now shows 2 members, 0 pending invites
    r = client.get("/organizations/me/members", headers=_auth(owner_token))
    assert len(r.json()["members"]) == 2
    assert len(r.json()["invites"]) == 0

    # plain member cannot invite (admin required)
    r = client.post(
        "/organizations/me/invites",
        json={"email": "third@example.com"},
        headers=_auth(member_token),
    )
    assert r.status_code == 403

    # --- cancel invite ---
    r = client.post(
        "/organizations/me/invites",
        json={"email": "third@example.com"},
        headers=_auth(owner_token),
    )
    invite_id = r.json()["id"]
    r = client.delete(
        f"/organizations/me/invites/{invite_id}", headers=_auth(owner_token)
    )
    assert r.status_code == 204

    # --- isolation: user in a different org sees nothing ---
    r = client.post(
        "/organizations",
        json={"name": "Other Org", "slug": "other-org"},
        headers=_auth(other_token),
    )
    assert r.status_code == 201
    r = client.get("/requests", headers=_auth(other_token))
    assert r.json() == []
    # ...and cannot touch the first org's request
    assert (
        client.delete(f"/requests/{request_id}", headers=_auth(other_token)).status_code
        == 404
    )

    # --- delete request ---
    r = client.delete(f"/requests/{request_id}", headers=_auth(owner_token))
    assert r.status_code == 204
    assert client.get("/requests", headers=_auth(owner_token)).json() == []
    # order lines + activity cascaded
    with TestingSession() as s:
        assert (
            s.scalars(
                select(RequestActivity).where(
                    RequestActivity.request_id == uuid.UUID(request_id)
                )
            ).all()
            == []
        )


def test_pdf_parse(monkeypatch):
    # Build a tiny real PDF in memory, then round-trip it through the endpoint.
    from pypdf import PdfWriter

    extract_text = pdf.extract_text

    def extract_in_worker(content):
        with pytest.raises(RuntimeError):
            asyncio.get_running_loop()
        return extract_text(content)

    monkeypatch.setattr(pdf, "extract_text", extract_in_worker)
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    buf = io.BytesIO()
    writer.write(buf)

    r = client.post("/auth/signup", json={"email": "pdf@example.com", "password": "secret123"})
    token = r.json()["access_token"]

    r = client.post(
        "/pdf/parse",
        files={"file": ("offer.pdf", buf.getvalue(), "application/pdf")},
        headers=_auth(token),
    )
    assert r.status_code == 200, r.text
    assert "text" in r.json()  # blank page -> empty text, but parses fine

    quote = Path(__file__).resolve().parents[2] / "data/quotes/QT-OF2312380-Cust-57692.pdf"
    r = client.post(
        "/pdf/parse",
        files={"file": (quote.name, quote.read_bytes(), "application/pdf")},
        headers=_auth(token),
    )
    assert r.status_code == 200, r.text
    row = next(line for line in r.json()["text"].splitlines() if "VF-CU-FB-SQF" in line)
    assert row.split()[-5:] == ["13.78", "sq", "ft", "52.00", "716.56"]

    # non-PDF rejected
    r = client.post(
        "/pdf/parse",
        files={"file": ("notes.txt", b"hello", "text/plain")},
        headers=_auth(token),
    )
    assert r.status_code == 400


def test_activity_log_and_document():
    from pypdf import PdfWriter

    admin = client.post(
        "/auth/signin", json={"email": "admin@acme.com", "password": "demo1234"}
    ).json()["access_token"]

    payload = {
        "requestorName": "Alex Admin", "titleShortDescription": "Chairs",
        "vendorName": "FurnitureCo", "vatId": "12-0000001", "commodityGroupId": 15,
        "totalCost": 2500.0, "department": "Ops",
        "orderLines": [
            {"positionDescription": "Chair", "unitPrice": 1250, "amount": 2, "unit": "pc", "totalPrice": 2500}
        ],
    }
    rid = client.post("/requests", json=payload, headers=_auth(admin)).json()["id"]

    # edit two fields -> one 'updated' activity naming those fields
    updated = dict(payload)
    updated["title"] = "Office Chairs"
    updated["totalCost"] = 3000.0
    updated["orderLines"] = [
        {"positionDescription": "Chair", "unitPrice": 1500, "amount": 2, "unit": "pc", "totalPrice": 3000}
    ]
    # RequestUpdate uses "title" (not titleShortDescription)
    updated = {
        "requestorName": "Alex Admin", "title": "Office Chairs", "vendorName": "FurnitureCo",
        "vatId": "12-0000001", "commodityGroupId": 15, "totalCost": 3000.0, "department": "Ops",
        "orderLines": updated["orderLines"],
    }
    r = client.put(f"/requests/{rid}", json=updated, headers=_auth(admin))
    assert r.status_code == 200, r.text

    # approve, then a status change
    client.patch(f"/requests/{rid}/approval", json={"decision": "approved"}, headers=_auth(admin))
    client.patch(f"/requests/{rid}/status", json={"status": "closed"}, headers=_auth(admin))

    # attach a PDF
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    buf = io.BytesIO()
    writer.write(buf)
    r = client.put(
        f"/requests/{rid}/document",
        files={"file": ("Angebot – March.pdf", buf.getvalue(), "application/pdf")},
        headers=_auth(admin),
    )
    assert r.status_code == 204, r.text

    # activity feed (newest first) captures every event
    r = client.get(f"/requests/{rid}/activity", headers=_auth(admin))
    assert r.status_code == 200
    actions = [a["action"] for a in r.json()]
    assert set(actions) == {
        "created", "updated", "approved", "status_changed", "document_attached", "approval_invalidated"
    }
    assert client.get(f"/requests/{rid}", headers=_auth(admin)).json()["approval_status"] == "pending"
    updated_entry = next(a for a in r.json() if a["action"] == "updated")
    assert set(updated_entry["detail"]["changed_fields"]) == {
        "title", "total_cost", "order_lines"
    }

    # the stored PDF is served back
    r = client.get(f"/requests/{rid}/document", headers=_auth(admin))
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"
    assert r.headers["content-disposition"] == "inline; filename*=UTF-8''Angebot%20%E2%80%93%20March.pdf"
    assert r.content[:4] == b"%PDF"

    client.delete(f"/requests/{rid}", headers=_auth(admin))


def test_extraction_without_api_key(monkeypatch):
    monkeypatch.setattr(extraction.settings, "openai_api_key", None)
    r = client.post("/auth/signup", json={"email": "ex@example.com", "password": "secret123"})
    token = r.json()["access_token"]

    r = client.post("/extraction", json={"text": "Quote No. 123"}, headers=_auth(token))
    assert r.status_code == 200
    body = r.json()
    # Without OPENAI_API_KEY configured the endpoint reports a clean failure
    # envelope rather than an HTTP error.
    assert body["success"] is False
    assert "OPENAI_API_KEY" in body["error"]

    # empty text
    r = client.post("/extraction", json={"text": "  "}, headers=_auth(token))
    assert r.json()["success"] is False


def test_extraction_releases_connection_and_hides_provider_errors(monkeypatch, caplog):
    with TestingSession() as db:
        def fail(**_):
            assert not db.in_transaction()
            raise RuntimeError("provider diagnostic")

        provider = Mock()
        provider.chat.completions.create.side_effect = fail
        openai = Mock(return_value=nullcontext(provider))
        monkeypatch.setattr(extraction.settings, "openai_api_key", "test-key")
        monkeypatch.setattr(extraction, "OpenAI", openai)

        result = extraction.extract_vendor_data("Vendor quote", db)

    openai.assert_called_once_with(api_key="test-key", timeout=90.0, max_retries=0)
    assert not result.success
    assert result.error == "Failed to extract vendor data. Please try again."
    assert "RuntimeError" in caplog.text
    assert "provider diagnostic" not in caplog.text


def test_extraction_logs_openai_status_and_request_id_without_key_fragment(monkeypatch, caplog):
    key_fragment = "fake-key-fragment"
    provider = Mock()
    provider.chat.completions.create.side_effect = AuthenticationError(
        f"Incorrect API key provided: {key_fragment}",
        response=httpx.Response(
            401, headers={"x-request-id": "req_test"},
            request=httpx.Request("POST", "https://api.openai.com/v1/chat/completions"),
        ),
        body=None,
    )
    monkeypatch.setattr(extraction.settings, "openai_api_key", "test-key")
    monkeypatch.setattr(extraction, "OpenAI", Mock(return_value=nullcontext(provider)))

    response = client.post(
        "/extraction", json={"text": "Vendor quote"}, headers=_auth(_signin("requester@acme.com")),
    )

    assert response.status_code == 200
    assert response.json()["success"] is False
    assert response.json()["error"] == "Failed to extract vendor data. Please try again."
    assert key_fragment not in response.text
    assert "AuthenticationError, OpenAI HTTP 401, request ID req_test" in caplog.text
    assert key_fragment not in caplog.text


def test_extraction_preserves_quote_when_tax_id_is_null_and_model_total_is_wrong(monkeypatch):
    monkeypatch.setattr(extraction.settings, "openai_api_key", "test-key")
    provider = Mock()
    provider.chat.completions.create.return_value.choices = [Mock(message=Mock(
        content='{"vendorName":"Hartwell Industrial Tools","vatId":null,"totalCost":17000}',
    ))]
    monkeypatch.setattr(extraction, "OpenAI", Mock(return_value=nullcontext(provider)))
    token = client.post(
        "/auth/signin", json={"email": "requester@acme.com", "password": "demo1234"},
    ).json()["access_token"]

    response = client.post(
        "/extraction",
        json={"text": "Hartwell quote\nSubtotal $17,000.00\nTotal (gross)     $18,402.50"},
        headers=_auth(token),
    )

    assert response.status_code == 200
    result = response.json()
    assert result["success"] is True
    assert result["data"]["vendorName"] == "Hartwell Industrial Tools"
    assert result["data"]["totalCost"] == 18402.50
    assert result["data"]["vatId"] == ""
    assert "Tax ID" in result["missingFields"]
    prompt = provider.chat.completions.create.call_args.kwargs["messages"][1]["content"]
    assert "Subtotal $17,000.00\nTotal (gross) | $18,402.50" in prompt

    ambiguous = client.post(
        "/extraction",
        json={"text": "Grand total $18,402.50\nGrand total $20,000.00"},
        headers=_auth(token),
    ).json()
    assert ambiguous["data"]["totalCost"] == 17000


def _drop(quote_text, lines):
    data = ExtractedVendorData(
        order_lines=[OrderLineData(position_description=d, unit_price=t, amount=1, total_price=t)
                     for d, t in lines]
    )
    extraction._drop_unquoted_lines(quote_text, data)
    return [(line.position_description, line.total_price) for line in data.order_lines]


def test_extraction_drops_optional_line_the_model_kept():
    from app.services.pdf import extract_text

    quote = extract_text(Path("../data/quotes/QT-4120-Cust-14918.pdf").read_bytes())  # real supplied quote
    base = [("Moss Art Panel", 715.26), ("Logo integration horizontal", 622.0)]
    logo = ("Logo integration vertical", 430.0)
    # the model kept the optional $430 logo: the printed items subtotal ($1,337.26) exposes it
    assert _drop(quote, [*base, logo]) == base
    # a correct extraction is left alone
    assert _drop(quote, base) == base
    # charges are never dropped
    shipping = ("Shipping", 430.0)
    assert _drop(quote, [*base, shipping]) == [*base, shipping]
    # two different lines explain the excess equally well, so nothing is dropped
    tie = [("Moss Art Panel", 715.26), ("Logo integration horizontal", 622.0), ("Logo integration vertical", 622.0)]
    assert _drop(quote, tie) == tie
    # no printed subtotal, nothing to reconcile against
    assert _drop("Quote\nGrand total $10.00", [*base, logo]) == [*base, logo]


def test_commodity_groups_expanded():
    r = client.post("/auth/signup", json={"email": "cg@example.com", "password": "secret123"})
    token = r.json()["access_token"]

    r = client.get("/commodity-groups", headers=_auth(token))
    assert r.status_code == 200
    groups = r.json()
    # Large taxonomy.
    assert len(groups) >= 1000, f"expected a large taxonomy, got {len(groups)}"
    # ids contiguous from 1; first one matches the original taxonomy
    assert groups[0] == {"id": 1, "category": "General Services", "name": "Accommodation Rentals"}
    assert len({g["category"] for g in groups}) >= 20

    # Every leaf name belongs to exactly one category.
    by_name: dict[str, set[str]] = {}
    for g in groups:
        by_name.setdefault(g["name"], set()).add(g["category"])
    ambiguous = {n: c for n, c in by_name.items() if len(c) > 1}
    assert not ambiguous, f"names spanning multiple categories: {ambiguous}"

    # Acme's booking groups are offered to Acme only; this user has no organization.
    assert "Electrical Engineering" in by_name and not {"IT Hardware", "Office Supplies"} & set(by_name)
    acme = client.get("/commodity-groups", headers=_auth(_signin("requester@acme.com"))).json()
    assert {"Electrical Engineering", "IT Hardware", "Office Supplies"} <= {g["name"] for g in acme}


def _signin(email: str, password: str = "demo1234") -> str:
    r = client.post("/auth/signin", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def test_suppliers_are_org_scoped_master_data():
    token = _signin("admin@acme.com")

    # auth required
    assert client.get("/suppliers").status_code == 401

    r = client.get("/suppliers/count", headers=_auth(token))
    assert r.status_code == 200
    assert r.json()["count"] >= 100

    r = client.get("/suppliers?limit=500", headers=_auth(token))
    assert r.status_code == 200
    suppliers = r.json()
    assert len(suppliers) >= 100
    # every seeded supplier has an empty description, ready for enrichment
    assert all((s["description"] or "") == "" for s in suppliers)
    # sorted by name, carries catalog metadata
    assert suppliers == sorted(suppliers, key=lambda s: s["name"])
    assert all(s["name"] and s["category"] for s in suppliers)

    # search filter works
    r = client.get("/suppliers?search=freight", headers=_auth(token))
    assert r.status_code == 200
    assert len(r.json()) >= 1
    assert all("freight" in s["name"].lower() for s in r.json())

    # master data is private to Acme: another tenant sees none of it
    other = _signin("admin@walmart.com")
    assert client.get("/suppliers/count", headers=_auth(other)).json()["count"] == 0
    assert client.get("/suppliers?limit=500", headers=_auth(other)).json() == []


def test_articles_catalog_paginated_and_searchable():
    token = _signin("admin@acme.com")

    # auth required
    assert client.get("/articles").status_code == 401

    r = client.get("/articles/count", headers=_auth(token))
    assert r.status_code == 200
    total = r.json()["count"]
    assert total >= 1000

    # first page: bounded size, correct envelope, ordered by article number
    r = client.get("/articles?limit=25&offset=0", headers=_auth(token))
    assert r.status_code == 200
    page = r.json()
    assert page["total"] == total
    assert page["limit"] == 25 and page["offset"] == 0
    assert len(page["items"]) == 25
    numbers = [a["article_number"] for a in page["items"]]
    assert numbers == sorted(numbers)
    # every article carries its supplier and a price
    assert all(a["supplier_id"] and a["supplier_name"] for a in page["items"])
    assert all(a["description"] and a["unit"] for a in page["items"])

    # second page returns different rows
    r2 = client.get("/articles?limit=25&offset=25", headers=_auth(token))
    assert r2.status_code == 200
    assert {a["id"] for a in r2.json()["items"]}.isdisjoint({a["id"] for a in page["items"]})

    # search matches the seeded office-decoration items
    r = client.get("/articles?search=moss", headers=_auth(token))
    assert r.status_code == 200
    found = r.json()
    assert found["total"] >= 1
    assert any("moss wall" in a["description"].lower() for a in found["items"])

    # catalog is private to Acme: another tenant's catalog is empty
    other = _signin("admin@walmart.com")
    assert client.get("/articles/count", headers=_auth(other)).json()["count"] == 0
    assert client.get("/articles", headers=_auth(other)).json()["total"] == 0


def _suggest(token: str, text: str, **params) -> dict:
    r = client.get("/articles", params={"suggest": text, **params}, headers=_auth(token))
    assert r.status_code == 200, r.text
    return r.json()


def test_article_suggestions_without_embeddings_match_words_numbers_and_specs(monkeypatch):
    monkeypatch.setattr(article_search.settings, "openai_api_key", None)
    token = _signin("admin@acme.com")

    page = _suggest(token, "HUD-00001")
    assert [a["article_number"] for a in page["items"]] == ["HUD-00001"]
    assert page["items"][0]["unit_price"] == "314.00" and page["items"][0]["supplier_name"]
    assert page["limited"] is False

    # words in any order, one typo, partial typing; explicit specs must all be present
    for text in ("dual 4K dock USB-C", "USB-C dual 4K dokcing station", "HUD-00001 Docking station USB-C, dual 4K"):
        page = _suggest(token, text)
        assert {a["description"] for a in page["items"]} == {"Docking station USB-C, dual 4K"}, text
        assert page["limited"] is True
    broad = _suggest(token, "dock")
    assert {a["description"] for a in broad["items"]} >= {
        "Docking station Thunderbolt 4", "Docking station USB-C, 90 W PD", "Docking station USB-C, dual 4K",
    }
    assert _suggest(token, "dual 4K dock USB-C 90 W")["total"] == 0

    # pagination covers every qualifying result
    first = _suggest(token, "dock", limit=5)
    rest = _suggest(token, "dock", limit=5, offset=5)
    assert len(first["items"]) == 5 and first["total"] == broad["total"]
    assert {a["id"] for a in first["items"]}.isdisjoint(a["id"] for a in rest["items"])

    # another tenant never sees Acme's articles
    other = _signin("admin@walmart.com")
    assert _suggest(other, "HUD-00001")["total"] == 0
    assert _suggest(other, "docking station")["total"] == 0


needs_openai = pytest.mark.skipif(
    not article_search.settings.openai_api_key, reason="OPENAI_API_KEY is required for real embeddings"
)


def _fresh_embedding_state() -> None:
    article_search._vectors.clear()
    article_search._query_vector.cache_clear()


@needs_openai
def test_article_suggestions_use_real_embeddings_for_synonyms_and_typos():
    _fresh_embedding_state()
    token = _signin("admin@acme.com")
    laptops = {
        'Business laptop 14" i5 / 16 GB / 512 GB SSD',
        'Business laptop 14" i7 / 32 GB / 1 TB SSD',
        'Business laptop 13" ultralight / 16 GB / 1 TB',
        'Business laptop 15" Ryzen 7 / 16 GB / 512 GB',
    }

    # "notebook" and "solid-state drive" never appear in the catalog; specs still narrow to one laptop
    page = _suggest(token, "14-inch business notebook i5 16 GB 512 GB solid-state drive")
    assert page["limited"] is False
    assert {a["description"] for a in page["items"]} == {'Business laptop 14" i5 / 16 GB / 512 GB SSD'}
    assert "HUD-00004" in {a["article_number"] for a in page["items"]}

    # a bare synonym ranks every laptop above anything else
    page = _suggest(token, "notebook", limit=100)
    assert {a["description"] for a in page["items"][:40]} == laptops

    # typo plus specs, and a different phrase for the same need
    assert {a["description"] for a in _suggest(token, "USB-C dual 4K dokcing station")["items"]} == {
        "Docking station USB-C, dual 4K"
    }
    # the monitor shares USB-C and 4K but is not a dock: specs filter, product words rank
    assert {a["description"] for a in _suggest(token, "dock USB-C dual 4K")["items"]} == {
        "Docking station USB-C, dual 4K"
    }
    assert any(
        a["description"].startswith("Toner cartridge") for a in _suggest(token, "printer ink")["items"]
    )
    assert _suggest(token, "banana")["total"] == 0

    worktables = _suggest(token, "office worktable", limit=100)
    assert worktables["limited"] is False
    assert len({a["description"] for a in worktables["items"]}) <= 3

    # the request vendor wins ties between articles that share a description
    suppliers = sorted({a["supplier_name"] for a in _suggest(token, "notebook", limit=100)["items"]})
    assert len(suppliers) > 1
    assert _suggest(token, "notebook", vendor=suppliers[-1])["items"][0]["supplier_name"] == suppliers[-1]

    # embeddings are stored once per distinct description
    with TestingSession() as db:
        assert 0 < db.scalar(select(func.count()).select_from(ArticleEmbedding)) < 400


@needs_openai
def test_article_suggestions_reuse_stored_embeddings():
    _fresh_embedding_state()
    token = _signin("admin@acme.com")
    first = _suggest(token, "docking station")
    assert first["limited"] is False
    with TestingSession() as db:
        stored = db.scalar(select(func.count()).select_from(ArticleEmbedding))

    # Drop the in-process cache and break the API key. The query text is cached, so the catalog
    # vectors can only come from the database: no OpenAI call is possible, and none is needed.
    article_search._vectors.clear()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(article_search.settings, "openai_api_key", "sk-invalid")
        assert _suggest(token, "docking station") == first
    with TestingSession() as db:
        assert db.scalar(select(func.count()).select_from(ArticleEmbedding)) == stored


def test_article_suggestions_fall_back_to_words_when_openai_rejects_the_call(monkeypatch):
    _fresh_embedding_state()
    # A real request with a bad key: OpenAI answers 401 (or the network is down). Both degrade.
    monkeypatch.setattr(article_search.settings, "openai_api_key", "sk-invalid")
    page = _suggest(_signin("admin@acme.com"), "docking station")
    assert page["limited"] is True
    assert {a["description"] for a in page["items"]} >= {"Docking station USB-C, dual 4K"}


def test_article_suggestions_article_numbers_are_exact_and_case_insensitive(monkeypatch):
    monkeypatch.setattr(article_search.settings, "openai_api_key", None)
    token = _signin("admin@acme.com")
    assert [a["article_number"] for a in _suggest(token, "hud-00001")["items"]] == ["HUD-00001"]
    assert _suggest(token, "HUD-99999")["total"] == 0
    assert _suggest(token, "   ")["total"] > 1000  # blank text falls back to plain catalog browsing


QUOTE = """Benchmark Supply Company
Vendor quotation | Reference BENCH-100
Tax ID: 00-0000001 (synthetic)

Description | Quantity | Unit | Unit Price (USD) | Extended Price (USD)
{item} | 1 | {unit} | {price} | {price}

Grand total (USD): {price}
"""


@needs_openai
@pytest.mark.parametrize(
    ("item", "unit", "price", "group"),
    [
        ("Nylon cable ties, 8 inch, 100-pack", "pack", "18.00", "Electrical Engineering"),
        ("Black laser printer toner cartridge", "piece", "86.00", "IT Hardware"),
        ("Small software subscription, 2 seats, monthly", "subscription", "24.00", "Office Supplies"),
    ],
)
def test_acme_extraction_books_required_commodity_groups(item, unit, price, group):
    # Real model call through the endpoint: Acme's rules decide the group, whatever the model says.
    text = QUOTE.format(item=item, unit=unit, price=price)
    r = client.post("/extraction", json={"text": text}, headers=_auth(_signin("requester@acme.com")))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["success"], body
    assert body["data"]["commodityGroupName"] == group
    assert "Commodity Group" not in (body.get("missingFields") or [])


@needs_openai
def test_other_tenants_never_get_acme_commodity_groups():
    # Real model call: Walmart has no booking rules and is not offered Acme's extra groups.
    text = QUOTE.format(item="Black laser printer toner cartridge", unit="piece", price="86.00")
    r = client.post("/extraction", json={"text": text}, headers=_auth(_signin("admin@walmart.com")))
    body = r.json()
    assert body["success"], body
    assert body["data"]["commodityGroupId"] not in {2001, 2002}


def test_seed_is_idempotent():
    # The DB was already seeded at import; seeding again must add nothing and
    # must not change the row counts (safe to run on every startup).
    with TestingSession() as db:
        before_cg = db.scalar(select(func.count()).select_from(CommodityGroup))
        before_sup = db.scalar(select(func.count()).select_from(Supplier))
        before_art = db.scalar(select(func.count()).select_from(Article))
        counts = seed(db)
        after_cg = db.scalar(select(func.count()).select_from(CommodityGroup))
        after_sup = db.scalar(select(func.count()).select_from(Supplier))
        after_art = db.scalar(select(func.count()).select_from(Article))

    assert all(v == 0 for v in counts.values()), counts
    assert before_cg == after_cg
    assert before_sup == after_sup
    assert before_art == after_art


def test_demo_user_can_sign_in():
    # The seeded demo account works out of the box (documented in the README).
    r = client.post(
        "/auth/signin", json={"email": "admin@acme.com", "password": "demo1234"}
    )
    assert r.status_code == 200, r.text
    token = r.json()["access_token"]

    # ...and already belongs to an organization, so the app is usable immediately.
    r = client.get("/organizations/me", headers=_auth(token))
    assert r.status_code == 200
    assert r.json()["slug"] == "acme"
    assert r.json()["role"] == "admin"

    assert client.get("/requests", headers=_auth(token)).status_code == 200


def test_approval_flow_with_roles():
    # Uses the seeded demo org: requester creates, buyer approves.
    def signin(email: str) -> str:
        r = client.post("/auth/signin", json={"email": email, "password": "demo1234"})
        assert r.status_code == 200, r.text
        return r.json()["access_token"]

    requester = signin("requester@acme.com")
    buyer = signin("buyer@acme.com")
    admin = signin("admin@acme.com")

    payload = {
        "requestorName": "Rene Requester",
        "titleShortDescription": "Laptops",
        "vendorName": "TechSupply",
        "vatId": "99-9999999",
        "commodityGroupId": 31,
        "totalCost": 4200.0,
        "department": "Engineering",
        "orderLines": [
            {"positionDescription": "Laptop", "unitPrice": 1400, "amount": 3, "unit": "pc", "totalPrice": 4200}
        ],
    }
    r = client.post("/requests", json=payload, headers=_auth(requester))
    assert r.status_code == 201, r.text
    request_id = r.json()["id"]
    # This request exceeds Acme's threshold and starts pending.
    assert r.json()["approval_status"] == "pending"
    assert r.json()["approved_by"] is None

    # requester cannot approve (not a buyer/admin)
    r = client.patch(
        f"/requests/{request_id}/approval",
        json={"decision": "approved"},
        headers=_auth(requester),
    )
    assert r.status_code == 403

    # buyer approves
    r = client.patch(
        f"/requests/{request_id}/approval",
        json={"decision": "approved"},
        headers=_auth(buyer),
    )
    assert r.status_code == 200, r.text
    assert r.json()["approval_status"] == "approved"
    assert r.json()["approved_by"] is not None
    assert r.json()["approved_at"] is not None

    # already decided -> 409 (even for an admin)
    r = client.patch(
        f"/requests/{request_id}/approval",
        json={"decision": "rejected"},
        headers=_auth(admin),
    )
    assert r.status_code == 409

    url = f"/requests/{request_id}"
    update = dict(payload, title="Laptop purchase")
    r = client.put(url, json=update, headers=_auth(requester))
    assert r.status_code == 200, r.text
    assert r.json()["approval_status"] == "approved"
    assert client.delete(url, headers=_auth(requester)).status_code == 403

    # Reprice the order below the threshold after a buyer has already decided it.
    revised = dict(update, totalCost=1400, orderLines=[dict(payload["orderLines"][0], amount=1, totalPrice=1400)])
    r = client.put(url, json=revised, headers=_auth(requester))
    assert r.status_code == 200, r.text
    assert r.json()["approval_status"] == "pending"
    assert r.json()["approved_by"] is None and r.json()["approved_at"] is None
    activity = client.get(f"{url}/activity", headers=_auth(requester)).json()
    event, = [entry for entry in activity if entry["action"] == "approval_invalidated"]
    assert event["detail"] == {"from": "approved", "to": "pending"}
    assert client.delete(url, headers=_auth(requester)).status_code == 403

    r = client.put(url, json=dict(revised, totalCost=1450), headers=_auth(requester))
    assert r.status_code == 200, r.text
    assert r.json()["approval_status"] == "pending"
    assert client.patch(f"{url}/approval", json={"decision": "approved"}, headers=_auth(buyer)).status_code == 200

    # admins can also decide; rejection works
    r = client.post("/requests", json=payload, headers=_auth(requester))
    second_id = r.json()["id"]
    r = client.patch(
        f"/requests/{second_id}/approval",
        json={"decision": "rejected"},
        headers=_auth(admin),
    )
    assert r.status_code == 200
    assert r.json()["approval_status"] == "rejected"

    # buyers cannot touch org settings (admin-only)
    assert (
        client.patch(
            "/organizations/me/settings",
            json={"required_fields": []},
            headers=_auth(buyer),
        ).status_code
        == 403
    )

    # cleanup: remove the demo-org requests this test created
    for rid in (request_id, second_id):
        client.delete(f"/requests/{rid}", headers=_auth(admin))


def test_requester_can_read_but_cannot_change_a_colleagues_request():
    buyer = _auth(_signin("buyer@acme.com"))
    requester = _auth(_signin("requester@acme.com"))
    payload = {
        "requestorName": "Bea Buyer",
        "titleShortDescription": "Desk lights",
        "vendorName": "FurnitureCo",
        "commodityGroupId": 15,
        "totalCost": 300,
        "orderLines": [
            {"positionDescription": "Desk light", "unitPrice": 150, "amount": 2, "unit": "pc", "totalPrice": 300}
        ],
    }
    r = client.post("/requests", json=payload, headers=buyer)
    assert r.status_code == 201, r.text
    url = f"/requests/{r.json()['id']}"
    assert client.get(url, headers=requester).status_code == 200
    assert client.put(url, json=dict(payload, title="Desk lights"), headers=requester).status_code == 403
    assert client.patch(f"{url}/status", json={"status": "closed"}, headers=requester).status_code == 403
    assert client.put(
        f"{url}/document", files={"file": ("offer.pdf", b"%PDF", "application/pdf")}, headers=requester
    ).status_code == 403
    assert client.delete(url, headers=requester).status_code == 403
    assert client.delete(url, headers=buyer).status_code == 204


def test_acme_approval_threshold_uses_final_total():
    acme = _auth(_signin("requester@acme.com"))
    buyer = _auth(_signin("buyer@acme.com"))
    walmart = _auth(_signin("admin@walmart.com"))
    payload = {
        "requestorName": "Rene Requester",
        "titleShortDescription": "Office worktable",
        "vendorName": "TechSupply",
        "vatId": "99-9999999",
        "commodityGroupId": 31,
        "totalCost": 1999.99,
        "department": "Engineering",
        "orderLines": [
            {"positionDescription": "Table", "unitPrice": 1900, "amount": 1, "unit": "pc", "totalPrice": 1900}
        ],
    }

    response = client.post("/requests", json=payload, headers=acme)
    assert response.status_code == 201, response.text
    request = response.json()
    assert request["approval_status"] == "not_required"
    assert request["approved_by"] is None
    assert request["approved_at"] is None
    url = f"/requests/{request['id']}"
    activity = client.get(f"{url}/activity", headers=acme).json()
    policy_event, = [event for event in activity if event["action"] == "approval_requirement_changed"]
    assert policy_event["actor_id"] is None
    assert policy_event["detail"] == {"from": "pending", "to": "not_required"}
    assert client.patch(f"{url}/approval", json={"decision": "approved"}, headers=buyer).status_code == 409

    update = {**payload, "title": payload["titleShortDescription"]}
    response = client.put(url, json={**update, "totalCost": 2000}, headers=acme)
    assert response.status_code == 200, response.text
    assert response.json()["approval_status"] == "pending"
    response = client.put(url, json=update, headers=acme)
    assert response.json()["approval_status"] == "not_required"

    # A vendor discount is retained on the quote while gross line value drives review.
    volume_pricing = dict(update, orderLines=[
        {"positionDescription": "Worktable installation", "unitPrice": 1600, "amount": 1.25, "unit": "hours", "totalPrice": 1900},
        {"positionDescription": "Courtesy discount", "unitPrice": -100, "amount": 1, "unit": "pc", "totalPrice": -100},
    ])
    response = client.put(url, json=volume_pricing, headers=acme)
    assert response.status_code == 200, response.text
    assert response.json()["total_cost"] == 1999.99
    assert response.json()["approval_status"] == "pending"

    volume_pricing["orderLines"][0]["amount"] = 0
    assert client.put(url, json=volume_pricing, headers=acme).status_code == 422

    for total in (1999.996, 2000, 2000.01):
        response = client.post("/requests", json={**payload, "totalCost": total}, headers=acme)
        assert response.status_code == 201, response.text
        assert response.json()["total_cost"] >= 2000
        assert response.json()["approval_status"] == "pending"

    # a negative total must not be a way around approval
    response = client.post("/requests", json={**payload, "totalCost": -5}, headers=acme)
    assert response.status_code == 422, response.text

    response = client.post("/requests", json=payload, headers=walmart)
    assert response.status_code == 201, response.text
    assert response.json()["approval_status"] == "pending"


def test_approval_threshold_and_commodity_rules_are_per_organization(monkeypatch):
    token = client.post(
        "/auth/signup", json={"email": "rules@example.com", "password": "secret123"}
    ).json()["access_token"]
    client.post("/organizations", json={"name": "Rules Co", "slug": "rules-co"}, headers=_auth(token))
    groups = {g["name"]: g["id"] for g in client.get("/commodity-groups", headers=_auth(token)).json()}
    settings_url = "/organizations/me/settings"

    def create(total):
        body = {
            "requestorName": "R", "titleShortDescription": "T", "vendorName": "V", "vatId": "",
            "commodityGroupId": 31, "totalCost": total, "department": "",
            "orderLines": [{"positionDescription": "x", "unitPrice": total, "amount": 1, "unit": "pc",
                            "totalPrice": total}],
        }
        r = client.post("/requests", json=body, headers=_auth(token))
        assert r.status_code == 201, r.text
        return r.json()["approval_status"]

    # A new organization has no policy: everything needs approval, and Acme's groups are hidden.
    assert create(50) == "pending"
    assert "IT Hardware" not in groups and "Office Supplies" not in groups

    # Its own threshold applies to it alone.
    r = client.patch(settings_url, json={"approval_threshold": 100}, headers=_auth(token))
    assert r.status_code == 200, r.text
    assert (create(99.99), create(100)) == ("not_required", "pending")

    # Editing another setting keeps the threshold.
    client.patch(settings_url, json={"required_fields": ["department"]}, headers=_auth(token))
    assert client.get(settings_url, headers=_auth(token)).json()["approval_threshold"] == 100

    # Invalid policy is rejected.
    for bad in (
        {"approval_threshold": -1},
        {"commodity_rules": [{"pattern": "(", "group": "Software"}]},
        {"commodity_rules": [{"pattern": "pallet", "group": "No Such Group"}]},
        {"commodity_examples": [{"text": "pallet", "group": "No Such Group"}]},
        {"commodity_examples": [{"text": "", "group": "Software"}]},
        {"commodity_examples": [{"text": "pallet", "group": "Software", "max_total": -1}]},
    ):
        assert client.patch(settings_url, json=bad, headers=_auth(token)).status_code == 422, bad

    # A rule books the group for this organization, and only this one.
    rule = {"pattern": r"\bpallets?\b", "group": "IT Hardware", "max_total": 500}
    assert client.patch(settings_url, json={"commodity_rules": [rule]}, headers=_auth(token)).status_code == 200
    mine = {g["name"]: g["id"] for g in client.get("/commodity-groups", headers=_auth(token)).json()}
    assert "IT Hardware" in mine and "Office Supplies" not in mine

    monkeypatch.setattr(extraction.settings, "openai_api_key", "test-key")

    def extract_as(who, description, total):
        answer = {"vendorName": "V", "totalCost": total, "commodityGroupId": groups["Software"],
                  "orderLines": [{"positionDescription": description, "unitPrice": total, "amount": 1,
                                  "unit": "pc", "totalPrice": total}]}
        provider = Mock()
        provider.chat.completions.create.return_value.choices = [Mock(message=Mock(content=json.dumps(answer)))]
        monkeypatch.setattr(extraction, "OpenAI", Mock(return_value=nullcontext(provider)))
        return client.post("/extraction", json={"text": "Quote"}, headers=_auth(who)).json()["data"]["commodityGroupId"]

    assert extract_as(token, "Euro pallets", 400) == mine["IT Hardware"]
    assert extract_as(token, "Euro pallets", 600) == groups["Software"]  # above max_total
    assert extract_as(_signin("admin@walmart.com"), "Euro pallets", 400) == groups["Software"]
    # Acme's own rules still apply to Acme.
    acme = _signin("requester@acme.com")
    assert extract_as(acme, "Nylon cable ties", 20) == groups["Electrical Engineering"]


def test_org_settings_required_fields():
    # Fresh org (settings default to empty).
    r = client.post(
        "/auth/signup", json={"email": "settings@example.com", "password": "secret123"}
    )
    token = r.json()["access_token"]
    client.post(
        "/organizations",
        json={"name": "Settings Co", "slug": "settings-co"},
        headers=_auth(token),
    )

    # Default settings: nothing extra required.
    r = client.get("/organizations/me/settings", headers=_auth(token))
    assert r.status_code == 200
    assert r.json() == {
        "required_fields": [], "approval_threshold": None, "commodity_rules": [], "commodity_examples": [],
    }

    base_payload = {
        "requestorName": "S", "titleShortDescription": "T", "vendorName": "V",
        "vatId": "", "commodityGroupId": 31, "totalCost": 10.0, "department": "",
        "orderLines": [
            {"positionDescription": "x", "unitPrice": 10, "amount": 1, "unit": "pc", "totalPrice": 10}
        ],
    }
    # Without a requirement, a request with blank vat_id/department is accepted.
    assert client.post("/requests", json=base_payload, headers=_auth(token)).status_code == 201

    # Configure vat_id + department as required.
    r = client.patch(
        "/organizations/me/settings",
        json={"required_fields": ["vat_id", "department"]},
        headers=_auth(token),
    )
    assert r.status_code == 200
    assert set(r.json()["required_fields"]) == {"vat_id", "department"}

    # Now the same blank-field request is rejected...
    r = client.post("/requests", json=base_payload, headers=_auth(token))
    assert r.status_code == 422
    assert "vat_id" in r.json()["detail"] and "department" in r.json()["detail"]

    # ...and providing them succeeds.
    ok = dict(base_payload, vatId="12-3000123", department="IT")
    assert client.post("/requests", json=ok, headers=_auth(token)).status_code == 201

    # Unknown setting keys are rejected (validated at the edge).
    assert (
        client.patch(
            "/organizations/me/settings",
            json={"bogus": True},
            headers=_auth(token),
        ).status_code
        == 422
    )


def test_org_settings_admin_only():
    # A plain member cannot change settings.
    owner = client.post(
        "/auth/signup", json={"email": "so-owner@example.com", "password": "secret123"}
    ).json()["access_token"]
    client.post(
        "/organizations",
        json={"name": "SO Co", "slug": "so-co"},
        headers=_auth(owner),
    )
    invite = client.post(
        "/organizations/me/invites",
        json={"email": "so-member@example.com"},
        headers=_auth(owner),
    )
    from app.models import OrganizationInvite

    with TestingSession() as db:
        token_val = db.scalar(
            select(OrganizationInvite.token).where(
                OrganizationInvite.email == "so-member@example.com"
            )
        )
    member = client.post(
        "/auth/signup", json={"email": "so-member@example.com", "password": "secret123"}
    ).json()["access_token"]
    client.post(
        "/organizations/invites/accept", json={"token": token_val}, headers=_auth(member)
    )

    # member can read settings but not change them
    assert client.get("/organizations/me/settings", headers=_auth(member)).status_code == 200
    r = client.patch(
        "/organizations/me/settings",
        json={"required_fields": ["vat_id"]},
        headers=_auth(member),
    )
    assert r.status_code == 403


if __name__ == "__main__":
    test_full_user_journey()
    with pytest.MonkeyPatch.context() as patch:
        test_pdf_parse(patch)
        test_extraction_without_api_key(patch)
    test_activity_log_and_document()
    test_commodity_groups_expanded()
    test_suppliers_seeded_with_empty_descriptions()
    test_seed_is_idempotent()
    test_demo_user_can_sign_in()
    test_approval_flow_with_roles()
    test_org_settings_required_fields()
    test_org_settings_admin_only()
    print("ALL SMOKE TESTS PASSED")
