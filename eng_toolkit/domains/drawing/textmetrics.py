"""How wide a text is on the sheet, in text heights.  Pure arithmetic, no font file and no engine.

The drawing's text style is Arial and a DXF text height is the height of a capital letter, which is 0.716 of the em.  The
advances below are Arial's (the same as Helvetica's, in thousandths of an em), so a width here is the width a viewer draws
and does not depend on the fonts of the machine that lays the sheet out.  A 0.62 average per character, which this module
replaces, was 10 to 30 percent too small for capitals and digits.

* Printable ASCII: the table.  A character that is not in it (accented Latin, Greek, symbols) counts 0.556 em.
* East Asian wide and full-width characters (CJK): 1.0 em, which is how every CJK font is built.
"""

from __future__ import annotations

import unicodedata

CAP_HEIGHT_EM = 0.716  # of Arial: text height / em
WIDE_ADVANCE = 1000
DEFAULT_ADVANCE = 556

_GROUPS: tuple[tuple[int, str], ...] = (
    (278, " !,./:;I[" + chr(92) + "]ft"),
    (222, "ijl"),
    (191, "'"),
    (260, "|"),
    (333, "()-`r"),
    (334, "{}"),
    (355, '"'),
    (389, "*"),
    (469, "^"),
    (500, "Jcksvxyz"),
    (556, "#$0123456789?L_abdeghnopqu"),
    (584, "+<=>~×"),
    (611, "FTZ"),
    (667, "ABEKPSVXY&"),
    (722, "CDHNRUw"),
    (778, "GOQØ"),
    (833, "Mm"),
    (889, "%"),
    (944, "W"),
    (1015, "@"),
    (400, "°"),
    (549, "±"),
)
ADVANCE: dict[str, int] = {char: width for width, chars in _GROUPS for char in chars}


def advance(char: str) -> int:
    """Advance of one character in thousandths of an em."""
    if char in ADVANCE:
        return ADVANCE[char]
    return WIDE_ADVANCE if unicodedata.east_asian_width(char) in ("W", "F") else DEFAULT_ADVANCE


def text_em(text: str) -> float:
    """Width of ``text`` in text heights: multiply by the text height (and the width factor) for millimetres."""
    return sum(advance(c) for c in text) / 1000.0 / CAP_HEIGHT_EM
