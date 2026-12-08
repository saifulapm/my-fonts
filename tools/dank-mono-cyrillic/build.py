from math import floor
from pathlib import Path
from tempfile import TemporaryDirectory

from fontTools.misc.arrayTools import intRect
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.t2CharStringPen import T2CharStringPen
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables.O_S_2f_2 import intersectUnicodeRanges


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "dist" / "dank-mono-cyrillic"
GLYPHS = Path(__file__).resolve().parent / "glyphs"
STYLES = ("Regular", "Italic", "Bold")
FAMILIES = {
    "DankMonoCyrillic": ("Dank Mono Cyrillic", "Dank Mono", "DankMono"),
    "DankMonoCyrillic-NerdFont": (
        "Dank Mono Cyrillic Nerd Font", "DankMono Nerd Font", "DankMonoNerdFont"
    ),
    "DankMonoCyrillic-NerdFontMono": (
        "Dank Mono Cyrillic Nerd Font Mono", "DankMono Nerd Font", "DankMonoNerdFontMono"
    ),
}
SOURCES = {
    f"{family}-{style}.otf": ROOT / directory / f"{stem}-{style}.otf"
    for family, (_, directory, stem) in FAMILIES.items()
    for style in STYLES
}
CELL_WIDTH = 660
PRIVATE_NOTICE = "Private local modification, not for distribution"


def append_glyphs(font, drawings, glyph_set):
    cff = font["CFF "].cff
    top = cff[0]
    charstrings = top.CharStrings
    glyph_order = font.getGlyphOrder()
    cmap = {ord(char): f"uni{ord(char):04X}" for char in sorted(drawings)}
    for table in font["cmap"].tables:
        if table.isUnicode() and table.format in (4, 12):
            overlap = cmap.keys() & table.cmap.keys()
            if overlap:
                raise ValueError(f"Existing Unicode mappings: {sorted(overlap)}")
    if set(cmap.values()).intersection(glyph_order):
        raise ValueError("New glyph names overlap the source charset")

    private = top.Private
    width = None if CELL_WIDTH == private.defaultWidthX else CELL_WIDTH - private.nominalWidthX
    index = charstrings.charStringsIndex
    for char, drawing in sorted(drawings.items()):
        glyph_name = cmap[ord(char)]
        pen = T2CharStringPen(width, glyph_set, roundTolerance=0)
        drawing.replay(pen)
        charstring = pen.getCharString(private, cff.GlobalSubrs)
        bounds = charstring.calcBounds(charstrings)
        if bounds is None:
            raise ValueError(f"Empty outline for U+{ord(char):04X}")
        font["hmtx"][glyph_name] = CELL_WIDTH, floor(bounds[0])

        charstrings.charStrings[glyph_name] = len(index)
        index.append(charstring)

    top.charset = glyph_order + list(cmap.values())
    font.setGlyphOrder(top.charset)

    for table in font["cmap"].tables:
        if table.isUnicode() and table.format in (4, 12):
            table.cmap.update(cmap)

    os2 = font["OS/2"]
    os2.setUnicodeRanges(os2.getUnicodeRanges() | intersectUnicodeRanges(cmap))
    if ord("Б") in cmap:
        os2.ulCodePageRange1 |= 1 << 2
    if "DSIG" in font and font["DSIG"].usNumSigs:
        del font["DSIG"]

    return cmap


def rename_font(font, family, style, postscript_name):
    full_name = f"{family} {style}"
    names = {
        1: family,
        3: f"{postscript_name};{font['head'].fontRevision:g}",
        4: full_name,
        6: postscript_name,
        16: family,
        17: style,
        18: full_name,
        21: family,
        25: postscript_name.rsplit("-", 1)[0].replace("-", ""),
    }
    name_table = font["name"]
    for record in name_table.names:
        if record.nameID in names:
            record.string = names[record.nameID]
    for platform, encoding, lang in ((1, 0, 0), (3, 1, 0x409)):
        existing = name_table.getName(13, platform, encoding, lang)
        notice = f"{existing.toUnicode()}\n{PRIVATE_NOTICE}" if existing else PRIVATE_NOTICE
        name_table.setName(notice, 13, platform, encoding, lang)
        name_table.setName(family, 16, platform, encoding, lang)
        name_table.setName(style, 17, platform, encoding, lang)

    cff = font["CFF "].cff
    cff.fontNames[0] = postscript_name
    cff[0].FamilyName = family
    cff[0].FullName = full_name


def export_svgs(font, cmap, style):
    directory = GLYPHS / style
    directory.mkdir(parents=True, exist_ok=True)
    charstrings = font["CFF "].cff[0].CharStrings
    hhea = font["hhea"]
    for glyph_name in cmap.values():
        charstring = charstrings[glyph_name]
        x_min, y_min, x_max, y_max = intRect(charstring.calcBounds(charstrings))
        left, right = min(0, x_min), max(CELL_WIDTH, x_max)
        top, bottom = max(hhea.ascent, y_max), min(hhea.descent, y_min)
        pen = SVGPathPen(charstrings)
        charstring.draw(pen)
        view_box = f"{left} {-top} {right - left} {top - bottom}"
        (directory / f"{glyph_name}.svg").write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{view_box}">\n'
            f'  <path transform="scale(1 -1)" d="{pen.getCommands()}"/>\n'
            '</svg>\n',
            encoding="utf-8",
        )


def main():
    from marks import add_cyrillic_marks
    from outlines import outlines

    OUTPUT.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=OUTPUT) as temporary:
        staging = Path(temporary)
        for style in STYLES:
            original_name = f"DankMonoCyrillic-{style}.otf"
            with TTFont(SOURCES[original_name], lazy=True) as original:
                drawings = outlines(original, style)
                glyph_set = original.getGlyphSet()
                for stem, (family, _, _) in FAMILIES.items():
                    postscript_name = f"{stem}-{style}"
                    filename = f"{postscript_name}.otf"
                    with TTFont(SOURCES[filename], lazy=True, recalcTimestamp=False) as font:
                        cmap = append_glyphs(font, drawings, glyph_set)
                        add_cyrillic_marks(font, cmap, style)
                        rename_font(font, family, style, postscript_name)
                        font.save(staging / filename)
                        if filename == original_name:
                            export_svgs(font, cmap, style)
        for filename in SOURCES:
            (staging / filename).replace(OUTPUT / filename)


if __name__ == "__main__":
    main()
