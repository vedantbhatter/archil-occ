"""URL slugs."""
import re


def slugify(text):
    """Lowercase, replace runs of non-alphanumerics with a hyphen, trim hyphens."""
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
