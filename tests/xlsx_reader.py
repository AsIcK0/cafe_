"""Минимальное чтение XLSX для тестов (zipfile + ElementTree): значения ячеек первого листа."""
from __future__ import annotations

import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


class Sheet:
    def __init__(self, path: Path) -> None:
        with zipfile.ZipFile(path) as zf:
            names = set(zf.namelist())
            assert {"[Content_Types].xml", "xl/workbook.xml", "xl/styles.xml", "xl/worksheets/sheet1.xml"} <= names
            for name in names:  # каждая часть — корректный XML
                if name.endswith((".xml", ".rels")):
                    ET.fromstring(zf.read(name))
            root = ET.fromstring(zf.read("xl/worksheets/sheet1.xml"))
        self.cells: dict[str, object] = {}
        for cell in root.iterfind(".//m:sheetData/m:row/m:c", NS):
            ref = cell.get("r")
            if cell.get("t") == "inlineStr":
                self.cells[ref] = "".join(t.text or "" for t in cell.iterfind(".//m:t", NS))
            else:
                v = cell.find("m:v", NS)
                if v is not None:
                    number = float(v.text)
                    self.cells[ref] = int(number) if number.is_integer() else number

    def __getitem__(self, ref: str) -> object:
        return self.cells.get(ref)

    def cell(self, row: int, column: int) -> object:
        letters = ""
        while column:
            column, rem = divmod(column - 1, 26)
            letters = chr(65 + rem) + letters
        return self.cells.get(f"{letters}{row}")


def load_sheet(path: Path) -> Sheet:
    assert re.match(rb"PK", path.read_bytes()[:2])
    return Sheet(path)
