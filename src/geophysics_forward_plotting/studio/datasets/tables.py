"""Read rectangular, finite numeric tables without inferring physical coordinates."""

from __future__ import annotations

import csv
import re
from array import array
from collections.abc import Iterator
from contextlib import contextmanager
from itertools import chain
from pathlib import Path
from typing import BinaryIO, TextIO
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

import numpy as np

_FIXED = {".csv": "comma", ".tsv": "tab"}
_FLEXIBLE = {".txt", ".dat", ".xyz"}
_DELIMITERS = {"comma": ",", "tab": "\t", "semicolon": ";", "whitespace": None}
_COMMENT = re.compile(r"(?<!\S)(?:#|!|%|//)")
_MAX_LINE = 1 << 20
_MAX_TEXT_ROWS = 10_000_000
_MAX_XLSX_ROWS = 500_000
_MAX_COLUMNS = 16_384
_MAX_XLSX_BYTES = 512 << 20
_MAX_XLSX_METADATA = 16 << 20


class _InvalidTable(ValueError):
    """Keep our validation messages separate from parser errors."""


def _headers(fields: list[str]) -> list[str]:
    if len(fields) > 100:
        raise _InvalidTable("表头最多 100 列")
    names = [s.strip()[:80] for s in fields]
    if not names or not all(names):
        raise _InvalidTable("表头含空列名，请填写完整")
    return names


def _check_size(rows: int, columns: int, max_rows: int, max_values: int) -> None:
    if rows > max_rows:
        raise _InvalidTable(f"表格最多 {max_rows} 行，请使用 NPY")
    if columns > _MAX_COLUMNS:
        raise _InvalidTable("表格最多 16384 列，请使用 NPY")
    if rows * columns > max_values:
        raise _InvalidTable(f"表格最多 {max_values} 个值，请减少行列数")


def _lines(stream: TextIO, flexible: bool) -> Iterator[str]:
    # Never materialise an entire binary DAT or a file without line breaks.
    line_number = 0
    while raw := stream.readline(_MAX_LINE):
        line_number += 1
        if len(raw) >= _MAX_LINE or "\0" in raw:
            raise _InvalidTable(f"第 {line_number} 行过长或含空字符，请使用 UTF-8 文本表格")
        if (
            flexible
            and ("#" in raw or "!" in raw or "%" in raw or "//" in raw)
            and (match := _COMMENT.search(raw))
        ):
            raw = raw[: match.start()].rstrip()
        if not raw.strip():
            if "\t" in raw:
                raise _InvalidTable(f"表格第 {line_number} 行含空值，请先处理缺测点")
            if line_number == 1 and not flexible:
                raise _InvalidTable("表格首行为空")
            continue
        yield raw


def _detect_delimiter(row: str) -> str:
    # Inspect the first numeric record. A quoted label can contain a comma or
    # a tab unrelated to the actual separator.
    if "," in row:
        return "comma"
    if ";" in row:
        return "semicolon"
    if "\t" in row:
        cells = row.split("\t")
        # Mixed Fortran-style padding is whitespace. Preserve empty tab fields
        # so that a missing column cannot disappear during parsing.
        if not all(s.strip() for s in cells) or not any(" " in s.strip() for s in cells):
            return "tab"
    return "whitespace"


def _read_text(path: Path, options: dict, max_values: int) -> tuple[np.ndarray, dict]:
    suffix = path.suffix.lower()
    delim = _FIXED.get(suffix, options.get("delimiter", "auto"))
    if not isinstance(delim, str) or (delim != "auto" and delim not in _DELIMITERS):
        raise _InvalidTable("分隔符须为 auto、whitespace、comma、tab 或 semicolon")
    flexible = suffix in _FLEXIBLE
    with path.open("r", encoding="utf-8-sig") as stream:
        lines = _lines(stream, flexible)
        first = next(lines, None)
        if first is None:
            raise _InvalidTable("表格为空，请提供数值数据")
        heading = first if options.get("header") else None
        if heading is not None:
            first = next(lines, None)
            if first is None:
                raise _InvalidTable("表格只有表头，请提供数值数据")
        if delim == "auto":
            delim = _detect_delimiter(first)
        separator = _DELIMITERS[delim]
        meta = {"delimiter": delim}
        if heading is not None:
            fields = (
                heading.split()
                if separator is None
                else next(csv.reader([heading], delimiter=separator, strict=True))
            )
            meta["headers"] = _headers(fields)
        width = len(first.split()) if separator is None else first.count(separator) + 1
        if "headers" in meta and len(meta["headers"]) != width:
            raise _InvalidTable("表头与实际列数不一致")

        def records() -> Iterator[str]:
            for n, row in enumerate(chain((first,), lines), start=1):
                _check_size(n, width, _MAX_TEXT_ROWS, max_values)
                # Some Fortran solvers write double-precision exponents as D±nn.
                yield row.replace("D", "E").replace("d", "e") if flexible else row

        try:
            values = np.loadtxt(records(), delimiter=separator, ndmin=2, comments=None)
        except (_InvalidTable, UnicodeDecodeError):
            raise
        except ValueError as exc:
            raise _InvalidTable(
                "表格需列数一致、无空值且仅含数字。请核对分隔符与表头选项。"
            ) from exc
        return values, meta


def _check_package(source: BinaryIO) -> None:
    from defusedxml.ElementTree import fromstring

    # Read-only mode streams sheets, but shared strings, styles and relationships
    # are still loaded by openpyxl. Budget these non-sheet parts separately.
    total = metadata = 0
    with ZipFile(source) as archive:
        names = set()
        declared = {}
        if len(archive.infolist()) > 2048:
            raise _InvalidTable("XLSX 压缩包条目过多")
        # Read the manifest first. Moving a shared-string table or styles into
        # the worksheets folder must not exempt it from the metadata budget.
        for item in sorted(archive.infolist(), key=lambda x: x.filename != "[Content_Types].xml"):
            name = item.filename.lower()
            if (
                name in names
                or item.flag_bits & 1
                or item.compress_type not in {ZIP_STORED, ZIP_DEFLATED}
                or ".." in name.split("/")
                or "\\" in name
                or name.startswith("/")
            ):
                raise _InvalidTable("XLSX 压缩包含重复、加密或不支持的条目")
            names.add(name)
            total += item.file_size
            if not (
                re.fullmatch(r"xl/worksheets/[^/]+\.xml", name)
                and declared.get(name, "").endswith(".worksheet+xml")
            ):
                metadata += item.file_size
            if total > _MAX_XLSX_BYTES or metadata > _MAX_XLSX_METADATA:
                raise _InvalidTable("XLSX 解压后最多 512 MiB，工作表以外的内容最多 16 MiB")
            if any(token in name for token in ("vbaproject", "macrosheets/", "externallinks/")):
                raise _InvalidTable("XLSX 不支持宏或外部引用")
            if name == "[content_types].xml" or name.endswith(".rels"):
                root = fromstring(archive.read(item), forbid_dtd=True)
                for part in root:
                    kind = (part.get("ContentType") or part.get("Type") or "").lower()
                    if (part.get("TargetMode") or "").lower() == "external" or any(
                        key in kind for key in ("vba", "macro", "externallink")
                    ):
                        raise _InvalidTable("XLSX 不支持宏或外部引用")
                    if name == "[content_types].xml" and part.get("PartName"):
                        key = part.get("PartName").removeprefix("/").lower()
                        if key in declared:
                            raise _InvalidTable("XLSX 内容类型存在重复声明")
                        declared[key] = kind


@contextmanager
def _workbook(path: Path):
    try:
        import openpyxl
    except ImportError as exc:
        raise _InvalidTable("读取 XLSX 需要安装 openpyxl 和 defusedxml") from exc
    if not openpyxl.DEFUSEDXML:
        raise _InvalidTable("读取 XLSX 需要启用 defusedxml")
    try:
        with path.open("rb") as source:
            _check_package(source)
            book = openpyxl.load_workbook(
                source, read_only=True, data_only=False, keep_links=False, keep_vba=False
            )
            try:
                sheets = {ws.title: ws for ws in book.worksheets}
                if not sheets or len(sheets) != len(book.worksheets):
                    raise _InvalidTable("XLSX 缺少工作表或存在重名工作表")
                if not all(name.strip() and name.isprintable() for name in sheets):
                    raise _InvalidTable("XLSX 工作表名为空或含有控制字符")
                yield sheets
            finally:
                book.close()
    except _InvalidTable:
        raise
    except Exception as exc:
        # ZIP, XML and openpyxl may raise different exceptions, including during
        # lazy cell iteration. Do not expose XML contents or local paths.
        raise _InvalidTable("无法安全读取 XLSX，请检查文件格式与完整性") from exc


def list_sheets(path: Path) -> list[str]:
    """Return worksheet titles in file order, excluding chart sheets."""
    with _workbook(path) as sheets:
        return list(sheets)


def _read_xlsx(path: Path, options: dict, max_values: int) -> tuple[np.ndarray, dict]:
    with _workbook(path) as sheets:
        name = options.get("sheet")
        if "sheet" not in options and len(sheets) == 1:
            name = next(iter(sheets))
        if not isinstance(name, str) or name not in sheets:
            raise _InvalidTable("请指定工作表，可选工作表为 " + "、".join(sheets))
        meta = {"sheet": name}
        sheet = sheets[name]
        # Declared worksheet bounds can be stale. Infer the actual row widths
        # and reject gaps rather than truncating to the declared rectangle.
        sheet.reset_dimensions()
        data = array("d")
        width = 0
        for i, row in enumerate(sheet.iter_rows(), start=1):
            if not row or (width and width != len(row)):
                raise _InvalidTable(f"工作表第 {i} 行为空或与前面的行、表头列数不一致")
            width = len(row)
            is_header = i == 1 and options.get("header")
            _check_size(i - int(options.get("header", False)), width, _MAX_XLSX_ROWS, max_values)
            for cell in row:
                if cell.data_type == "f":
                    raise _InvalidTable(f"工作表第 {i} 行含公式，请先粘贴为数值")
                if cell.value is None:
                    raise _InvalidTable(f"工作表第 {i} 行含空值，请先处理缺测点")
                if cell.row != i:
                    raise _InvalidTable(f"工作表第 {i} 行的单元格坐标与行号不符")
                if cell.data_type == "n" and type(cell.value) in (int, float):
                    if not is_header:
                        data.append(cell.value)
                elif not (is_header and cell.data_type == "s"):
                    raise _InvalidTable(f"工作表第 {i} 行仅接受数字，请核对表头选项")
            if is_header:
                meta["headers"] = _headers([str(cell.value) for cell in row])
        if not data:
            raise _InvalidTable("工作表中没有数值数据")
        return np.frombuffer(data, dtype=np.float64).reshape(-1, width), meta


def read_table(path: Path, options: dict, max_values: int) -> tuple[np.ndarray, dict]:
    """Read a single table without guessing headers, filling gaps or gridding XYZ."""
    suffix = path.suffix.lower()
    allowed = {"header"}
    if suffix == ".xlsx":
        allowed.add("sheet")
    elif suffix in _FLEXIBLE:
        allowed.add("delimiter")
    elif suffix not in _FIXED:
        raise _InvalidTable("不支持的表格格式")
    if options.keys() - allowed:
        raise _InvalidTable("此格式不支持指定的表格选项")
    if not isinstance(options.get("header", False), bool):
        raise _InvalidTable("表头选项 header 必须为布尔值")
    if suffix == ".xlsx":
        values, meta = _read_xlsx(path, options, max_values)
    else:
        try:
            values, meta = _read_text(path, options, max_values)
        except UnicodeDecodeError as exc:
            raise _InvalidTable("请使用 UTF-8 编码的纯文本表格") from exc
        except csv.Error as exc:
            raise _InvalidTable("无法解析表头，请核对引号和分隔符") from exc
    if not np.isfinite(values.min()) or not np.isfinite(values.max()):
        raise _InvalidTable("数据含 NaN 或无穷值，请先处理缺测点")
    return values, meta
