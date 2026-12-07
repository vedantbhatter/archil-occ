"""A cart of (item, unit price in cents, quantity) lines."""
from shop.pricing import with_tax


class Cart:
    def __init__(self):
        self.lines = []

    def add(self, item, unit_cents, qty=1):
        self.lines.append((item, unit_cents, qty))

    def subtotal(self):
        return sum(unit for _item, unit, _qty in self.lines)

    def total(self):
        return with_tax(self.subtotal())
