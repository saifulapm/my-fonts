from fontTools.otlLib.builder import buildAnchor, buildLookup, buildMarkBasePosSubtable
from fontTools.pens.boundsPen import BoundsPen


def glyph_bounds(name, glyph_set):
    pen = BoundsPen(glyph_set)
    glyph_set[name].draw(pen)
    return pen.bounds


def add_cyrillic_marks(font, cmap, style):
    glyph_set = font.getGlyphSet()
    unicode_map = font.getBestCmap()
    marks = {}
    for codepoint in (0x0300, 0x0301, 0x0306, 0x0308):
        name = unicode_map[codepoint]
        left, bottom, right, _ = glyph_bounds(name, glyph_set)
        marks[name] = (0, buildAnchor(round((left + right) / 2), round(bottom)))

    bases = {}
    for codepoint, name in cmap.items():
        if not 0x0400 <= codepoint < 0x0500:
            continue
        left, _, right, top = glyph_bounds(name, glyph_set)
        # Descenders and exit strokes shift italic bounds left of the upper counter.
        italic_shift = 48 if style == "Italic" else 0
        center = round((left + right) / 2) + italic_shift
        bases[name] = {0: buildAnchor(center, round(top) + 52)}

    gpos = font["GPOS"].table
    lookups = gpos.LookupList
    index = len(lookups.Lookup)
    subtable = buildMarkBasePosSubtable(marks, bases, font.getReverseGlyphMap())
    lookups.Lookup.append(buildLookup([subtable]))
    lookups.LookupCount = len(lookups.Lookup)
    for record in gpos.FeatureList.FeatureRecord:
        if record.FeatureTag == "mark":
            record.Feature.LookupListIndex.append(index)
            record.Feature.LookupCount = len(record.Feature.LookupListIndex)
