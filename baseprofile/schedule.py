"""The two independent runners execute opposite orders within each pair."""

PAIRS = (
    ("clean", ("base", "base")),
    ("profile", ("base", "E")),
    ("clean", ("E", "base")),
    ("profile", ("base", "base")),
    ("clean", ("base", "E")),
    ("profile", ("E", "base")),
    ("clean", ("base", "base")),
    ("profile", ("base", "E")),
    ("clean", ("E", "base")),
    ("profile", ("base", "base")),
    ("profile", ("E", "base")),
    ("clean", ("base", "E")),
)


def rows(replica):
    if replica not in (1, 2):
        raise ValueError(f"unexpected replica {replica}")
    pairs = PAIRS if replica == 1 else reversed(PAIRS)
    return [
        (arm, phase)
        for phase, pair in pairs
        for arm in (pair if replica == 1 else reversed(pair))
    ]
