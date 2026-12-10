"""Небольшой генератор PDF на стандартной библиотеке Python.

Возможности — ровно те, что нужны отчётам и ПКО: абзацы с переносом строк (в т. ч. с жирными
фрагментами), таблицы с переносом текста в ячейках, повтором шапки на новой странице и заливкой
строк, номера страниц. Шрифт DejaVu Sans встраивается целиком как CID-шрифт (Type0, Identity-H)
с таблицей ToUnicode, поэтому русский текст отображается в любой программе просмотра и его можно
выделять и копировать.
"""
from __future__ import annotations

import zlib
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from cafe.reports.fonts import BOLD, REGULAR, TrueTypeFont, load_font

A4 = (595.28, 841.89)  # пункты
MM = 72 / 25.4

Color = tuple[float, float, float]
BLACK: Color = (0, 0, 0)
GREY_TEXT: Color = (0.38, 0.38, 0.38)
HEADER_FILL: Color = (0.878, 0.878, 0.878)
ZEBRA_FILL: Color = (0.965, 0.965, 0.965)
BORDER: Color = (0.62, 0.62, 0.62)
LIGHT_BORDER: Color = (0.74, 0.74, 0.74)


@dataclass
class Column:
    title: str
    width: float          # доля ширины таблицы; колонка с width=0 получает остаток
    align: str = "left"   # left | right | center
    bold: bool = False


class _FontResource:
    """Шрифт в документе: запоминает использованные глифы для таблиц ширин и ToUnicode."""

    def __init__(self, key: str, font: TrueTypeFont) -> None:
        self.key = key
        self.font = font
        self.used: dict[int, str] = {}

    def encode(self, text: str) -> str:
        codes = []
        for char in text:
            gid = self.font.glyph_id(char)
            self.used.setdefault(gid, char)
            codes.append(f"{gid:04X}")
        return "".join(codes)


def _num(value: float) -> str:
    return f"{value:.2f}".rstrip("0").rstrip(".") or "0"


def _rgb(color: Color) -> str:
    return " ".join(_num(c) for c in color)


def _pdf_text_string(text: str) -> str:
    """Строка метаданных в UTF-16BE (для русских названий и авторов)."""
    return "<FEFF" + text.encode("utf-16-be").hex().upper() + ">"


class PdfDocument:
    def __init__(
        self,
        *,
        landscape: bool = False,
        margins_mm: tuple[float, float, float, float] = (15, 15, 15, 15),  # слева, сверху, справа, снизу
        title: str = "",
        author: str = "",
        page_numbers: bool = True,
    ) -> None:
        self.page_w, self.page_h = (A4[1], A4[0]) if landscape else A4
        self.left, self.top, self.right, self.bottom = (m * MM for m in margins_mm)
        self.width = self.page_w - self.left - self.right
        self.title = title
        self.author = author
        self.page_numbers = page_numbers
        self._fonts = {False: _FontResource("F1", load_font(REGULAR)), True: _FontResource("F2", load_font(BOLD))}
        self._pages: list[list[str]] = []
        self._new_page()

    # ================================================================ страницы и примитивы

    def _new_page(self) -> None:
        self._pages.append([])
        self.y = self.page_h - self.top

    @property
    def _ops(self) -> list[str]:
        return self._pages[-1]

    def _fits(self, height: float) -> bool:
        return self.y - height >= self.bottom

    def font(self, bold: bool) -> TrueTypeFont:
        return self._fonts[bold].font

    def text_width(self, text: str, size: float, bold: bool = False) -> float:
        return self.font(bold).text_width(text, size)

    def _baseline(self, top: float, size: float, leading: float) -> float:
        font = self.font(False)
        ascent = font.ascent / font.units_per_em * size
        descent = -font.descent / font.units_per_em * size
        return top - (leading - ascent - descent) / 2 - ascent

    def _draw_text(self, x: float, baseline: float, text: str, size: float, bold: bool, color: Color) -> None:
        if not text:
            return
        res = self._fonts[bold]
        self._ops.append(
            f"q {_rgb(color)} rg BT /{res.key} {_num(size)} Tf {_num(x)} {_num(baseline)} Td "
            f"<{res.encode(text)}> Tj ET Q"
        )

    def _fill_rect(self, x: float, y: float, w: float, h: float, color: Color) -> None:
        self._ops.append(f"q {_rgb(color)} rg {_num(x)} {_num(y)} {_num(w)} {_num(h)} re f Q")

    def _stroke_rect(self, x: float, y: float, w: float, h: float, color: Color, width: float = 0.5) -> None:
        self._ops.append(f"q {_rgb(color)} RG {_num(width)} w {_num(x)} {_num(y)} {_num(w)} {_num(h)} re S Q")

    def _line(self, x1: float, y1: float, x2: float, y2: float, color: Color, width: float = 0.5) -> None:
        self._ops.append(f"q {_rgb(color)} RG {_num(width)} w {_num(x1)} {_num(y1)} m {_num(x2)} {_num(y2)} l S Q")

    # ================================================================ перенос строк

    def wrap(self, text: str, size: float, bold: bool, max_width: float) -> list[str]:
        """Разбивает текст на строки не шире max_width (по словам; длинное слово — по буквам)."""
        lines: list[str] = []
        for paragraph in str(text).split("\n"):
            current = ""
            for word in paragraph.split(" "):
                candidate = f"{current} {word}" if current else word
                if self.text_width(candidate, size, bold) <= max_width:
                    current = candidate
                    continue
                if current:
                    lines.append(current)
                current = ""
                while self.text_width(word, size, bold) > max_width and len(word) > 1:
                    cut = len(word) - 1
                    while cut > 1 and self.text_width(word[:cut], size, bold) > max_width:
                        cut -= 1
                    lines.append(word[:cut])
                    word = word[cut:]
                current = word
            lines.append(current)
        return lines

    def _wrap_runs(self, runs: list[tuple[str, bool]], size: float, max_width: float) -> list[list[tuple[str, bool]]]:
        """Перенос текста из фрагментов с разным начертанием. Возвращает строки из фрагментов."""
        tokens: list[tuple[str, bool]] = []
        for text, bold in runs:
            parts = text.split(" ")
            for i, part in enumerate(parts):
                if part:
                    tokens.append((part, bold))
                if i < len(parts) - 1:
                    tokens.append((" ", bold))
        lines: list[list[tuple[str, bool]]] = [[]]
        width = 0.0
        for token, bold in tokens:
            w = self.text_width(token, size, bold)
            if token != " " and width + w > max_width and lines[-1]:
                while lines[-1] and lines[-1][-1][0] == " ":
                    lines[-1].pop()
                lines.append([])
                width = 0.0
            if token == " " and not lines[-1]:
                continue
            if lines[-1] and lines[-1][-1][1] == bold:
                lines[-1][-1] = (lines[-1][-1][0] + token, bold)
            else:
                lines[-1].append((token, bold))
            width += w
        return lines

    # ================================================================ элементы документа

    def spacer(self, height_mm: float) -> None:
        self.y -= height_mm * MM

    def paragraph(
        self,
        text: str | list[tuple[str, bool]],
        *,
        size: float = 10,
        bold: bool = False,
        align: str = "left",
        color: Color = BLACK,
        space_after: float = 2,
        leading: float | None = None,
    ) -> None:
        runs = [(text, bold)] if isinstance(text, str) else text
        leading = leading or size * 1.25
        for line in self._wrap_runs(runs, size, self.width):
            if not self._fits(leading):
                self._new_page()
            line_width = sum(self.text_width(t, size, b) for t, b in line)
            x = self.left
            if align == "center":
                x += (self.width - line_width) / 2
            elif align == "right":
                x += self.width - line_width
            baseline = self._baseline(self.y, size, leading)
            for fragment, is_bold in line:
                self._draw_text(x, baseline, fragment, size, is_bold, color)
                x += self.text_width(fragment, size, is_bold)
            self.y -= leading
        self.y -= space_after

    def table(
        self,
        columns: list[Column],
        rows: list[list[str]],
        *,
        size: float = 8.5,
        padding: float = 3,
        header: bool = True,
        borders: bool = True,
        zebra: bool = True,
        row_lines: bool = False,
        width: float | None = None,
        bold_rows: set[int] | None = None,
    ) -> None:
        """Таблица; при переходе на новую страницу шапка повторяется."""
        table_width = width or self.width
        fixed = sum(c.width for c in columns)
        widths = [c.width * table_width if c.width else (1 - fixed) * table_width for c in columns]
        leading = size * 1.25
        bold_rows = bold_rows or set()

        def measure(cells: list[str], bold_flags: list[bool]) -> tuple[list[list[str]], float]:
            wrapped = [
                self.wrap(cell, size, bold, w - 2 * padding)
                for cell, bold, w in zip(cells, bold_flags, widths)
            ]
            return wrapped, max(len(lines) for lines in wrapped) * leading + 2 * padding

        def draw_row(wrapped: list[list[str]], height: float, bold_flags: list[bool], fill: Color | None) -> None:
            x = self.left
            bottom = self.y - height
            if fill:
                self._fill_rect(x, bottom, table_width, height, fill)
            for lines, w, column, bold in zip(wrapped, widths, columns, bold_flags):
                top = self.y - padding
                for line in lines:
                    baseline = self._baseline(top, size, leading)
                    line_w = self.text_width(line, size, bold)
                    tx = x + padding
                    if column.align == "right":
                        tx = x + w - padding - line_w
                    elif column.align == "center":
                        tx = x + (w - line_w) / 2
                    self._draw_text(tx, baseline, line, size, bold, BLACK)
                    top -= leading
                if borders:
                    self._stroke_rect(x, bottom, w, height, BORDER)
                x += w
            if row_lines and not borders:
                self._line(self.left, bottom, self.left + table_width, bottom, LIGHT_BORDER)
            self.y = bottom

        header_cells = [c.title for c in columns]
        header_wrapped, header_height = measure(header_cells, [True] * len(columns))

        def draw_header() -> None:
            draw_row(header_wrapped, header_height, [True] * len(columns), HEADER_FILL)

        if header:
            if not self._fits(header_height + leading + 2 * padding):
                self._new_page()
            draw_header()
        for index, row in enumerate(rows):
            flags = [c.bold or index in bold_rows for c in columns]
            wrapped, height = measure([str(v) for v in row], flags)
            if not self._fits(height):
                self._new_page()
                if header:
                    draw_header()
            fill = ZEBRA_FILL if zebra and index % 2 else None
            draw_row(wrapped, height, flags, fill)

    # ================================================================ сборка файла

    def _footer(self) -> None:
        total = len(self._pages)
        size = 7
        for number, ops in enumerate(self._pages, start=1):
            text = f"Стр. {number} из {total}"
            x = self.page_w - self.right - self.text_width(text, size)
            res = self._fonts[False]
            ops.append(f"q {_rgb(GREY_TEXT)} rg BT /{res.key} {size} Tf {_num(x)} {_num(self.bottom / 2)} Td "
                       f"<{res.encode(text)}> Tj ET Q")

    def save(self, path: Path) -> None:
        path.write_bytes(self.to_bytes())

    def to_bytes(self) -> bytes:
        if self.page_numbers:
            self._footer()
        objects: dict[int, bytes] = {}
        counter = iter(range(4, 10_000))

        def stream(data: bytes, extra: str = "") -> bytes:
            packed = zlib.compress(data, 9)
            return (f"<< /Length {len(packed)} /Filter /FlateDecode {extra}>>\nstream\n".encode()
                    + packed + b"\nendstream")

        font_refs: dict[str, int] = {}
        for res in self._fonts.values():
            if not res.used:
                continue
            font = res.font
            scale = 1000 / font.units_per_em
            type0, cid, descriptor, file2, to_unicode = (next(counter) for _ in range(5))
            font_refs[res.key] = type0
            name = font.name
            objects[type0] = (
                f"<< /Type /Font /Subtype /Type0 /BaseFont /{name} /Encoding /Identity-H "
                f"/DescendantFonts [{cid} 0 R] /ToUnicode {to_unicode} 0 R >>"
            ).encode()
            widths = " ".join(f"{gid} [{round(font.advance(gid) * scale)}]" for gid in sorted(res.used))
            objects[cid] = (
                f"<< /Type /Font /Subtype /CIDFontType2 /BaseFont /{name} "
                f"/CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> "
                f"/FontDescriptor {descriptor} 0 R /CIDToGIDMap /Identity "
                f"/DW {round(font.advance(0) * scale)} /W [{widths}] >>"
            ).encode()
            bbox = " ".join(str(round(v * scale)) for v in font.bbox)
            objects[descriptor] = (
                f"<< /Type /FontDescriptor /FontName /{name} /Flags 32 /FontBBox [{bbox}] "
                f"/ItalicAngle {_num(font.italic_angle)} /Ascent {round(font.ascent * scale)} "
                f"/Descent {round(font.descent * scale)} /CapHeight {round(font.cap_height * scale)} "
                f"/StemV {120 if 'Bold' in name else 80} /FontFile2 {file2} 0 R >>"
            ).encode()
            objects[file2] = stream(font.data, f"/Length1 {len(font.data)} ")
            objects[to_unicode] = stream(self._to_unicode(res))

        resources = " ".join(f"/{key} {num} 0 R" for key, num in font_refs.items())
        page_refs = []
        for ops in self._pages:
            page, content = next(counter), next(counter)
            page_refs.append(page)
            objects[content] = stream("\n".join(ops).encode("ascii"))
            objects[page] = (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {_num(self.page_w)} {_num(self.page_h)}] "
                f"/Resources << /Font << {resources} >> >> /Contents {content} 0 R >>"
            ).encode()

        objects[1] = b"<< /Type /Catalog /Pages 2 0 R >>"
        objects[2] = (f"<< /Type /Pages /Kids [{' '.join(f'{p} 0 R' for p in page_refs)}] "
                      f"/Count {len(page_refs)} >>").encode()
        stamp = datetime.now().strftime("D:%Y%m%d%H%M%S")
        objects[3] = (f"<< /Title {_pdf_text_string(self.title)} /Author {_pdf_text_string(self.author)} "
                      f"/Producer {_pdf_text_string('ИС «Кафе»')} /CreationDate ({stamp}) >>").encode()

        out = bytearray(b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n")
        offsets = {}
        for number in sorted(objects):
            offsets[number] = len(out)
            out += f"{number} 0 obj\n".encode() + objects[number] + b"\nendobj\n"
        size = max(objects) + 1
        xref = len(out)
        out += f"xref\n0 {size}\n0000000000 65535 f \n".encode()
        for number in range(1, size):
            out += (f"{offsets[number]:010d} 00000 n \n" if number in offsets else "0000000000 65535 f \n").encode()
        out += f"trailer\n<< /Size {size} /Root 1 0 R /Info 3 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
        return bytes(out)

    @staticmethod
    def _to_unicode(res: _FontResource) -> bytes:
        entries = [f"<{gid:04X}> <{char.encode('utf-16-be').hex().upper()}>" for gid, char in sorted(res.used.items())]
        chunks = []
        for i in range(0, len(entries), 100):
            block = entries[i:i + 100]
            chunks.append(f"{len(block)} beginbfchar\n" + "\n".join(block) + "\nendbfchar")
        return (
            "/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n"
            "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def\n"
            "/CMapName /Adobe-Identity-UCS def\n/CMapType 2 def\n"
            "1 begincodespacerange\n<0000> <FFFF>\nendcodespacerange\n"
            + "\n".join(chunks)
            + "\nendcmap\nCMapName currentdict /CMap defineresource pop\nend\nend"
        ).encode("ascii")
