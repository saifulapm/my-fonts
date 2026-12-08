from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.recordingPen import RecordingPen
from fontTools.pens.roundingPen import RoundingPen
from fontTools.svgLib.path import parse_path
import pathops


DIRECT = dict(zip("АВЕКМНОРСТХаесорух", "ABEKMHOPCTXaecopyx"))
ITALIC_DIRECT = dict(zip("ипт", "unm"))


def svg(data):
    path = pathops.Path()
    parse_path(data, path.getPen())
    return path


def polygon(*points):
    path = pathops.Path()
    pen = path.getPen()
    pen.moveTo(points[0])
    for point in points[1:]:
        pen.lineTo(point)
    pen.closePath()
    return path


def rect(left, bottom, right, top):
    return polygon((left, bottom), (right, bottom), (right, top), (left, top))


def union(*paths):
    result = paths[0]
    for path in paths[1:]:
        result = pathops.op(result, path, pathops.PathOp.UNION)
    return result


def bounds(path):
    pen = BoundsPen(None)
    path.draw(pen)
    return pen.bounds


class Design:
    def __init__(self, font, style):
        self.cmap = font.getBestCmap()
        self.glyphs = font.getGlyphSet()
        self.bold = style == "Bold"
        self.italic = style == "Italic"
        self.stem = 98 if self.bold else 85
        self.bar = 83 if self.bold else 72
        self.round = 107 if self.bold else 96

    def source(self, char):
        path = pathops.Path()
        self.glyphs[self.cmap[ord(char)]].draw(path.getPen())
        return path

    def upright_source(self, char):
        path = self.source(char)
        if self.italic:
            path = path.transform(skewX=-0.185, translateX=72)
        return path

    def fit(self, char, left, bottom, right, top, mirror=False):
        path = self.upright_source(char)
        x0, y0, x1, y1 = bounds(path)
        sx = (right - left) / (x1 - x0)
        sy = (top - bottom) / (y1 - y0)
        if mirror:
            sx = -sx
            left = right
        return path.transform(scaleX=sx, scaleY=sy, translateX=left - sx * x0,
                              translateY=bottom - sy * y0)

    def slant(self, path, height):
        return path.transform(skewX=0.185, translateX=-0.185 * height / 2)

    def stem_path(self, x, height, bottom=0, thickness=None):
        width = self.stem if thickness is None else thickness
        right = x + width
        depth = min(58, height - bottom)
        flare = 8 if self.bold else 6
        return svg(f"M{x} {bottom} H{right + flare} C{right} {bottom + 20} "
                   f"{right} {bottom + 39} {right} {bottom + depth} V{height} H{x} Z")

    def bowl(self, left, right, bottom, top, stem=False, reverse=False):
        mid = (top + bottom) / 2
        span = right - left
        shoulder = left + span * 0.53
        edge = right - self.round
        upper = top - self.bar
        lower = bottom + self.bar
        counter = left + (self.stem if stem else max(50, self.stem * 0.72))
        path = svg(
            f"M{left} {bottom} H{shoulder} C{right - 55} {bottom} {right} {mid - 112} {right} {mid} "
            f"C{right} {mid + 115} {right - 61} {top} {shoulder} {top} H{left} Z "
            f"M{counter} {lower} V{upper} H{shoulder - 6} C{edge - 48} {upper} {edge} {mid + 68} "
            f"{edge} {mid} C{edge} {mid - 77} {edge - 54} {lower} {shoulder - 4} {lower} Z"
        )
        return path.transform(scaleX=-1, translateX=left + right) if reverse else path

    def roof(self, h):
        return union(self.stem_path(88, h), self.stem_path(489, h),
                     rect(88, h - self.bar, 489 + self.stem, h))

    def ledge(self, h, deck):
        left = 60
        right = 599
        foot = self.stem - 12
        depth = -118 if h == 780 else -108
        return union(deck, rect(left, 0, right, self.bar),
                     rect(left, depth, left + foot, self.bar),
                     rect(right - foot, depth, right, self.bar))

    def leg(self, h):
        top_left = 252 if h == 780 else 236
        right = 493
        w = self.stem
        return svg(
            f"M66 -5 L66 {self.bar - 6} C122 {self.bar - 6} 147 {self.bar + 9} 166 {self.bar + 86} "
            f"C{top_left - 22} {h * .53} {top_left - 8} {h * .81} {top_left} {h} H{right + w} "
            f"V0 H{right} V{h - self.bar} H{top_left + w - 9} "
            f"C{top_left + w - 22} {h * .54} 249 214 223 122 C198 34 143 -5 66 -5 Z"
        )

    def diagonal_stems(self, h):
        return union(self.stem_path(91, h), self.stem_path(488, h),
                     polygon((135, 98), (488, h), (562, h), (163, 0), (111, 0)))

    def cross(self, h):
        center = 330
        thin = self.stem - (23 if h == 570 else 19)
        waist = thin - (14 if self.bold else 8)
        return union(rect(center - waist / 2, 0, center + waist / 2, h),
                     polygon((52, h), (52 + thin + 16, h), (358, h * 0.52),
                             (318, h * .465)),
                     polygon((608, h), (608 - thin - 16, h), (303, h * 0.52),
                             (342, h * .465)),
                     polygon((40, 0), (40 + thin + 28, 0), (359, h * .482), (316, h * .527)),
                     polygon((619, 0), (619 - thin - 28, 0), (302, h * .482), (344, h * .527)))

    def phi(self, h):
        is_cap = h == 780
        bottom, top = (79, h - 79) if is_cap else (-14, 586)
        edge = (46 if is_cap else 39) - (8 if self.bold else 0)
        oval = self.fit("O" if is_cap else "o", edge, bottom, 660 - edge, top)
        low, high = (0, h) if is_cap else (-205, 808 if self.bold else 786)
        width = self.stem - (8 if self.bold else 4)
        return union(oval, self.stem_path(330 - width / 2, high, low, width))

    def three_stems(self, h):
        width = self.stem - (15 if self.bold else 8)
        base = self.bar - (6 if self.bold else 0)
        return union(*(self.stem_path(x, h, thickness=width) for x in (62, 330 - width / 2, 598 - width)),
                     rect(62, 0, 598, base))

    def tail(self, x, bottom=-124, top=None):
        top = self.bar if top is None else top
        width = self.stem - 5
        return polygon((x, top), (x + width, top), (x + width - 13, bottom),
                       (x + 5, bottom))

    def soft(self, h, left=96, right=574):
        top = 407 if h == 780 else 337
        return union(self.bowl(left, right, 0, top, stem=True), self.stem_path(left, h))

    def hard(self, h):
        return union(self.soft(h, 169, 598), rect(47, h - self.bar, 169 + self.stem, h))

    def yeru(self, h):
        return union(self.soft(h, 71, 417), self.stem_path(509, h))

    def reversed_e(self, h):
        eye = self.fit("C" if h == 780 else "c", 77, -15, 583, h + 16, mirror=True)
        mid = 358 if h == 780 else 265
        return union(eye, rect(186, mid, 555, mid + self.bar - (6 if self.bold else 0)))

    def yu(self, h):
        left = 73
        mid = 342 if h == 780 else 255
        return union(self.stem_path(left, h),
                     rect(left + self.stem - 5, mid + 3, 244, mid + self.bar - 3),
                     self.fit("O" if h == 780 else "o", 199, -15, 618, h + 16))

    def ya(self, h):
        mid = 371 if h == 780 else 256
        left, right = 87, 572
        bowl = self.bowl(left, right, mid, h, stem=True, reverse=True)
        return union(bowl, self.stem_path(right - self.stem, h),
                     polygon((60, 0), (60 + self.stem + 28, 0), (389, mid + 44), (302, mid + 51)))

    def che(self, h):
        left, right = 83, 498
        low = 289 if h == 780 else 179
        upper = low + self.bar
        w = self.stem
        section = svg(
            f"M{left} {h} V{low + 160} C{left} {low + 53} 160 {low} 303 {low} "
            f"C388 {low} 451 {low + 10} 516 {low + 28} L516 {upper + 27} "
            f"C444 {upper + 8} 377 {upper} 308 {upper} C220 {upper} {left + w} {upper + 30} "
            f"{left + w} {low + 152} V{h} Z"
        )
        return union(section, self.stem_path(right, h))

    def be(self):
        body = self.fit("o", 78, -15, 585, 570)
        w = self.stem
        if self.italic:
            shoulder = svg(f"M83 272 C76 536 161 695 336 718 C438 732 504 758 542 815 "
                           f"L594 780 C548 692 468 657 360 647 C240 635 184 558 "
                           f"{92 + w} 298 Z")
        else:
            shoulder = svg(f"M78 276 C78 560 154 702 331 731 C438 748 493 756 534 812 "
                           f"L595 769 C550 687 470 668 351 650 C224 631 175 547 "
                           f"{78 + w} 302 Z")
        return union(body, shoulder)

    def capital(self):
        h = 780
        w = self.stem
        return {
            "Б": union(self.bowl(95, 578, 0, 426, stem=True), self.stem_path(95, h),
                       rect(95, h - self.bar, 545, h)),
            "Г": union(self.stem_path(103, h), rect(103, h - self.bar, 574, h)),
            "Д": self.ledge(h, self.leg(h)),
            "Ж": self.cross(h),
            "З": self.fit("3", 79, -15, 578, 796),
            "И": self.diagonal_stems(h),
            "Л": self.leg(h),
            "П": self.roof(h),
            "У": union(polygon((64, h), (164, h), (371, 325), (320, 220)),
                       svg(f"M550 780 H{550 + w} L395 202 C327 46 250 -15 146 -15 "
                           f"C110 -15 83 -7 61 5 L91 {self.bar} C108 {self.bar - 8} 127 {self.bar - 10} 150 {self.bar - 10} "
                           f"C224 {self.bar - 10} 269 119 311 211 Z")),
            "Ф": self.phi(h),
            "Ц": union(self.stem_path(77, h), self.stem_path(486, h), rect(77, 0, 575, self.bar),
                       self.tail(518)),
            "Ч": self.che(h),
            "Ш": self.three_stems(h),
            "Щ": union(self.three_stems(h), self.tail(521, -124, self.bar - 6 if self.bold else self.bar)),
            "Ъ": self.hard(h),
            "Ы": self.yeru(h),
            "Ь": self.soft(h),
            "Э": self.reversed_e(h),
            "Ю": self.yu(h),
            "Я": self.ya(h),
        }

    def lower(self):
        h = 570
        w = self.stem
        return {
            "б": self.be(),
            "в": union(self.bowl(95, 562, 0, 320, stem=True),
                       self.bowl(95, 534, 268, h, stem=True)),
            "г": union(self.stem_path(106, h), rect(106, h - self.bar, 547, h)),
            "д": self.ledge(h, self.leg(h)),
            "ж": self.cross(h),
            "з": self.small_ze(),
            "и": self.diagonal_stems(h),
            "к": self.lower_ka(),
            "л": self.leg(h),
            "м": union(self.stem_path(79, h), self.stem_path(581 - w, h),
                       polygon((96, h), (164, h), (366, 253), (331, 163), (297, 163)),
                       polygon((564, h), (496, h), (294, 253), (329, 163), (363, 163))),
            "н": union(self.stem_path(93, h), self.stem_path(486, h),
                       rect(112, 258, 530, 258 + self.bar)),
            "п": self.roof(h),
            "т": union(rect(75, h - self.bar, 585, h), self.stem_path(330 - w / 2, h)),
            "ф": self.phi(h),
            "ц": union(self.stem_path(90, h), self.stem_path(479, h), rect(90, 0, 567, self.bar),
                       self.tail(517, -124)),
            "ч": self.che(h),
            "ш": self.three_stems(h),
            "щ": union(self.three_stems(h), self.tail(521, -113, self.bar - 6 if self.bold else self.bar)),
            "ъ": self.hard(h),
            "ы": self.yeru(h),
            "ь": self.soft(h),
            "э": self.reversed_e(h),
            "ю": self.yu(h),
            "я": self.ya(h),
        }

    def lower_ka(self):
        x = 113
        return union(self.stem_path(x, 570),
                     polygon((172, 245), (475, 570), (593, 570), (215, 187)),
                     polygon((191, 274), (252, 320), (618, 0), (500, 0)))

    def small_ze(self):
        w = self.round
        bar = self.bar
        return svg(
            f"M159 449 C186 624 532 639 546 455 C554 374 514 317 457 295 "
            f"C532 265 563 214 563 150 C563 42 478 -15 324 -15 "
            f"C211 -15 138 24 95 106 L{95 + bar} 144 C209 82 245 {bar - 15} 326 {bar - 15} "
            f"C420 {bar - 15} {563 - w} 89 {563 - w} 156 C{563 - w} 225 408 258 303 258 H241 V{258 + bar} "
            f"H302 C397 {258 + bar} {546 - w} 370 {546 - w} 437 "
            f"C{546 - w} 537 253 532 221 413 Z"
        )

    def italic_lower(self, roman):
        roman["г"] = svg(
            "M114 445 C168 541 251 585 361 585 C468 585 527 535 527 458 "
            "C527 373 463 337 361 287 L280 247 C215 215 177 185 177 136 "
            "C177 88 216 59 288 59 C377 59 440 101 495 164 L548 125 "
            "C487 36 400 -15 282 -15 C166 -15 88 41 88 132 C88 227 165 278 257 325 "
            "L345 369 C411 401 441 425 441 463 C441 498 411 513 353 513 "
            "C282 513 220 475 171 411 Z")
        roman["в"] = svg(
            "M113 192 C113 333 143 601 247 724 C290 775 348 800 404 791 "
            "C473 780 495 730 482 672 C463 581 379 512 258 454 "
            "C416 511 525 451 540 338 C566 152 462 -15 299 -15 "
            "C181 -15 113 65 113 192 Z "
            "M212 505 C331 570 397 631 405 691 C410 720 394 730 373 730 "
            "C306 730 237 628 212 505 Z "
            "M195 196 C195 108 231 63 298 63 C404 63 474 193 456 320 "
            "C446 392 401 417 341 401 C276 386 232 353 205 323 C198 276 195 227 195 196 Z")
        roman["д"] = union(
            self.fit("o", 74, -15, 585, 570),
            svg("M252 742 C290 776 336 793 385 790 C529 780 595 641 592 472 "
                "C592 390 579 312 555 239 L478 266 C494 339 506 419 506 494 "
                "C506 631 460 712 380 716 C346 718 314 708 282 683 Z"),
        )
        roman["ж"] = self.italic_zhe()
        roman["л"] = svg(
            "M53 19 C112 32 149 92 186 177 L333 570 H423 L552 116 "
            "C563 75 577 58 599 58 C612 58 623 62 638 68 L647 25 "
            "C617 2 585 -15 553 -15 C514 -15 494 11 479 62 L366 454 "
            "L259 172 C209 48 154 -12 66 -15 Z")
        roman["ъ"] = union(self.cursive_soft(174, 600),
                           svg("M71 504 L78 570 H256 L249 497 Z"))
        roman["ь"] = self.cursive_soft(108, 576)
        roman["ы"] = union(self.cursive_soft(68, 410), self.exit_stem(487))
        roman["я"] = self.cursive_ya()
        roman["ю"] = union(self.exit_stem(80), rect(125, 268, 236, 334),
                           self.fit("o", 195, -15, 617, 586))
        roman["ч"] = self.italic_che()
        result = {char: self.slant(path, 570) for char, path in roman.items()}
        result["б"] = self.slant(roman["б"], 600)
        result["к"] = self.italic_ka()
        lower_u = self.source("u")
        result["ц"] = self.italic_tail(lower_u)
        sha = self.slant(self.italic_sha(), 570)
        result["ш"] = sha
        result["щ"] = self.italic_tail(sha)
        return result

    def exit_stem(self, x):
        return svg(
            f"M{x} 570 H{x + 85} L{x + 66} 132 C{x + 63} 81 {x + 75} 59 {x + 98} 59 "
            f"C{x + 118} 59 {x + 137} 67 {x + 153} 76 L{x + 161} 37 "
            f"C{x + 127} 5 {x + 94} -15 {x + 63} -15 C{x + 11} -15 {x - 11} 28 {x - 8} 102 Z")

    def cursive_soft(self, left, right):
        stretch = (right - left) / 455
        path = svg(
            "M-2 570 H88 C80 515 76 418 72 350 C160 403 250 421 318 404 "
            "C405 384 451 316 452 225 C455 100 380 6 256 -10 "
            "C111 -28 0 42 -6 166 C-10 262 -5 436 -2 570 Z "
            "M75 186 C74 97 142 59 226 64 C317 68 370 126 372 215 "
            "C374 288 340 333 277 337 C207 340 130 311 76 275 Z")
        return path.transform(scaleX=stretch, translateX=left)

    def cursive_ya(self):
        return union(
            svg("M162 414 C170 511 255 586 385 586 C444 586 504 570 551 535 "
                "L534 472 C477 502 433 514 384 514 C301 514 248 474 247 415 "
                "C246 356 291 333 374 333 H515 V256 H353 C222 256 154 313 162 414 Z"),
            self.exit_stem(480),
            svg("M358 274 C287 209 251 119 190 44 C153 0 110 -16 54 -13 L44 56 "
                "C82 57 105 65 135 100 C193 171 227 239 294 289 Z"))

    def italic_che(self):
        return union(self.exit_stem(487),
                     svg("M104 570 H191 L188 410 C188 313 235 273 335 273 "
                         "C393 273 440 288 497 319 L497 239 C438 211 385 195 324 195 "
                         "C191 195 102 262 103 401 Z"))

    def italic_zhe(self):
        wing = svg(
            "M92 569 C168 573 203 528 224 450 L247 366 "
            "C258 327 279 309 326 307 H349 V250 H326 "
            "C278 247 249 217 230 172 L199 99 "
            "C169 28 116 -9 48 -12 L46 54 "
            "C90 60 115 83 137 135 L165 201 C181 239 199 265 228 280 "
            "C203 293 187 320 178 351 L155 429 C140 481 121 505 86 506 Z"
        )
        return union(rect(297, 0, 363, 570), wing, wing.transform(scaleX=-1, translateX=660))

    def italic_ka(self):
        arm = svg(
            "M184 315 C291 310 344 398 405 481 C452 542 506 583 574 578 "
            "L568 509 C522 505 492 479 460 432 C383 322 322 254 180 245 Z"
        )
        leg = svg(
            "M186 314 C309 332 391 273 431 184 L465 108 C490 60 514 52 558 78 "
            "L576 36 C503 -19 451 -30 407 34 C370 87 365 149 319 207 "
            "C288 243 245 253 177 249 Z"
        )
        return self.slant(union(self.stem_path(112, 570), arm, leg), 570)

    def italic_sha(self):
        return svg(
            "M59 570 H142 L135 214 C133 116 156 59 213 59 C250 59 274 82 291 127 "
            "L301 570 H383 L374 218 C371 117 397 58 450 58 C481 58 513 81 531 125 "
            "L541 570 H624 L610 75 C609 60 615 55 626 60 L632 21 "
            "C611 0 593 -14 566 -14 C537 -14 524 9 524 49 "
            "C501 11 467 -15 421 -15 C355 -15 317 15 298 64 "
            "C272 17 232 -15 186 -15 C94 -15 51 66 53 187 Z")

    def italic_tail(self, base):
        bottom = pathops.op(base, rect(-80, -20, 740, 56), pathops.PathOp.INTERSECTION)
        x = bounds(bottom)[2]
        return union(base, svg(f"M{x - 47} 63 C{x + 4} 53 {x + 38} 24 {x + 28} -24 "
                               f"C{x + 22} -68 {x + 1} -114 {x - 37} -142 "
                               f"L{x - 81} -119 C{x - 58} -87 {x - 45} -53 {x - 42} -24 "
                               f"C{x - 40} 3 {x - 53} 11 {x - 67} 19 Z"))

    def accent(self, base, char, is_cap):
        mark = self.source(char)
        x0, y0, x1, _ = bounds(mark)
        b0, _, b1, _ = bounds(base)
        center = (b0 + b1) / 2 + (54 if self.italic and is_cap else 50 if self.italic else 0)
        scale = .94 if is_cap else .89
        bottom = 635 if self.bold else 638
        if is_cap:
            bottom = (832 if self.bold else 838) if char == "\u0308" else (827 if self.bold else 830)
        return union(base, mark.transform(scaleX=scale, scaleY=scale, translateX=center - (x0 + x1) * scale / 2,
                                          translateY=bottom - y0 * scale))

    def symbols(self):
        numeral_stem = self.stem - 25
        numero = union(
            rect(48, 30, 48 + numeral_stem, 750),
            rect(342 - numeral_stem, 30, 342, 750),
            polygon((51, 750), (124, 750), (338, 30), (268, 30)),
            self.fit("o", 359, 398, 624, 755),
            rect(375, 245, 609, 245 + self.bar - 9),
        )
        rouble = union(self.upright_source("P"), rect(73, 142, 480, 142 + self.bar),
                       rect(73, 306, 439, 306 + self.bar))
        if self.italic:
            numero = self.slant(numero, 780)
            rouble = self.slant(rouble, 780)
        return {"№": numero, "₽": rouble}


def outlines(font, style):
    design = Design(font, style)
    capitals = design.capital()
    lower = design.lower()
    if design.italic:
        capitals = {char: design.slant(path, 780) for char, path in capitals.items()}
        lower = design.italic_lower(lower)
    paths = capitals | lower | design.symbols()
    direct = DIRECT | (ITALIC_DIRECT if design.italic else {})
    paths.update({char: design.source(source) for char, source in direct.items()})
    for char, base, mark in (("Ё", "Е", "\u0308"), ("ё", "е", "\u0308"),
                             ("Й", "И", "\u0306"), ("й", "и", "\u0306")):
        paths[char] = design.accent(paths[base], mark, char.isupper())

    result = {}
    for char, path in sorted(paths.items()):
        pen = RecordingPen()
        if char in direct:
            design.glyphs[design.cmap[ord(direct[char])]].draw(pen)
        else:
            path = pathops.simplify(path)
            path.draw(RoundingPen(pen))
        result[char] = pen
    return result
