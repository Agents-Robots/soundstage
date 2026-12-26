"""What the command line prints: warnings, hints and errors, tables, a progress line. Standard library
only."""

from __future__ import annotations

import os
import sys
import unicodedata


def show(kind: str, text: str) -> None:
    """One warning, hint or error."""
    print(f"{kind}: {text}", file=sys.stderr, flush=True)


PROGRESS_VARIABLE = "SOUNDSTAGE_PROGRESS"
"""Environment variable: set, every step of the progress is a line of its own that starts with
``PROGRESS_MARK``, for a program that runs the command line and shows the progress itself."""
PROGRESS_MARK = "progress: "


class Progress:
    """A line that is written over on a terminal; elsewhere nothing, unless ``PROGRESS_VARIABLE`` asks for it."""

    def __init__(self):
        self.shown = 0

    def update(self, text: str) -> None:
        if os.environ.get(PROGRESS_VARIABLE):
            print(PROGRESS_MARK + text.strip(), flush=True)
        elif sys.stdout.isatty():
            print("\r" + text.ljust(self.shown), end="", flush=True)
            self.shown = len(text)

    def clear(self) -> None:
        if self.shown:
            print("\r" + " " * self.shown + "\r", end="", flush=True)
            self.shown = 0


def width(text: str) -> int:
    """Columns that a text takes on a terminal: two for a wide character (猫), none for a combining accent."""
    return sum(0 if unicodedata.combining(c) else 2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


def printable(text: str) -> str:
    """The text as it is printed: characters that the output cannot show as escapes (Windows, in a pipe)."""
    encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
    return text.encode(encoding, "backslashreplace").decode(encoding)


def table(rows: list[list], header: list[str]) -> str:
    rows = [[printable(str(c)) for c in r] for r in rows]
    widths = [max(map(width, column)) for column in zip(header, *rows)]
    lines = [header, ["-" * w for w in widths], *rows]
    return "\n".join("  ".join(c + " " * (w - width(c)) for c, w in zip(line, widths)).rstrip() for line in lines)


def count(n: int, thing: str) -> str:
    return f"{n} {thing}" + ("" if n == 1 else "s")


def frame_list(f: float | list | None) -> str:
    if f is None:
        return "-"
    if isinstance(f, list):
        return f"{f[0]:g}" if len(f) == 1 else f"{f[0]:g}..{f[-1]:g} ({len(f)}x)"
    return f"{f:g}"


def span(r: list | None) -> str:
    """A pair of numbers as ``a-b``."""
    return f"{r[0]:g}-{r[1]:g}" if r else "-"
