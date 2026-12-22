"""Apply an organization's fixed commodity bookings (from its settings) on top of the model's classification."""

import re
import uuid
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.data.acme_commodity_rules import EXTRA_COMMODITY_GROUPS
from app.models import CommodityGroup, Organization, OrganizationMember
from app.schemas.extraction import ExtractedVendorData

_FLAGS = re.IGNORECASE | re.DOTALL


def organization_settings(db: Session, user_id: uuid.UUID) -> dict:
    """The settings of the user's organization; empty when the user has none."""
    settings = db.scalar(
        select(Organization.settings)
        .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
        .where(OrganizationMember.user_id == user_id)
    )
    return settings or {}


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
) -> None:
    name = booked_group_name((settings or {}).get("commodity_rules", []), data)
    group = next((g for g in groups if g.name == name), None) if name else None
    if group:
        data.commodity_group_id, data.commodity_group_name = group.id, group.name


def offered_groups(groups: Iterable[CommodityGroup], settings: dict | None) -> list[CommodityGroup]:
    """Groups the organization may use: the extra groups only when its own rules book into them."""
    extra = {name for _, _, name in EXTRA_COMMODITY_GROUPS}
    used = {rule["group"] for rule in (settings or {}).get("commodity_rules", [])}
    return [g for g in groups if g.name not in extra or g.name in used]
