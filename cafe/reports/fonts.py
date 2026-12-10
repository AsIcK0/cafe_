"""Чтение TrueType-шрифта (DejaVu Sans) для встраивания в PDF.

Из файла .ttf читаются только нужные таблицы: head (размер em, габариты), hhea/hmtx (ширины
глифов), cmap (соответствие символов Unicode номерам глифов), OS/2 (высота заглавных), post.
"""
from __future__ import annotations

import struct
from functools import lru_cache
from pathlib import Path

from cafe.config import FONTS_DIR
from cafe.services.errors import ServiceError

REGULAR = "DejaVuSans.ttf"
BOLD = "DejaVuSans-Bold.ttf"


class TrueTypeFont:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.data = path.read_bytes()
        self.name = path.stem.replace(" ", "")
        self._tables = self._read_directory()
        self._read_head()
        self._read_hhea_hmtx()
        self.cmap = self._read_cmap()
        self.cap_height = self._read_cap_height()
        self.italic_angle = self._read_italic_angle()

    # ---------------------------------------------------------------- таблицы

    def _read_directory(self) -> dict[bytes, tuple[int, int]]:
        (num_tables,) = struct.unpack_from(">H", self.data, 4)
        tables = {}
        for i in range(num_tables):
            tag, _checksum, offset, length = struct.unpack_from(">4sIII", self.data, 12 + 16 * i)
            tables[tag] = (offset, length)
        for required in (b"head", b"hhea", b"hmtx", b"cmap"):
            if required not in tables:
                raise ServiceError(f"Шрифт {self.path.name} повреждён: нет таблицы {required.decode()}.")
        return tables

    def _table(self, tag: bytes) -> int:
        return self._tables[tag][0]

    def _read_head(self) -> None:
        off = self._table(b"head")
        (self.units_per_em,) = struct.unpack_from(">H", self.data, off + 18)
        self.bbox = struct.unpack_from(">hhhh", self.data, off + 36)

    def _read_hhea_hmtx(self) -> None:
        off = self._table(b"hhea")
        self.ascent, self.descent = struct.unpack_from(">hh", self.data, off + 4)
        (num_metrics,) = struct.unpack_from(">H", self.data, off + 34)
        hmtx = self._table(b"hmtx")
        self.advances = [struct.unpack_from(">H", self.data, hmtx + 4 * i)[0] for i in range(num_metrics)]

    def _read_cmap(self) -> dict[int, int]:
        """Символ Unicode -> номер глифа (подтаблицы формата 4 и 12 для Windows Unicode)."""
        base = self._table(b"cmap")
        (count,) = struct.unpack_from(">H", self.data, base + 2)
        subtables = {}
        for i in range(count):
            platform, encoding, offset = struct.unpack_from(">HHI", self.data, base + 4 + 8 * i)
            subtables[(platform, encoding)] = base + offset
        mapping: dict[int, int] = {}
        if (3, 1) in subtables:
            mapping.update(self._cmap_format4(subtables[(3, 1)]))
        if (3, 10) in subtables:
            mapping.update(self._cmap_format12(subtables[(3, 10)]))
        if not mapping:
            raise ServiceError(f"Шрифт {self.path.name}: нет таблицы символов Unicode.")
        return mapping

    def _cmap_format4(self, off: int) -> dict[int, int]:
        (fmt,) = struct.unpack_from(">H", self.data, off)
        if fmt != 4:
            return {}
        (seg_x2,) = struct.unpack_from(">H", self.data, off + 6)
        seg = seg_x2 // 2
        ends = struct.unpack_from(f">{seg}H", self.data, off + 14)
        starts = struct.unpack_from(f">{seg}H", self.data, off + 16 + seg_x2)
        deltas = struct.unpack_from(f">{seg}h", self.data, off + 16 + 2 * seg_x2)
        range_offsets_pos = off + 16 + 3 * seg_x2
        range_offsets = struct.unpack_from(f">{seg}H", self.data, range_offsets_pos)
        result: dict[int, int] = {}
        for i in range(seg):
            for code in range(starts[i], ends[i] + 1):
                if code == 0xFFFF:
                    continue
                if range_offsets[i] == 0:
                    gid = (code + deltas[i]) & 0xFFFF
                else:
                    pos = range_offsets_pos + 2 * i + range_offsets[i] + 2 * (code - starts[i])
                    (gid,) = struct.unpack_from(">H", self.data, pos)
                    if gid:
                        gid = (gid + deltas[i]) & 0xFFFF
                if gid:
                    result[code] = gid
        return result

    def _cmap_format12(self, off: int) -> dict[int, int]:
        (fmt,) = struct.unpack_from(">H", self.data, off)
        if fmt != 12:
            return {}
        (groups,) = struct.unpack_from(">I", self.data, off + 12)
        result: dict[int, int] = {}
        for i in range(groups):
            start, end, gid = struct.unpack_from(">III", self.data, off + 16 + 12 * i)
            for code in range(start, end + 1):
                result[code] = gid + code - start
        return result

    def _read_cap_height(self) -> int:
        if b"OS/2" in self._tables:
            off = self._table(b"OS/2")
            (version,) = struct.unpack_from(">H", self.data, off)
            if version >= 2:
                return struct.unpack_from(">h", self.data, off + 88)[0]
        return self.ascent

    def _read_italic_angle(self) -> float:
        if b"post" not in self._tables:
            return 0.0
        (fixed,) = struct.unpack_from(">i", self.data, self._table(b"post") + 4)
        return fixed / 65536

    # ---------------------------------------------------------------- метрики

    def glyph_id(self, char: str) -> int:
        return self.cmap.get(ord(char), 0)

    def advance(self, gid: int) -> int:
        """Ширина глифа в единицах шрифта."""
        return self.advances[gid] if gid < len(self.advances) else self.advances[-1]

    def text_width(self, text: str, size: float) -> float:
        """Ширина строки в пунктах при кегле size."""
        return sum(self.advance(self.glyph_id(c)) for c in text) * size / self.units_per_em


@lru_cache(maxsize=None)
def load_font(filename: str) -> TrueTypeFont:
    path = FONTS_DIR / filename
    if not path.is_file():
        raise ServiceError(
            f"Не найден шрифт {filename} в папке {FONTS_DIR}. Без него PDF не будет отображать кириллицу."
        )
    return TrueTypeFont(path)
