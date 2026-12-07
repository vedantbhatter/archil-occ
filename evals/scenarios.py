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

def _pkg(name, body):
    return 'import sys; sys.path.insert(0, "pkgs/%s")\n' % name + body


MONO_CHECKS = {
    "slug": _pkg("slug", """
from slug import slugify
assert slugify("Hello, World!") == "hello-world"
assert slugify("Hello World Again", max_len=11) == "hello-world"
assert slugify("abc def", max_len=4) == "abc"
"""),
    "roman": _pkg("roman", """
from roman import from_roman, to_roman
assert from_roman("XIV") == 14 and from_roman(to_roman(1994)) == 1994
try: from_roman("XYZ")
except ValueError: pass
else: raise AssertionError("no ValueError")
"""),
    "duration": _pkg("duration", """
from duration import parse_duration
assert parse_duration("1h30m") == 5400 and parse_duration("1h1m1s") == 3661 and parse_duration("45s") == 45
"""),
    "semver": _pkg("semver", """
from semver import bump
assert (bump("1.2.3", "major"), bump("1.2.3", "minor"), bump("1.2.3", "patch")) == ("2.0.0", "1.3.0", "1.2.4")
try: bump("1.2.3", "build")
except ValueError: pass
else: raise AssertionError("no ValueError")
"""),
    "stats": _pkg("stats", """
from stats import median
assert median([3, 1, 2]) == 2 and median([4, 1, 3, 2]) == 2.5
try: median([])
except ValueError: pass
else: raise AssertionError("no ValueError")
"""),
    "wrap": _pkg("wrap", """
from wrap import wrap
assert wrap("aaa bbb", 7) == ["aaa bbb"], wrap("aaa bbb", 7)
assert wrap("aaa bbb c", 7) == ["aaa bbb", "c"]
"""),
    "_tests": """
import os, subprocess, sys
for pkg in sorted(os.listdir("pkgs")):
    r = subprocess.run([sys.executable, "-B", "-m", "unittest", "-q"], cwd=os.path.join("pkgs", pkg),
                       capture_output=True, text=True)
    assert r.returncode == 0, pkg + ": " + r.stderr[-300:]
""",
}

# Evaluated at the index task's own commit version (see SHOP_CHECKS_AT_COMMIT).
MONO_CHECKS_AT_COMMIT = {
    "index": """
import importlib.util, os
doc = open("docs/INDEX.md").read()
for pkg in sorted(os.listdir("pkgs")):
    spec = importlib.util.spec_from_file_location(pkg, os.path.join("pkgs", pkg, pkg + ".py"))
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    for name, obj in vars(mod).items():
        if not name.startswith("_") and callable(obj) and getattr(obj, "__module__", None) == pkg:
            assert name in doc, "missing %s.%s" % (pkg, name)
""",
}

MONO_TASKS = {
    "slug":     "In pkgs/slug, add an optional `max_len=None` parameter to slugify(): when given, the slug is "
                "truncated to at most max_len characters and must not end with a hyphen. Add tests.",
    "roman":    "In pkgs/roman, add `from_roman(text)` that converts a Roman numeral string to an integer and "
                "raises ValueError if the string contains characters that are not Roman numerals. Add tests.",
    "duration": "In pkgs/duration, parse_duration() ignores minutes: \"1h30m\" returns 3600 instead of 5400. "
                "Fix it and add a regression test.",
    "semver":   "In pkgs/semver, add `bump(version, part)` where part is \"major\", \"minor\" or \"patch\"; it "
                "returns the bumped version string (lower parts reset to 0) and raises ValueError for any other "
                "part. Add tests.",
    "stats":    "In pkgs/stats, add `median(values)` (the mean of the two middle values for an even count) that "
                "raises ValueError on an empty sequence. Add tests.",
    "wrap":     "In pkgs/wrap, wrap() breaks lines one character too early: a line of exactly `width` characters "
                "should be allowed. Fix it and add a regression test.",
    # the one cross-cutting task
    "index":    "Write docs/INDEX.md listing every public function of every package under pkgs/, one line each "
                "with its signature and a short description.",
}

SCENARIOS = {
    "shop": {
        "seed_dir": str(ROOT / "examples" / "shop_seed"),
        "tasks": SHOP_TASKS,
        "checks": SHOP_CHECKS,
        "checks_at_commit": SHOP_CHECKS_AT_COMMIT,
        "ignore": ["__pycache__", "*.pyc"],
    },
    # Six independent single-package tasks plus one cross-cutting reader: conflicts should be rare.
    "mono": {
        "seed_dir": str(ROOT / "examples" / "mono_seed"),
        "tasks": MONO_TASKS,
        "checks": MONO_CHECKS,
        "checks_at_commit": MONO_CHECKS_AT_COMMIT,
        "ignore": ["__pycache__", "*.pyc"],
        "test_cmd": "cd pkgs/<name> && python3 -m unittest -q",
        "test_note": "Only run the tests of the package you changed.",
    },
}
