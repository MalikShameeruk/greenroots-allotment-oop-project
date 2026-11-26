"""Plain-text formatting helpers shared by the console and GUI interfaces."""


def _cell(value, max_width: int) -> str:
    text = "" if value is None else str(value)
    return text if len(text) <= max_width else text[: max_width - 3] + "..."


def format_table(headers: list[str], rows: list[list], max_width: int = 38) -> str:
    """Return rows as a boxed, aligned text table."""
    if not rows:
        return "  (no records)"
    text_rows = [[_cell(value, max_width) for value in row] for row in rows]
    widths = [len(header) for header in headers]
    for row in text_rows:
        for index, value in enumerate(row):
            widths[index] = max(widths[index], len(value))
    border = "+-" + "-+-".join("-" * width for width in widths) + "-+"
    lines = [border, "| " + " | ".join(h.ljust(widths[i]) for i, h in enumerate(headers)) + " |", border]
    lines += ["| " + " | ".join(v.ljust(widths[i]) for i, v in enumerate(row)) + " |" for row in text_rows]
    lines += [border, f"{len(rows)} record(s)."]
    return "\n".join(lines)


def format_key_values(pairs: list[tuple[str, object]]) -> str:
    width = max(len(label) for label, _ in pairs) + 1
    return "\n".join(f"  {label + ':':<{width}} {value}" for label, value in pairs)


def format_heading(title: str) -> str:
    return f"\n{'=' * 64}\n {title}\n{'=' * 64}"
