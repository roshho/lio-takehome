"""Apply an organization's fixed commodity bookings on top of the model's classification."""

import logging
import re
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.data.acme_commodity_rules import (
    BOOKING_EXAMPLES,
    KEYWORD_RULES,
    MIN_BOOKING_SIMILARITY,
    SAVED_EXAMPLE_LIMIT,
    SMALL_SUBSCRIPTION_GROUP,
    SMALL_SUBSCRIPTION_LIMIT,
    SOFTWARE_SUBSCRIPTION,
)
from app.models import CommodityGroup, Organization, OrderLine, ProcurementRequest
from app.schemas.extraction import ExtractedVendorData
from app.services.article_search import ensure_embeddings

logger = logging.getLogger(__name__)


def booked_group_name(data: ExtractedVendorData) -> str | None:
    """Acme's required group for the quote, or None when no rule or several rules disagree."""
    text = " ".join([data.title, *(line.position_description for line in data.order_lines)]).lower()
    booked = {name for name, pattern in KEYWORD_RULES.items() if re.search(pattern, text)}
    total = data.total_cost or sum(line.total_price for line in data.order_lines)
    if re.search(SOFTWARE_SUBSCRIPTION, text, re.S) and total < SMALL_SUBSCRIPTION_LIMIT:
        booked.add(SMALL_SUBSCRIPTION_GROUP)
    return booked.pop() if len(booked) == 1 else None


def apply_commodity_rules(
    organization_slug: str | None, data: ExtractedVendorData, groups: Iterable[CommodityGroup]
) -> bool:
    """Book the group a keyword rule requires; True when one was applied."""
    # shortcut: keyed on Acme's seeded slug, like the approval policy; move to org settings
    # when a second tenant needs rules.
    if organization_slug != "acme":
        return False
    name = booked_group_name(data)
    group = next((g for g in groups if g.name == name), None) if name else None
    if group:
        data.commodity_group_id, data.commodity_group_name = group.id, group.name
    return group is not None


def apply_booking_examples(
    db: Session, organization_slug: str | None, data: ExtractedVendorData, groups: Iterable[CommodityGroup]
) -> None:
    """Book the group of Acme's closest known booking when a line is clearly the same kind of item.

    The confirmed bookings (the brief) are checked first. Acme's saved requests, except rejected ones,
    only extend them, so a wrong past booking cannot override a confirmed one. Lines that match
    different groups leave the model's choice alone, as do embedding failures.
    """
    if organization_slug != "acme" or not data.order_lines:
        return
    groups = list(groups)
    by_id = {g.id: g for g in groups}
    by_name = {g.name: g for g in groups}
    confirmed = [(text, by_name[name].id, limit) for text, name, limit in BOOKING_EXAMPLES if name in by_name]
    saved = [
        (description, group_id, None)
        for description, group_id in db.execute(
            select(OrderLine.position_description, ProcurementRequest.commodity_group_id)
            .join(ProcurementRequest, OrderLine.request_id == ProcurementRequest.id)
            .join(Organization, ProcurementRequest.organization_id == Organization.id)
            .where(Organization.slug == organization_slug, ProcurementRequest.approval_status != "rejected")
            .order_by(ProcurementRequest.created_at.desc())
            .limit(SAVED_EXAMPLE_LIMIT)
        )
        if group_id in by_id
    ]
    lines = {line.position_description for line in data.order_lines}
    try:
        vectors = ensure_embeddings(db, lines | {text for text, _, _ in confirmed + saved})
    except Exception:  # noqa: BLE001 — a failed embedding call must not fail the extraction
        logger.exception("Embedding Acme bookings failed; keeping the model's group")
        return
    total = data.total_cost or sum(line.total_price for line in data.order_lines)

    def nearest(examples, line):
        if line not in vectors:
            return None
        score, group_id = max(
            (
                (sum(x * y for x, y in zip(vectors[line], vectors[text])), group_id)
                for text, group_id, limit in examples
                if text in vectors and (limit is None or total < limit)
            ),
            default=(0, None),
        )
        return group_id if score >= MIN_BOOKING_SIMILARITY else None

    booked = {nearest(confirmed, line) or nearest(saved, line) for line in lines} - {None}
    if len(booked) == 1:
        group = by_id[booked.pop()]
        data.commodity_group_id, data.commodity_group_name = group.id, group.name
