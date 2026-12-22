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

# Confirmed bookings (the brief), embedded and matched against quote lines the keyword rules miss:
# (description, booked group name, only while the quote total is below this limit).
BOOKING_EXAMPLES: list[tuple[str, str, float | None]] = [
    ("Nylon cable ties, 8 inch, 100-pack", "Electrical Engineering", None),
    ("Black laser printer toner cartridge", "IT Hardware", None),
    ("Small software subscription, 2 seats, monthly", SMALL_SUBSCRIPTION_GROUP, SMALL_SUBSCRIPTION_LIMIT),
]
# shortcut: cosine cut-off calibrated with text-embedding-3-small on the three bookings (matches 0.58+,
# unrelated lines under 0.47, near neighbours such as ink cartridges up to 0.67); recalibrate on a model change.
MIN_BOOKING_SIMILARITY = 0.55
SAVED_EXAMPLE_LIMIT = 500  # newest saved Acme order lines used as extra examples
SOFTWARE_SUBSCRIPTION = r"\bsoftware\b.*\bsubscriptions?\b|\bsubscriptions?\b.*\bsoftware\b"
