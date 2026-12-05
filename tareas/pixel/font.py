"""Two pixel fonts (5x7 for text and numbers, 3x5 capitals for labels) drawn at whole multiples."""

from __future__ import annotations

import unicodedata
from functools import lru_cache

from PIL import Image

# 5x7: five columns per character from "space" on, lowest bit at the top.
_BODY = """0000000000 00005F0000 0007000700 147F147F14 242A7F2A12 2313086462 3649562050 0000070000 001C224100 0041221C00
2A1C7F1C2A 08083E0808 0050300000 0808080808 0060600000 2010080402 3E4141413E 00427F4000 6251494946 2241494936 1814127F10
2745454539 3E49494932 0171090503 3649494936 264949493E 0036360000 0056360000 0814224100 1414141414 0041221408
0201510906 324979413E 7E1111117E 7F49494936 3E41414122 7F4141413E 7F49494941 7F09090901 3E4149497A 7F0808087F
00417F4100 2040413F01 7F08142241 7F40404040 7F020C027F 7F0408107F 3E4141413E 7F09090906 3E4151215E 7F09192946
2649494932 01017F0101 3F4040403F 1F2040201F 3F4038403F 6314081463 0708700807 6151494543 007F414100 0204081020
0041417F00 0402010204 4040404040 0001020400 2054545478 7F48444438 3844444420 384444487F 3854545418 087E090102
0C5252523E 7F08040478 00447D4000 2040443D00 7F10284400 00417F4000 7C04180478 7C08040478 3844444438 7C14141408
081414187C 7C08040408 4854545420 043F444020 3C4040207C 1C2040201C 3C4030403C 4428102844 0C5050503C 4464544C44
0008364100 00007F0000 0041360800 0804081008""".split()
BODY = {chr(32 + i): bytes.fromhex(code) for i, code in enumerate(_BODY)} | {
    # These hang below the line.
    ",": bytes.fromhex("0080600000"), "g": bytes.fromhex("18A4A4A47C"), "j": bytes.fromhex("0080847D00"),
    "p": bytes.fromhex("FC24242418"), "q": bytes.fromhex("18242424FC"), "y": bytes.fromhex("1CA0A0A07C"),
    "°": bytes.fromhex("0006090906"), "↓": bytes.fromhex("10207F2010"), "↑": bytes.fromhex("04027F0204"),
    "·": bytes.fromhex("0000080000"), "…": bytes.fromhex("4000400040"), "▸": bytes.fromhex("003E1C0800"),
}

# 3x5: five rows per character, three bits each.
LABEL = {char: rows for char, rows in zip(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.,:/%-+·°↓↑()",
    """25755 65656 34443 65556 74647 74644 34553 55755 72227 11152 55655 44447 57755 65555 25552 65644 25563 65655
    34216 72222 55557 55552 55775 55255 55222 71247 75557 26227 61247 61216 55711 74616 34757 71222 75757 75716
    00002 00024 02020 11244 51245 00700 02720 00200 25200 22272 27222 12221 42224""".split())}


def _plain(char: str, font: dict) -> str:
    if char in font:
        return char
    base = unicodedata.normalize("NFD", char)[0]
    return base if base in font else "?" if "?" in font else "-"


@lru_cache(maxsize=512)
def _glyph(char: str, small: bool, scale: int) -> Image.Image:
    """One character as a mask, without empty columns at its sides (digits keep a fixed width)."""
    if small:
        rows = LABEL[_plain(char, LABEL)] if char != " " else "00000"
        bits = [[int(row) >> (2 - x) & 1 for x in range(3)] for row in rows]
    else:
        columns = list(BODY[_plain(char, BODY)])
        if char == " ":
            columns = [0] * 3
        elif not char.isdigit():
            while columns and not columns[0]:
                columns.pop(0)
            while columns and not columns[-1]:
                columns.pop()
        bits = [[column >> y & 1 for column in columns] for y in range(8)]
    image = Image.new("L", (len(bits[0]), len(bits)))
    image.putdata([255 * bit for row in bits for bit in row])
    return image.resize((image.width * scale, image.height * scale), Image.NEAREST)


@lru_cache(maxsize=1024)
def mask(text: str, scale: int = 1, small: bool = False) -> Image.Image:
    """Text as a mask to paint through."""
    if small:
        text = text.upper()
    glyphs = [_glyph(char, small, scale) for char in text] or [_glyph(" ", small, scale)]
    image = Image.new("L", (sum(g.width + scale for g in glyphs) - scale, glyphs[0].height))
    x = 0
    for glyph in glyphs:
        image.paste(glyph, (x, 0))
        x += glyph.width + scale
    return image


def fit(text: str, width: int, scale: int = 1) -> str:
    """Shorten text to a pixel width."""
    if mask(text, scale).width <= width:
        return text
    while text and mask(text + "…", scale).width > width:
        text = text[:-1]
    return text.rstrip() + "…"
