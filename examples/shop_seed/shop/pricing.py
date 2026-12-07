"""Price maths. All amounts are integer cents."""
import json
import os

_CONFIG = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config.json")


def tax_rate():
    with open(_CONFIG) as f:
        return json.load(f)["tax_rate"]


def with_tax(cents):
    """Return the amount including sales tax, rounded to the nearest cent."""
    return round(cents * (1 + tax_rate()))
