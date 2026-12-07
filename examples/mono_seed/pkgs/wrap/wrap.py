"""Word wrapping."""


def wrap(text, width):
    """Split text into lines of at most `width` characters, breaking at spaces."""
    lines, cur = [], ""
    for word in text.split():
        cand = word if not cur else cur + " " + word
        if len(cand) < width:
            cur = cand
        else:
            if cur:
                lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines
