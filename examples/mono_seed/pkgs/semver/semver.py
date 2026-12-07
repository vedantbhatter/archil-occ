"""Semantic version helpers."""


def parse(version):
    """Split "MAJOR.MINOR.PATCH" into a tuple of three ints."""
    parts = version.split(".")
    if len(parts) != 3:
        raise ValueError("not a semantic version: %r" % version)
    return tuple(int(p) for p in parts)


def compare(a, b):
    """Return -1, 0 or 1 as version a is lower than, equal to or higher than b."""
    pa, pb = parse(a), parse(b)
    return (pa > pb) - (pa < pb)
