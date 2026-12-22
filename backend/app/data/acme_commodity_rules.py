"""Acme Corp's policies, seeded into its organization settings (case brief, sections 3 and bonus).

Acme books some items under groups that differ from where a classifier puts them, and two of
those groups are missing from the shared taxonomy, so the seed adds them.
"""

# (id, category, name): appended after the generated taxonomy, which ends at id 2000.
EXTRA_COMMODITY_GROUPS: list[tuple[int, str, str]] = [
    (2001, "Information Technology", "IT Hardware"),
    (2002, "Office & Administration", "Office Supplies"),
]

SOFTWARE_SUBSCRIPTION = r"\bsoftware\b.*\bsubscriptions?\b|\bsubscriptions?\b.*\bsoftware\b"

# Merged into Acme's settings by the seed for keys the organization has not set itself.
ACME_SETTINGS: dict = {
    "approval_threshold": 2000,
    "commodity_rules": [
        {"pattern": r"\bcable[\s-]+ties?\b", "group": "Electrical Engineering"},
        {"pattern": r"\btoner\b", "group": "IT Hardware"},
        # "small" is not defined in the brief, so Acme must confirm; this reuses the $2,000 line.
        {"pattern": SOFTWARE_SUBSCRIPTION, "group": "Office Supplies", "max_total": 2000},
    ],
    # The same confirmed bookings, matched by embedding similarity for wordings the rules miss.
    "commodity_examples": [
        {"text": "Nylon cable ties, 8 inch, 100-pack", "group": "Electrical Engineering"},
        {"text": "Black laser printer toner cartridge", "group": "IT Hardware"},
        {"text": "Small software subscription, 2 seats, monthly", "group": "Office Supplies", "max_total": 2000},
    ],
}
