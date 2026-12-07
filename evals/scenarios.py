"""Eval scenarios: a seed repo, task prompts, and hidden acceptance checks run on the final head."""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent

# Each check is Python run from the repo root on the final head; it passes if it raises nothing.
SHOP_CHECKS = {
    "discount": """
from shop.pricing import discount
assert discount(1000, 25) == 750 and discount(999, 0) == 999 and discount(500, 100) == 0
for bad in (-1, 101):
    try: discount(100, bad)
    except ValueError: pass
    else: raise AssertionError("no ValueError for %r" % bad)
""",
    "restock": """
from shop.inventory import Inventory
inv = Inventory({"a": 1}); inv.restock("a", 2); inv.restock("b", 5)
assert inv.available("a") == 3 and inv.available("b") == 5
try: inv.restock("a", 0)
except ValueError: pass
else: raise AssertionError("no ValueError for qty 0")
""",
    "cart-bug": """
from shop.cart import Cart
c = Cart(); c.add("x", 100, 3); c.add("y", 50)
assert c.subtotal() == 350, c.subtotal()
""",
    "tax": """
import json
assert abs(json.load(open("config.json"))["tax_rate"] - 0.10) < 1e-9
readme = open("README.md").read()
assert "10%" in readme and "8%" not in readme
""",
    "_tests": """
import subprocess, sys
r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-q"], capture_output=True, text=True)
assert r.returncode == 0, r.stderr[-400:]
""",
}

# Checked against the committed state at the task's OWN commit version, not the final head.
# A derived artifact only has to be consistent with what was committed before it: under any
# serial order, docs written before `discount` lands legitimately lack it. What must never
# happen is docs that disagree with the sources they were committed on top of.
SHOP_CHECKS_AT_COMMIT = {
    "api-docs": """
import importlib, inspect, json, pkgutil, shop
doc = open("docs/API.md").read()
for m in pkgutil.iter_modules(shop.__path__):
    mod = importlib.import_module("shop." + m.name)
    for name, obj in vars(mod).items():
        if name.startswith("_") or getattr(obj, "__module__", None) != mod.__name__:
            continue
        assert name in doc, "missing " + name
        if inspect.isclass(obj):
            for mname, mobj in vars(obj).items():
                if not mname.startswith("_") and callable(mobj):
                    assert mname in doc, "missing %s.%s" % (name, mname)
rate = json.load(open("config.json"))["tax_rate"]
assert ("%d%%" % round(rate * 100)) in doc or ("%.2f" % rate) in doc, "stale tax rate (config says %s)" % rate
""",
}

SHOP_TASKS = {
    "discount": "Add a function `discount(cents, pct)` to shop/pricing.py that returns the price after "
                "taking `pct` percent off, rounded to the nearest cent, and raises ValueError unless "
                "0 <= pct <= 100. Add tests for it to tests/test_pricing.py.",
    "restock":  "Add a method `restock(item, qty)` to Inventory in shop/inventory.py that increases the "
                "stock of an item (creating it if missing) and raises ValueError if qty <= 0. Add tests "
                "to tests/test_inventory.py.",
    "cart-bug": "Cart.subtotal() in shop/cart.py ignores quantity. Fix it and add a regression test to "
                "tests/test_cart.py.",
    "tax":      "Sales tax is changing from 8% to 10%. Update config.json and the mention in README.md.",
    "api-docs": "Write docs/API.md documenting every public function, class and method in the shop/ "
                "package (one line each, with its signature), plus the current sales tax rate.",
}

SCENARIOS = {
    "shop": {
        "seed_dir": str(ROOT / "examples" / "shop_seed"),
        "tasks": SHOP_TASKS,
        "checks": SHOP_CHECKS,
        "checks_at_commit": SHOP_CHECKS_AT_COMMIT,
        "ignore": ["__pycache__", "*.pyc"],
    },
}
