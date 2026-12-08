"""Regression tests for the Dank Mono Cyrillic fonts.

Validates the nine checked-in OTF sources and the nine artifacts build.py
writes to dist/dank-mono-cyrillic. Everything is inspected locally with
Python; the tests only print text diagnostics and never attach or transmit a
font binary.

Run from the repository root with the tool venv::

    tools/dank-mono-cyrillic/.venv/bin/python -m unittest discover \\
        -s tools/dank-mono-cyrillic/tests
"""

import hashlib
import subprocess
import sys
import unicodedata
import unittest
from functools import lru_cache
from math import floor
from pathlib import Path

import pathops
import uharfbuzz as hb
from fontTools.pens.recordingPen import RecordingPen
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[3]
TOOL = ROOT / "tools" / "dank-mono-cyrillic"
sys.path.insert(0, str(TOOL))  # build.py is the single source of truth for paths

from build import (  # noqa: E402
    CELL_WIDTH,
    FAMILIES,
    OUTPUT,
    PRIVATE_NOTICE,
    SOURCES,
    STYLES,
)

UPPER = "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ"
LOWER = "абвгдеёжзийклмнопрстуфхцчшщъыьэюя"
REQUIRED = UPPER + LOWER + "№₽"
DECOMPOSITIONS = {
    "Ё": ("Е", "̈"),
    "ё": ("е", "̈"),
    "Й": ("И", "̆"),
    "й": ("и", "̆"),
}
ARTIFACTS = {name: OUTPUT / name for name in SOURCES}
COVERAGE_ATTRS = (
    "Coverage",
    "MarkCoverage",
    "BaseCoverage",
    "Mark1Coverage",
    "Mark2Coverage",
    "LigatureCoverage",
    "ComponentCoverage",
)

assert len(UPPER) == len(LOWER) == 33, "Russian alphabet must have 33 letters per case"
assert len(REQUIRED) == 68, "66 Cyrillic letters plus № and ₽ are required"

_OPEN_FONTS = []


def tearDownModule():
    for font in _OPEN_FONTS:
        font.close()
    _OPEN_FONTS.clear()
    _font.cache_clear()
    _bytecodes.cache_clear()
    _hb_font.cache_clear()


@lru_cache(maxsize=None)
def _font(path):
    font = TTFont(str(path), lazy=True)
    _OPEN_FONTS.append(font)
    return font


@lru_cache(maxsize=None)
def _bytecodes(path):
    """Snapshot raw CFF charstring bytecode before anything draws the glyphs.

    Drawing decompiles a charstring and clears its bytecode, so this keeps its
    own font instance.
    """
    font = TTFont(str(path), lazy=True)
    try:
        charstrings = font["CFF "].cff[0].CharStrings
        return {name: charstrings[name].bytecode for name in font.getGlyphOrder()}
    finally:
        font.close()


@lru_cache(maxsize=None)
def _hb_font(path):
    return hb.Font(hb.Face(Path(path).read_bytes()))


def _path(font, name):
    path = pathops.Path()
    font.getGlyphSet()[name].draw(path.getPen())
    return path


def _shape(path, text):
    font = _hb_font(str(path))
    buffer = hb.Buffer()
    buffer.add_str(text)
    buffer.guess_segment_properties()
    hb.shape(font, buffer)
    return [
        (
            font.get_glyph_name(info.codepoint),
            info.cluster,
            pos.x_advance,
            pos.y_advance,
            pos.x_offset,
            pos.y_offset,
        )
        for info, pos in zip(buffer.glyph_infos, buffer.glyph_positions)
    ]


def _artifact_parts(filename):
    key, style = Path(filename).stem.rsplit("-", 1)
    return key, style


def _pua_codepoints(font):
    return sorted(
        cp
        for cp in font.getBestCmap()
        if 0xE000 <= cp <= 0xF8FF or 0xF0000 <= cp <= 0x10FFFD
    )


def _class_defs(font):
    table = font["GDEF"].table
    glyph_class = getattr(table, "GlyphClassDef", None)
    return dict(getattr(glyph_class, "classDefs", None) or {})


def _gpos_coverage(font):
    coverage = {}
    for lookup in font["GPOS"].table.LookupList.Lookup:
        for subtable in lookup.SubTable:
            for attr in COVERAGE_ATTRS:
                glyphs = getattr(getattr(subtable, attr, None), "glyphs", None)
                if glyphs:
                    coverage.setdefault((lookup.LookupType, attr), set()).update(glyphs)
    return coverage


def _base_anchor(font, base_name, mark_name):
    for lookup in font["GPOS"].table.LookupList.Lookup:
        if lookup.LookupType != 4:  # MarkBasePos
            continue
        for subtable in lookup.SubTable:
            marks = getattr(getattr(subtable, "MarkCoverage", None), "glyphs", [])
            bases = getattr(getattr(subtable, "BaseCoverage", None), "glyphs", [])
            if mark_name not in marks or base_name not in bases:
                continue
            mark_index = marks.index(mark_name)
            mark_class = subtable.MarkArray.MarkRecord[mark_index].Class
            record = subtable.BaseArray.BaseRecord[bases.index(base_name)]
            anchors = getattr(record, "BaseAnchor", None)
            anchor = anchors[mark_class] if anchors and mark_class < len(anchors) else None
            if anchor is not None:
                return anchor.XCoordinate, anchor.YCoordinate
    return None


class ArtifactTestCase(unittest.TestCase):
    """Base for tests that need the build output; skip when it was not built."""

    @classmethod
    def setUpClass(cls):
        cls.found = {name: path for name, path in ARTIFACTS.items() if path.is_file()}
        if not cls.found:
            raise unittest.SkipTest(
                f"no build artifacts in {OUTPUT}; run "
                f"{TOOL / 'build.py'} first"
            )


class SourceTest(unittest.TestCase):
    def test_nine_sources_exist_and_are_cff(self):
        self.assertEqual(len(SOURCES), 9)
        self.assertEqual({style for _, style in map(_artifact_parts, SOURCES)}, set(STYLES))
        for name, path in sorted(SOURCES.items()):
            with self.subTest(source=name):
                self.assertTrue(path.is_file(), f"missing source {path}")
                font = _font(path)
                self.assertIn("CFF ", font.keys())
                self.assertNotIn("glyf", font.keys())
                self.assertEqual(font["head"].unitsPerEm, 1200)

    def test_source_bytes_match_git_head(self):
        try:
            revision = subprocess.run(
                ["git", "-C", str(ROOT), "rev-parse", "--verify", "HEAD"],
                capture_output=True,
            )
        except FileNotFoundError:
            self.skipTest("git is not available")
        if revision.returncode:
            self.skipTest(f"cannot read HEAD: {revision.stderr.decode(errors='replace')}")

        for name, path in sorted(SOURCES.items()):
            with self.subTest(source=name):
                relative = path.relative_to(ROOT).as_posix()
                blob = subprocess.run(
                    ["git", "-C", str(ROOT), "cat-file", "blob", f"HEAD:{relative}"],
                    capture_output=True,
                )
                self.assertEqual(
                    blob.returncode,
                    0,
                    f"{relative} is not tracked at HEAD: "
                    f"{blob.stderr.decode(errors='replace').strip()}",
                )
                actual = hashlib.sha256(path.read_bytes()).hexdigest()
                expected = hashlib.sha256(blob.stdout).hexdigest()
                self.assertEqual(actual, expected, f"{relative} differs from HEAD")


class ArtifactSetTest(unittest.TestCase):
    def test_all_nine_artifacts_are_present(self):
        found = {path.name for path in OUTPUT.glob("*.otf") if path.is_file()}
        self.assertSetEqual(found, set(SOURCES), f"run build.py to generate the nine fonts in {OUTPUT}")


class StructureTest(ArtifactTestCase):
    def test_cff_glyph_order_and_names(self):
        for name, path in sorted(self.found.items()):
            with self.subTest(artifact=name):
                font = _font(path)
                source = _font(SOURCES[name])
                self.assertIn("CFF ", font.keys())
                self.assertNotIn("glyf", font.keys())
                self.assertEqual(font["head"].unitsPerEm, source["head"].unitsPerEm)

                order = font.getGlyphOrder()
                source_order = source.getGlyphOrder()
                self.assertEqual(order[: len(source_order)], source_order)
                self.assertGreater(len(order), len(source_order))

                key, style = _artifact_parts(name)
                self.assertEqual(font["CFF "].cff.fontNames[0], f"{key}-{style}")

    def test_required_coverage_and_new_chars(self):
        for name, path in sorted(self.found.items()):
            with self.subTest(artifact=name):
                font = _font(path)
                source_cmap = _font(SOURCES[name]).getBestCmap()
                cmap = font.getBestCmap()
                for char in REQUIRED:
                    codepoint = ord(char)
                    self.assertIn(codepoint, cmap, f"missing U+{codepoint:04X} {char!r}")
                    self.assertEqual(cmap[codepoint], f"uni{codepoint:04X}")
                    self.assertIn(cmap[codepoint], font.getGlyphOrder())
                added = {chr(cp) for cp in cmap} - {chr(cp) for cp in source_cmap}
                self.assertEqual(added, set(REQUIRED), "unexpected added codepoints")


class OutlineTest(ArtifactTestCase):
    def test_outlines_are_nonempty_bounded_and_wound(self):
        for name, path in sorted(self.found.items()):
            font = _font(path)
            glyphs = font.getGlyphSet()
            bytecodes = _bytecodes(path)
            head = font["head"]
            for char in REQUIRED:
                glyph_name = f"uni{ord(char):04X}"
                with self.subTest(artifact=name, character=char):
                    self.assertTrue(bytecodes[glyph_name])
                    recording = RecordingPen()
                    glyphs[glyph_name].draw(recording)
                    self.assertTrue(recording.value)

                    path_ = _path(font, glyph_name)
                    bounds = path_.bounds
                    self.assertIsNotNone(bounds)
                    x_min, y_min, x_max, y_max = bounds
                    self.assertLess(x_min, x_max)
                    self.assertLess(y_min, y_max)
                    self.assertGreaterEqual(x_min, head.xMin - 1)
                    self.assertGreaterEqual(y_min, head.yMin - 1)
                    self.assertLessEqual(x_max, head.xMax + 1)
                    self.assertLessEqual(y_max, head.yMax + 1)
                    self.assertNotEqual(path_.area, 0, "zero fill area")

                    contours = list(path_.contours)
                    self.assertTrue(contours)
                    for contour in contours:
                        area = abs(contour.area)
                        self.assertGreater(area, 0, "zero-area contour")
                        # A self-intersecting contour changes area when pathops
                        # resolves it; a clean one only differs by numerics.
                        resolved = pathops.simplify(contour)
                        self.assertAlmostEqual(
                            area,
                            abs(resolved.area),
                            delta=max(0.5, area * 1e-3),
                            msg="contour self-intersects or windings are inconsistent",
                        )
                    resolved = pathops.simplify(path_)
                    self.assertEqual(len(list(resolved.contours)), len(contours))
                    self.assertAlmostEqual(path_.area, resolved.area,
                                           delta=max(1, abs(path_.area) * 0.002))

    def test_geometry_matches_the_same_style_in_all_families(self):
        for variant in ("NerdFont", "NerdFontMono"):
            for style in STYLES:
                plain = _font(ARTIFACTS[f"DankMonoCyrillic-{style}.otf"]).getGlyphSet()
                nerd = _font(ARTIFACTS[f"DankMonoCyrillic-{variant}-{style}.otf"]).getGlyphSet()
                for char in REQUIRED:
                    name = f"uni{ord(char):04X}"
                    with self.subTest(variant=variant, style=style, character=char):
                        expected = RecordingPen()
                        actual = RecordingPen()
                        plain[name].draw(expected)
                        nerd[name].draw(actual)
                        self.assertEqual(expected.value, actual.value)


class MetricsTest(ArtifactTestCase):
    def test_required_advances_are_fixed(self):
        for name, path in sorted(self.found.items()):
            font = _font(path)
            for char in REQUIRED:
                glyph_name = f"uni{ord(char):04X}"
                with self.subTest(artifact=name, character=char):
                    advance, left_side_bearing = font["hmtx"][glyph_name]
                    self.assertEqual(advance, CELL_WIDTH, "advance must match the cell width")
                    bounds = _path(font, glyph_name).bounds
                    self.assertEqual(left_side_bearing, floor(bounds[0]))

    def test_vertical_metrics_are_preserved(self):
        keys = ("ascent", "descent", "lineGap")
        os2_keys = (
            "sTypoAscender",
            "sTypoDescender",
            "sTypoLineGap",
            "usWinAscent",
            "usWinDescent",
            "xAvgCharWidth",
        )
        for name, path in sorted(self.found.items()):
            with self.subTest(artifact=name):
                font = _font(path)
                source = _font(SOURCES[name])
                for key in keys:
                    self.assertEqual(getattr(font["hhea"], key), getattr(source["hhea"], key))
                for key in os2_keys:
                    self.assertEqual(getattr(font["OS/2"], key), getattr(source["OS/2"], key))


class PreservationTest(ArtifactTestCase):
    def test_existing_glyph_bytecode_is_unchanged(self):
        for name, path in sorted(self.found.items()):
            with self.subTest(artifact=name):
                actual = _bytecodes(path)
                expected = _bytecodes(SOURCES[name])
                for glyph_name in _font(SOURCES[name]).getGlyphOrder():
                    self.assertEqual(
                        actual[glyph_name],
                        expected[glyph_name],
                        f"outline bytecode changed for {glyph_name}",
                    )

    def test_existing_metrics_mappings_and_pua_are_unchanged(self):
        for name, path in sorted(self.found.items()):
            with self.subTest(artifact=name):
                font = _font(path)
                source = _font(SOURCES[name])
                source_cmap = source.getBestCmap()
                cmap = font.getBestCmap()

                for codepoint, glyph_name in source_cmap.items():
                    self.assertEqual(cmap.get(codepoint), glyph_name,
                                     f"mapping changed for U+{codepoint:04X}")
                pua = _pua_codepoints(source)
                self.assertTrue(pua, "source should contain private-use glyphs")
                for codepoint in pua:
                    self.assertEqual(cmap.get(codepoint), source_cmap[codepoint],
                                     f"PUA mapping changed for U+{codepoint:04X}")

                for glyph_name in source.getGlyphOrder():
                    self.assertEqual(font["hmtx"][glyph_name],
                                     source["hmtx"][glyph_name],
                                     f"metrics changed for {glyph_name}")

                actual_classes = _class_defs(font)
                for glyph_name, glyph_class in _class_defs(source).items():
                    self.assertEqual(actual_classes.get(glyph_name), glyph_class,
                                     f"GDEF class changed for {glyph_name}")

    def test_gsub_is_byte_identical(self):
        for name, path in sorted(self.found.items()):
            with self.subTest(artifact=name):
                font = _font(path)
                source = _font(SOURCES[name])
                self.assertEqual(bytes(font.reader["GSUB"]),
                                 bytes(source.reader["GSUB"]),
                                 "GSUB must stay byte-identical")

    def test_gpos_old_lookups_and_features_are_preserved(self):
        for name, path in sorted(self.found.items()):
            with self.subTest(artifact=name):
                font = _font(path)
                source = _font(SOURCES[name])
                expected = _gpos_coverage(source)
                actual = _gpos_coverage(font)
                for key, glyphs in expected.items():
                    self.assertIn(key, actual, f"GPOS lookup coverage type lost: {key}")
                    missing = glyphs - actual[key]
                    self.assertEqual(missing, set(),
                                     f"old GPOS coverage lost for {key}: {sorted(missing)[:8]}")
                expected_tags = {r.FeatureTag for r in source["GPOS"].table.FeatureList.FeatureRecord}
                actual_tags = {r.FeatureTag for r in font["GPOS"].table.FeatureList.FeatureRecord}
                self.assertLessEqual(expected_tags, actual_tags)

    def test_existing_text_shapes_unchanged(self):
        for name, path in sorted(self.found.items()):
            with self.subTest(artifact=name):
                source = _font(SOURCES[name])
                pua = "".join(chr(cp) for cp in _pua_codepoints(source)[:3])
                corpus = [
                    "Dank Mono 0123456789",
                    "=> != === -> =>> <=>",
                    "www.example.com/font?s=1",
                    "Ä q̈ Ó",
                    pua,
                ]
                for text in corpus:
                    with self.subTest(text=text):
                        self.assertEqual(_shape(path, text), _shape(SOURCES[name], text))


class NameTest(ArtifactTestCase):
    def test_names_are_distinct_and_descriptive(self):
        source_families = {_font(p)["name"].getDebugName(1) for p in SOURCES.values()}
        families = set()
        full_names = set()
        postscript_names = set()
        unique_ids = set()

        for name, path in sorted(self.found.items()):
            with self.subTest(artifact=name):
                font = _font(path)
                key, style = _artifact_parts(name)
                family = FAMILIES[key][0]
                expected = {
                    1: family,
                    2: style,
                    4: f"{family} {style}",
                    6: f"{key}-{style}",
                    16: family,
                    17: style,
                }
                for name_id, value in expected.items():
                    values = {
                        record.toUnicode()
                        for record in font["name"].names
                        if record.nameID == name_id
                    }
                    self.assertEqual(values, {value}, f"name ID {name_id} mismatch")

                unique_id = font["name"].getDebugName(3)
                self.assertTrue(unique_id.startswith(f"{key}-{style};"),
                                f"unique ID is not based on the PostScript name: {unique_id!r}")
                notice = font["name"].getDebugName(13) or ""
                self.assertIn(PRIVATE_NOTICE, notice, "name ID 13 must carry the notice")
                self.assertNotIn(family, source_families, "output family reuses a source name")

                families.add(family)
                full_names.add(f"{family} {style}")
                postscript_names.add(f"{key}-{style}")
                unique_ids.add(unique_id)

        count = len(self.found)
        self.assertEqual(len(full_names), count)
        self.assertEqual(len(postscript_names), count)
        self.assertEqual(len(unique_ids), count)
        self.assertEqual(len(families), 3)


class MarkAttachmentTest(ArtifactTestCase):
    def test_combining_marks_are_mark_classified(self):
        for name, path in sorted(self.found.items()):
            with self.subTest(artifact=name):
                font = _font(path)
                cmap = font.getBestCmap()
                classes = _class_defs(font)
                for codepoint in (0x0306, 0x0308):
                    glyph_name = cmap.get(codepoint)
                    self.assertIsNotNone(glyph_name, f"missing U+{codepoint:04X}")
                    self.assertEqual(classes.get(glyph_name), 3,
                                     f"{glyph_name} must be a GDEF mark")

    def test_canonical_decompositions_compose_to_precomposed(self):
        for name, path in sorted(self.found.items()):
            font = _font(path)
            cmap = font.getBestCmap()
            for precomposed, (base, mark) in DECOMPOSITIONS.items():
                with self.subTest(artifact=name, character=precomposed):
                    self.assertEqual(unicodedata.normalize("NFD", precomposed), base + mark)
                    pre_glyph = cmap[ord(precomposed)]
                    composed = _shape(path, precomposed)
                    decomposed = _shape(path, base + mark)
                    self.assertEqual(decomposed, composed,
                                     "HarfBuzz must compose the canonical decomposition")
                    self.assertEqual([item[0] for item in composed], [pre_glyph])
                    self.assertEqual(composed[0][2], CELL_WIDTH)

    def test_marks_attach_to_cyrillic_roots(self):
        # Acute and grave have no precomposed Cyrillic glyph here, so they stay
        # separate glyphs and prove the GPOS anchors.
        pairs = (
            ("Е", "́"),
            ("е", "̀"),
            ("И", "́"),
            ("и", "̀"),
            ("А", "́"),
            ("Ж", "̀"),
        )
        for name, path in sorted(self.found.items()):
            font = _font(path)
            cmap = font.getBestCmap()
            for base, mark in pairs:
                with self.subTest(artifact=name, pair=base + mark):
                    base_glyph = cmap[ord(base)]
                    mark_glyph = cmap[ord(mark)]
                    shaped = _shape(path, base + mark)
                    self.assertEqual([item[0] for item in shaped],
                                     [base_glyph, mark_glyph],
                                     "mark must stay a separate attached glyph")
                    self.assertEqual(shaped[0][2], CELL_WIDTH)
                    self.assertEqual(shaped[1][2], 0,
                                     "combining mark must not advance the pen")
                    self.assertNotEqual((shaped[1][4], shaped[1][5]), (0, 0),
                                        "mark was not attached to its base")

                    anchor = _base_anchor(font, base_glyph, mark_glyph)
                    self.assertIsNotNone(
                        anchor,
                        f"no MarkBasePos anchor {base_glyph} + {mark_glyph}",
                    )
                    self.assertGreater(anchor[1], 0, "mark anchor must sit above the base")


class RenderingTest(ArtifactTestCase):
    def test_pillow_renders_every_required_glyph(self):
        for name, path in sorted(self.found.items()):
            font = ImageFont.truetype(str(path), 64)
            for char in REQUIRED:
                with self.subTest(artifact=name, character=char):
                    self.assertIsNotNone(font.getmask(char).getbbox(),
                                         f"Pillow rendered nothing for {char!r}")
                    left, top, right, bottom = font.getbbox(char)
                    self.assertLess(left, right)
                    self.assertLess(top, bottom)

            phrase = "Ёжик №₽ Йод"
            image = Image.new("L", (1400, 240), 0)
            ImageDraw.Draw(image).text((40, 180), phrase, font=font, fill=255)
            self.assertIsNotNone(image.getbbox(), f"Pillow rendered no ink for {phrase!r}")
            self.assertGreater(image.histogram()[255], 0)


class ShapingTest(ArtifactTestCase):
    def test_required_characters_shape_without_notdef(self):
        for name, path in sorted(self.found.items()):
            font = _font(path)
            cmap = font.getBestCmap()
            for char in REQUIRED:
                with self.subTest(artifact=name, character=char):
                    shaped = _shape(path, char)
                    self.assertEqual([item[0] for item in shaped], [cmap[ord(char)]])
                    self.assertNotIn(".notdef", [item[0] for item in shaped])
                    self.assertEqual(shaped[0][2], CELL_WIDTH)

            phrase = "Ёжик №₽"
            shaped = _shape(path, phrase)
            self.assertNotIn(".notdef", [item[0] for item in shaped])
            self.assertTrue(all(item[2] >= 0 for item in shaped))


if __name__ == "__main__":
    unittest.main()
