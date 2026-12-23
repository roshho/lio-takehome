"""Apply an organization's fixed commodity bookings (from its settings) on top of the model's classification."""

import logging
import re
import uuid
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.data.acme_commodity_rules import EXTRA_COMMODITY_GROUPS
from app.models import CommodityGroup, OrderLine, Organization, OrganizationMember, ProcurementRequest
from app.schemas.extraction import ExtractedVendorData
from app.services.article_search import ensure_embeddings

logger = logging.getLogger(__name__)

_FLAGS = re.IGNORECASE | re.DOTALL

# shortcut: cosine cut-off calibrated with text-embedding-3-small on Acme's three bookings (matches 0.58+,
# unrelated lines under 0.47, near neighbours such as ink cartridges up to 0.67); recalibrate on a model change.
MIN_BOOKING_SIMILARITY = 0.55
SAVED_EXAMPLE_LIMIT = 500  # newest saved order lines of the organization used as extra examples


def user_organization(db: Session, user_id: uuid.UUID) -> Organization | None:
    return db.scalar(
        select(Organization)
        .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
        .where(OrganizationMember.user_id == user_id)
    )


def organization_settings(db: Session, user_id: uuid.UUID) -> dict:
    """The settings of the user's organization; empty when the user has none."""
    organization = user_organization(db, user_id)
    return (organization.settings if organization else None) or {}


def booked_group_name(rules: list[dict], data: ExtractedVendorData) -> str | None:
    """The group the rules require for the quote, or None when no rule or several rules disagree."""
    text = " ".join([data.title, *(line.position_description for line in data.order_lines)])
    total = data.total_cost or sum(line.total_price for line in data.order_lines)
    booked = {
        rule["group"]
        for rule in rules
        if re.search(rule["pattern"], text, _FLAGS)
        and (rule.get("max_total") is None or total < rule["max_total"])
    }
    return booked.pop() if len(booked) == 1 else None


def apply_commodity_rules(
    settings: dict | None, data: ExtractedVendorData, groups: Iterable[CommodityGroup]
) -> bool:
    """Book the group a rule requires; True when one was applied."""
    name = booked_group_name((settings or {}).get("commodity_rules", []), data)
    group = next((g for g in groups if g.name == name), None) if name else None
    if group:
        data.commodity_group_id, data.commodity_group_name = group.id, group.name
    return group is not None


def apply_booking_examples(
    db: Session,
    organization_id: uuid.UUID | None,
    settings: dict | None,
    data: ExtractedVendorData,
    groups: Iterable[CommodityGroup],
) -> None:
    """Book the group of the organization's closest known booking when a line is clearly the same kind of item.

    Only organizations that configure ``commodity_examples`` take part, so other tenants keep the model's
    classification. The configured examples are checked first. The organization's saved requests, except
    rejected ones, only extend them, so a wrong past booking cannot override a configured one. Lines that
    match different groups leave the model's choice alone, as do embedding failures.
    """
    examples = (settings or {}).get("commodity_examples", [])
    if not examples or not data.order_lines:
        return
    groups = list(groups)
    by_id = {g.id: g for g in groups}
    by_name = {g.name: g for g in groups}
    confirmed = [(e["text"], by_name[e["group"]].id, e.get("max_total")) for e in examples if e["group"] in by_name]
    saved = [
        (description, group_id, None)
        for description, group_id in db.execute(
            select(OrderLine.position_description, ProcurementRequest.commodity_group_id)
            .join(ProcurementRequest, OrderLine.request_id == ProcurementRequest.id)
            .where(
                ProcurementRequest.organization_id == organization_id,
                ProcurementRequest.approval_status != "rejected",
            )
            .order_by(ProcurementRequest.created_at.desc())
            .limit(SAVED_EXAMPLE_LIMIT)
        )
        if group_id in by_id
    ]
    lines = {line.position_description for line in data.order_lines}
    try:
        vectors = ensure_embeddings(db, lines | {text for text, _, _ in confirmed + saved})
    except Exception as exc:  # noqa: BLE001 — a failed embedding call must not fail the extraction
        logger.warning("Commodity example embeddings failed (%s). Keeping the model's group.", type(exc).__name__)
        return
    total = data.total_cost or sum(line.total_price for line in data.order_lines)

    def nearest(candidates, line):
        if line not in vectors:
            return None
        score, group_id = max(
            (
                (sum(x * y for x, y in zip(vectors[line], vectors[text])), group_id)
                for text, group_id, limit in candidates
                if text in vectors and (limit is None or total < limit)
            ),
            default=(0, None),
        )
        return group_id if score >= MIN_BOOKING_SIMILARITY else None

    booked = {nearest(confirmed, line) or nearest(saved, line) for line in lines} - {None}
    if len(booked) == 1:
        group = by_id[booked.pop()]
        data.commodity_group_id, data.commodity_group_name = group.id, group.name


def offered_groups(groups: Iterable[CommodityGroup], settings: dict | None) -> list[CommodityGroup]:
    """Groups the organization may use: the extra groups only when its own rules book into them."""
    extra = {name for _, _, name in EXTRA_COMMODITY_GROUPS}
    used = {item["group"] for key in ("commodity_rules", "commodity_examples") for item in (settings or {}).get(key, [])}
    return [g for g in groups if g.name not in extra or g.name in used]
