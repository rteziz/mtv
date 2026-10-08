"""Coordinates in the original source; offsets are zero-based characters."""
from bisect import bisect_right
import re


class SourceMap:
    def __init__(self, text):
        self.starts = [0] + [m.end() for m in re.finditer(r"\r\n|\r|\n", text)]

    def position(self, offset):
        row = bisect_right(self.starts, offset) - 1
        return {"offset": offset, "line": row + 1,
                "col": offset - self.starts[row] + 1}

    def span(self, start, end):
        return {"start": self.position(start), "end": self.position(end)}
