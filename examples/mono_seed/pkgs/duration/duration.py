"""Parse durations such as "2h", "45s" or "1h30m" into seconds."""
import re

_UNITS = {"h": 3600, "s": 1}


def parse_duration(text):
    """Return the number of seconds in a duration string."""
    total = 0
    for amount, unit in re.findall(r"(\d+)([hms])", text):
        total += int(amount) * _UNITS.get(unit, 0)
    return total
