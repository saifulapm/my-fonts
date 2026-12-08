from functools import lru_cache
from pathlib import Path
from math import ceil

import freetype
from PIL import Image
import uharfbuzz as hb

from build import OUTPUT, SOURCES


BASE = Path(__file__).resolve().parent
SIZES = (12, 14, 16, 18, 24, 32, 48, 96)
ALPHABETS = (
    "ABCDEFGHIJKLM NOPQRSTUVWXYZ",
    "abcdefghijklm nopqrstuvwxyz",
    "АБВГДЕЁЖЗИЙКЛМНОП РСТУФХЦЧШЩЪЫЬЭЮЯ",
    "абвгдеёжзийклмноп рстуфхцчшщъыьэюя",
)
CONTROL = (
    "Съешь ещё этих мягких французских булок, да выпей чаю.",
    "Широкая электрификация южных губерний даст мощный толчок подъёму сельского хозяйства.",
    "АВЕКМНОРСТХ / ABEKMHOPCTX",
    "аесорху / aecopxy",
    "Бб Дд Жж Лл Фф Цц Чч Щщ Ъъ Ыы Ээ Юю Яя",
    "Ёж, Йод, ещё, край / Е\u0308ж, И\u0306од, еще\u0308, краи\u0306",
    "за́мок / замо́к  № 42  1 200 ₽",
    "шщц  ЮюОо  жж xx  шщц mw  gд  где  дл",
)
CODE = (
    "def allocate(цена: int) -> bool:",
    '    """Проверяет доступный остаток."""',
    "    return цена <= budget  # Сумма в рублях",
    "",
    "items = Item.objects.filter(название__icontains='щётка')",
    '@app.get("/items/{id}")  # Получить запись',
    'payload = {"город": "Тула", "к оплате": "500 ₽"}',
    "$ python manage.py check → Проверка завершена",
    "a != b   a == b   x -> y   a <= b   x => y",
)
GROUPS = (
    ("Бб", "Дд", "Жж", "Лл", "Фф"),
    ("Цц", "Чч", "Щщ", "Ъъ", "Ыы"),
    ("Ээ", "Юю", "Яя", "№", "₽"),
    ("бв", "гд", "жз", "ий", "кл", "пт"),
    ("цч", "шщ", "ъы", "ью", "яф"),
)
ICONS = "\ue0b0 \ue0b2 \ue5ff \uf013 \uf120 \U000f04ae / Сборка завершена"


@lru_cache(maxsize=3)
def faces(path):
    return hb.Font(hb.Face(path.read_bytes())), freetype.Face(str(path))


def shape(font, line):
    if not line:
        return []
    buffer = hb.Buffer()
    buffer.add_str(line)
    buffer.guess_segment_properties()
    hb.shape(font, buffer)
    return list(zip(buffer.glyph_infos, buffer.glyph_positions))


def render(path, size, lines, dark=False, width=None):
    font, face = faces(path)
    face.set_pixel_sizes(0, size)
    font.scale = size * 64, size * 64
    runs = [shape(font, line) for line in lines]
    ink, background = ("#e5e9f4", "#171a21") if dark else ("#151923", "#fbfbfc")
    row_height = ceil(size * 1.29)
    pad = max(15, ceil(size * .31))
    width = width or ceil(max(sum(pos.x_advance for _, pos in run) for run in runs) / 64) + 2 * pad
    im = Image.new("RGB", (width, row_height * len(lines) + 2 * pad), background)
    matrix = freetype.Matrix(65536, 0, 0, 65536)
    for row, run in enumerate(runs):
        baseline = pad + ceil(size * .94) + row * row_height
        cursor = pad * 64
        for glyph, position in run:
            if glyph.codepoint == 0:
                raise ValueError(f"{path.name} lacks a glyph for {lines[row]!r} at index {glyph.cluster}")
            x, subpixel = divmod(cursor + position.x_offset, 64)
            face.set_transform(matrix, freetype.Vector(subpixel, position.y_offset))
            face.load_glyph(glyph.codepoint, freetype.FT_LOAD_RENDER)
            slot = face.glyph
            bitmap = slot.bitmap
            if bitmap.width and bitmap.rows:
                mask = Image.frombytes("L", (bitmap.width, bitmap.rows), bytes(bitmap.buffer),
                                       "raw", "L", abs(bitmap.pitch), 1 if bitmap.pitch > 0 else -1)
                im.paste(ink, (x + slot.bitmap_left, baseline - slot.bitmap_top), mask)
            cursor += position.x_advance
    return im


def main():
    directory = BASE / "previews"
    directory.mkdir(exist_ok=True)
    for filename, source in SOURCES.items():
        font_path = OUTPUT / filename
        face = font_path.stem
        nerd = "NerdFont" in face
        for dark in (False, True):
            theme = "dark" if dark else "light"
            lines = ALPHABETS + CONTROL + CODE + ((ICONS,) if nerd else ())
            for size in SIZES:
                sections = [lines] if size < 48 else [ALPHABETS, CONTROL, CODE + ((ICONS,) if nerd else ())]
                for i, section in enumerate(sections):
                    render(font_path, size, section, dark).save(directory / f"{face}-{theme}-{size}-{i + 1}.png")
        if not nerd:
            original = render(source, 48, ALPHABETS[:2] + ("AVEMHOP / aecopyx",), width=1020)
            expanded = render(font_path, 48, ALPHABETS[2:] + ("АВЕМНОР / аесорух",), width=1020)
            groups = render(font_path, 96, tuple(" ".join(group) for group in GROUPS), width=1020)
            comparison = Image.new("RGB", (1020, original.height + expanded.height + groups.height), "#fbfbfc")
            comparison.paste(original, (0, 0))
            comparison.paste(expanded, (0, original.height))
            comparison.paste(groups, (0, original.height + expanded.height))
            comparison.save(directory / f"{face}-comparison.png")


if __name__ == "__main__":
    main()
