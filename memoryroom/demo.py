"""Fictional sample project. No private or owner data."""

DEMO_PILOT_NAME = "Demo pilot"
DEMO_NOTES = [
    (
        "Harbor Bakery sample project: opening day is March 14. This is demo data only.",
        "demo-seed",
    ),
    (
        "Harbor Bakery sample project: the signature item is honey rye bread.",
        "demo-seed",
    ),
    (
        "Harbor Bakery sample project: the team chose paper bags, not plastic.",
        "demo-seed",
    ),
    (
        "Harbor Bakery sample project: Saturday tasting starts at 10am at the sample stall.",
        "demo-seed",
    ),
]


def seed_demo(store, invite_label="demo"):
    created = store.create_pilot(DEMO_PILOT_NAME, label=invite_label)
    for text, source in DEMO_NOTES:
        store.add_memory(created["pilot_id"], text, source)
    return created
