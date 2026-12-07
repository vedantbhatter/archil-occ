"""Stock levels, kept in a plain dict of item -> quantity."""


class Inventory:
    def __init__(self, stock=None):
        self.stock = dict(stock or {})

    def available(self, item):
        return self.stock.get(item, 0)

    def remove(self, item, qty):
        if qty > self.available(item):
            raise ValueError("not enough stock for %s" % item)
        self.stock[item] -= qty
