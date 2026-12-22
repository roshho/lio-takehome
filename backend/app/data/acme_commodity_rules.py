"""Acme Corp's non-negotiable commodity bookings (case brief, section 3).

Acme books these items under groups that differ from where a classifier puts them, and two of
the groups are missing from the shared taxonomy, so the seed adds them.
"""

# (id, category, name): appended after the generated taxonomy, which ends at id 2000.
EXTRA_COMMODITY_GROUPS: list[tuple[int, str, str]] = [
    (2001, "Information Technology", "IT Hardware"),
    (2002, "Office & Administration", "Office Supplies"),
]

# shortcut: "small" is not defined in the brief; Acme to confirm. Reuses the $2,000 approval line.
SMALL_SUBSCRIPTION_LIMIT = 2000

# Booked group name -> pattern over the quote title and order line descriptions.
KEYWORD_RULES: dict[str, str] = {
    "Electrical Engineering": r"\bcable[\s-]+ties?\b",
    "IT Hardware": r"\btoner\b",
}
SMALL_SUBSCRIPTION_GROUP = "Office Supplies"
SOFTWARE_SUBSCRIPTION = r"\bsoftware\b.*\bsubscriptions?\b|\bsubscriptions?\b.*\bsoftware\b"
