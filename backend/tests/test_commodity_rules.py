"""Acme's commodity bookings applied to extracted quotes."""
from types import SimpleNamespace

import pytest

from app.schemas.extraction import ExtractedVendorData, OrderLineData
from app.services.commodity_rules import apply_commodity_rules, booked_group_name

GROUPS = [SimpleNamespace(id=i, name=n) for i, n in
          [(11, "Electrical Engineering"), (2001, "IT Hardware"), (2002, "Office Supplies"), (31, "Software")]]


def quote(*descriptions: str, total: float = 100.0, title: str = "") -> ExtractedVendorData:
    lines = [OrderLineData(position_description=d, total_price=total / len(descriptions)) for d in descriptions]
    return ExtractedVendorData(title=title, order_lines=lines, total_cost=total,
                               commodity_group_id=31, commodity_group_name="Software")


@pytest.mark.parametrize(
    ("data", "group"),
    [
        (quote("Nylon cable ties, 8 inch, 100-pack"), "Electrical Engineering"),
        (quote("Heavy duty Cable-Tie assortment"), "Electrical Engineering"),  # singular and hyphenated forms count
        (quote("Black laser printer TONER cartridge"), "IT Hardware"),
        (quote("Small software subscription, 2 seats, monthly", total=24), "Office Supplies"),
        (quote("Software subscription, 500 seats, annual", total=45000), None),  # not small
        (quote("Office chair"), None),
        (quote("Cable ties", "Toner cartridge"), None),  # conflicting rules: keep the model's choice
        (quote("USB cable"), None),
        (quote("Item", title="Toner Order"), "IT Hardware"),  # the title counts too
    ],
)
def test_booked_group_name(data, group):
    assert booked_group_name(data) == group


def test_rules_apply_to_acme_only():
    for slug, expected in [("acme", 11), ("walmart", 31), (None, 31)]:
        data = quote("Nylon cable ties")
        apply_commodity_rules(slug, data, GROUPS)
        assert data.commodity_group_id == expected


def test_acme_override_sets_id_and_name():
    data = quote("Black laser printer toner cartridge")
    apply_commodity_rules("acme", data, GROUPS)
    assert (data.commodity_group_id, data.commodity_group_name) == (2001, "IT Hardware")
