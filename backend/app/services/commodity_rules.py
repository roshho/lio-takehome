"""Apply an organization's fixed commodity bookings on top of the model's classification."""

import re
from collections.abc import Iterable

from app.data.acme_commodity_rules import (
    KEYWORD_RULES,
    SMALL_SUBSCRIPTION_GROUP,
    SMALL_SUBSCRIPTION_LIMIT,
    SOFTWARE_SUBSCRIPTION,
)
from app.models import CommodityGroup
from app.schemas.extraction import ExtractedVendorData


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
) -> None:
    # shortcut: keyed on Acme's seeded slug, like the approval policy; move to org settings
    # when a second tenant needs rules.
    if organization_slug != "acme":
        return
    name = booked_group_name(data)
    group = next((g for g in groups if g.name == name), None) if name else None
    if group:
        data.commodity_group_id, data.commodity_group_name = group.id, group.name
