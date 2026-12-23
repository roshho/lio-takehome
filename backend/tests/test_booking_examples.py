"""Embedded booking examples: an organization's configured examples first, its saved requests as extras."""
import uuid

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.data.acme_commodity_rules import ACME_SETTINGS, EXTRA_COMMODITY_GROUPS
from app.db.base import Base
from app.models import CommodityGroup, OrderLine, Organization, ProcurementRequest, User
from app.schemas.extraction import ExtractedVendorData, OrderLineData
from app.services import article_search, commodity_rules
from app.services.commodity_rules import apply_booking_examples, apply_commodity_rules, offered_groups

KEYWORDS = ["tie", "toner", "subscription", "goggles"]
ORG, OTHER_ORG, USER = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
SETTINGS = {"commodity_examples": ACME_SETTINGS["commodity_examples"]}


def fake_embeddings(db, texts):
    """One axis per keyword, so a text is 'close' to an example only when they share the keyword."""
    return {t: [1.0 if k in t.lower() else 0.0 for k in KEYWORDS] + [0.5] for t in texts}


@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(commodity_rules, "ensure_embeddings", fake_embeddings)
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine, expire_on_commit=False)() as session:
        session.add_all([CommodityGroup(id=11, category="Facility Management", name="Electrical Engineering"),
                         CommodityGroup(id=31, category="Information Technology", name="Software"),
                         CommodityGroup(id=77, category="Safety", name="Protective Equipment"),
                         *(CommodityGroup(id=i, category=c, name=n) for i, c, n in EXTRA_COMMODITY_GROUPS)])
        session.add_all([Organization(id=ORG, name="Org", slug="org"), Organization(id=OTHER_ORG, name="Other", slug="other"),
                         User(id=USER, email="a@example.com", hashed_password="x")])
        session.commit()
        yield session


def quote(*descriptions: str, total: float = 100.0) -> ExtractedVendorData:
    lines = [OrderLineData(position_description=d, total_price=total / len(descriptions)) for d in descriptions]
    return ExtractedVendorData(order_lines=lines, total_cost=total, commodity_group_id=31, commodity_group_name="Software")


def save_request(db, description: str, group_id: int, approval_status="approved", organization=ORG) -> None:
    request = ProcurementRequest(user_id=USER, organization_id=organization, requestor_name="R", title="T", vendor_name="V",
                                 commodity_group_id=group_id, approval_status=approval_status, status="open")
    request.order_lines = [OrderLine(position_description=description, unit_price=1, amount=1, unit="pc", total_price=1, line_order=1)]
    db.add(request)
    db.commit()


def book(db, data, org_settings=SETTINGS, organization=ORG):
    apply_booking_examples(db, organization, org_settings, data, db.query(CommodityGroup).all())
    return data.commodity_group_name


@pytest.mark.parametrize(
    ("line", "total", "group"),
    [
        ("Zip tie assortment", 100, "Electrical Engineering"),  # a keyword rule would miss "zip tie"
        ("HP 26A toner", 100, "IT Hardware"),
        ("Cloud notes subscription, 4 seats", 30, "Office Supplies"),
        ("Cloud notes subscription, 400 seats", 45000, "Software"),  # not small: the model's choice stays
        ("Office chair", 100, "Software"),  # nothing close
    ],
)
def test_closest_configured_example_decides(db, line, total, group):
    assert book(db, quote(line, total=total)) == group


def test_only_organizations_with_examples_are_booked(db):
    assert book(db, quote("Zip tie assortment"), org_settings={}) == "Software"
    assert book(db, quote("Zip tie assortment"), org_settings=None) == "Software"
    save_request(db, "Safety goggles", 77, organization=OTHER_ORG)
    assert book(db, quote("Anti-fog goggles"), org_settings={}, organization=OTHER_ORG) == "Software"


def test_conflicting_lines_keep_the_models_choice(db):
    assert book(db, quote("Zip tie assortment", "HP 26A toner")) == "Software"


def test_saved_requests_extend_the_examples(db):
    assert book(db, quote("Anti-fog goggles")) == "Software"
    save_request(db, "Safety goggles", 77)
    assert book(db, quote("Anti-fog goggles")) == "Protective Equipment"


def test_saved_requests_of_other_organizations_are_not_learned(db):
    save_request(db, "Safety goggles", 77, organization=OTHER_ORG)
    assert book(db, quote("Anti-fog goggles")) == "Software"


def test_rejected_requests_are_not_learned(db):
    save_request(db, "Safety goggles", 77, approval_status="rejected")
    assert book(db, quote("Anti-fog goggles")) == "Software"


def test_saved_requests_never_override_configured_examples(db):
    save_request(db, "Printer toner cartridge", 31)  # a wrong past booking
    assert book(db, quote("HP 26A toner")) == "IT Hardware"


def test_embedding_failure_keeps_the_models_choice(db, monkeypatch):
    def fail(*_):
        raise RuntimeError("embeddings unavailable")

    monkeypatch.setattr(commodity_rules, "ensure_embeddings", fail)
    assert book(db, quote("Zip tie assortment")) == "Software"


def test_booking_releases_connection_before_embeddings(db, monkeypatch):
    monkeypatch.undo()  # use the real ensure_embeddings
    monkeypatch.setattr(settings, "openai_api_key", "test-key")
    monkeypatch.setattr(article_search, "_vectors", {})

    def embed(texts):
        assert not db.in_transaction()
        return list(fake_embeddings(db, texts).values())

    monkeypatch.setattr(article_search, "_embed", embed)
    assert book(db, quote("Zip tie assortment")) == "Electrical Engineering"


def test_rules_report_whether_they_booked(db):
    groups = db.query(CommodityGroup).all()
    rules = {"commodity_rules": [{"pattern": r"\btoner\b", "group": "IT Hardware"}]}
    assert apply_commodity_rules(rules, quote("toner cartridge"), groups) is True
    assert apply_commodity_rules(rules, quote("Zip tie assortment"), groups) is False
    assert apply_commodity_rules(None, quote("toner cartridge"), groups) is False


def test_groups_used_only_by_examples_are_offered(db):
    groups = db.query(CommodityGroup).all()
    names = lambda s: {g.name for g in offered_groups(groups, s)}  # noqa: E731
    assert "IT Hardware" in names(SETTINGS) and "IT Hardware" not in names({})


@pytest.mark.skipif(not settings.openai_api_key, reason="OPENAI_API_KEY is required for real embeddings")
@pytest.mark.parametrize(
    ("line", "total", "group"),
    [
        ("Zip ties 12 inch black, 500 pcs", 40, "Electrical Engineering"),
        ("Tie wraps 200mm nylon", 40, "Electrical Engineering"),
        ("Brother TN-760 toner", 90, "IT Hardware"),
        ("Monthly SaaS subscription, 3 seats", 30, "Office Supplies"),
        ("Enterprise software licence, 500 seats", 45000, "Software"),
        ("Office chair, ergonomic", 200, "Software"),
        ("USB-C cable 2m", 12, "Software"),
        ("Grinding machine HW-GS 450", 15000, "Software"),
    ],
)
def test_real_embeddings_match_the_calibrated_threshold(db, monkeypatch, line, total, group):
    monkeypatch.undo()  # use the real ensure_embeddings
    assert book(db, quote(line, total=total)) == group
