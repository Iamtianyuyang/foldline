"""Streaming table import, including failures before any scientific transformations."""

from __future__ import annotations

import json
from datetime import date
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
import pytest

from geophysics_forward_plotting.studio.datasets import tables
from geophysics_forward_plotting.studio.datasets.tables import list_sheets, read_table


@pytest.mark.parametrize(
    ("ext", "sep", "delimiter"),
    [
        ("csv", ",", "comma"),
        ("TSV", "\t", "tab"),
        ("dat", ";", "semicolon"),
        ("xyz", "  ", "whitespace"),
        ("txt", ",", "comma"),
        ("dat", "\t", "tab"),
    ],
)
def test_text_table_formats_keep_header_and_row_order(tmp_path, ext, sep, delimiter):
    path = tmp_path / f"data.{ext}"
    path.write_text(
        f"坐标{sep}值{sep}幅度\n2{sep}+2.5e-1{sep}0\n1{sep}-3{sep}4E2",
        encoding="utf-8-sig",
    )
    values, meta = read_table(path, {"header": True}, 6)
    np.testing.assert_array_equal(values, [[2, 0.25, 0], [1, -3, 400]])
    assert json.loads(json.dumps(meta)) == {
        "headers": ["坐标", "值", "幅度"],
        "delimiter": delimiter,
    }
    if ext in ("dat", "xyz", "txt"):
        explicit, _ = read_table(path, {"header": True, "delimiter": delimiter}, 6)
        np.testing.assert_array_equal(values, explicit)


@pytest.mark.parametrize("delimiter", ["auto", "whitespace"])
def test_solver_output_comments_fortran_exponents_and_mixed_spaces(tmp_path, delimiter):
    path = tmp_path / "model.dat"
    path.write_text(
        "# survey\n % units\n  // column names\n! east north depth\n"
        " 1\t2  3d+02   # first\n\n4  .5D-01  6  // second\n",
        encoding="utf-8",
    )
    values, meta = read_table(path, {"delimiter": delimiter}, 6)
    np.testing.assert_array_equal(values, [[1, 2, 300], [4, 0.05, 6]])
    assert meta == {"delimiter": "whitespace"}


def test_auto_detection_ignores_punctuation_in_headers(tmp_path):
    path = tmp_path / "data.dat"
    path.write_text('"t, s";Amplitude\n0;2\n1;3', encoding="utf-8")
    values, meta = read_table(path, {"header": True}, 4)
    assert meta == {"delimiter": "semicolon", "headers": ["t, s", "Amplitude"]}
    np.testing.assert_array_equal(values, [[0, 2], [1, 3]])


def test_quoted_csv_headers_and_single_row(tmp_path):
    path = tmp_path / "a.csv"
    path.write_text('"x, y",  ' + "a" * 90 + " \n1,2\n\n", encoding="utf-8")
    values, meta = read_table(path, {"header": True}, 2)
    assert meta["headers"] == ["x, y", "a" * 80]
    assert values.shape == (1, 2)


def test_single_column_stays_2d(tmp_path):
    path = tmp_path / "trace.txt"
    path.write_text("1\n2\n3\n", encoding="utf-8")
    values, _ = read_table(path, {}, 3)
    np.testing.assert_array_equal(values, [[1], [2], [3]])


def test_numeric_table_exceeds_both_previous_import_limits(tmp_path):
    from geophysics_forward_plotting.studio.datasets.data import read

    path = tmp_path / "survey.xyz"
    row = b"1.00000000000000000D+00 2.00000000000000000D+00 -3.00000000000000000D-01\n"
    with path.open("wb") as stream:
        block = row * 1000
        for _ in range(500):
            stream.write(block)
        stream.write(b"4 5 -6\n")
    values, meta = read(path, {})
    assert meta["size"] > 32 << 20
    assert meta["shape"] == [500_001, 3]
    np.testing.assert_allclose(values[[0, -1]], [[1, 2, -0.3], [4, 5, -6]])


@pytest.mark.parametrize(
    ("ext", "body", "opts", "message"),
    [
        ("dat", "# only a comment", {}, "为空"),
        ("csv", "\n1,2", {}, "首行"),
        ("txt", "a b", {"header": True}, "只有表头"),
        ("csv", "x,,z\n1,2,3", {"header": True}, "空列名"),
        ("csv", '"x,y\n1,2', {"header": True}, "表头"),
        ("csv", "x,y\n1,2,3", {"header": True}, "表头"),
        ("csv", "x,y\n1,2", {}, "表头"),
        ("csv", "1,2 # comment", {}, "分隔符"),
        ("tsv", "1,2", {}, "分隔符"),
        ("xyz", "1 2 3\n4 5", {}, "列数"),
        ("xyz", "1,2\n3;4", {}, "分隔符"),
        ("txt", "1,2", {"delimiter": "semicolon"}, "分隔符"),
        ("dat", "1;2\n;3", {}, "空值"),
        ("tsv", "1\t2\n3\t", {}, "空值"),
        ("txt", "1\t2\t3\n4\t\t6", {}, "空值"),
        ("tsv", "\t", {}, "空值"),
        ("txt", "1 2\nnan 0", {}, "NaN"),
        ("xyz", "1 2\n3 -Inf", {}, "无穷"),
        ("csv", "1,2\n3,1e800", {}, "无穷"),
        ("dat", "1 2\n3\x004", {}, "空字符"),
        ("dat", "1 2", {"header": "false"}, "布尔"),
        ("txt", "1 2", {"delimiter": []}, "分隔符"),
        ("csv", "1,2", {"delimiter": "comma"}, "选项"),
        ("tsv", "1\t2", {"sheet": "A"}, "选项"),
        ("xls", "1", {}, "不支持"),
    ],
)
def test_text_failures_are_explicit(tmp_path, ext, body, opts, message):
    path = tmp_path / f"a.{ext}"
    path.write_text(body, encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        read_table(path, opts, 100)


def test_text_budgets_and_encoding(tmp_path, monkeypatch):
    path = tmp_path / "a.csv"
    path.write_bytes(b"1,2\n" * 8192 + b"\xff")
    with pytest.raises(ValueError, match="UTF-8"):
        read_table(path, {}, 20_000)
    path.write_text("x,y\n1,2\n3,4", encoding="utf-8")
    with pytest.raises(ValueError, match="3 个值"):
        read_table(path, {"header": True}, 3)
    monkeypatch.setattr(tables, "_MAX_TEXT_ROWS", 1)
    with pytest.raises(ValueError, match="1 行"):
        read_table(path, {"header": True}, 4)
    path.write_text("a," * 100 + "b\n1", encoding="utf-8")
    with pytest.raises(ValueError, match="100 列"):
        read_table(path, {"header": True}, 4)
    path.write_text("1," * 16384 + "1", encoding="utf-8")
    with pytest.raises(ValueError, match="16384 列"):
        read_table(path, {}, 20_000)
    path.write_text("1,2\n" + "9" * tables._MAX_LINE, encoding="utf-8")
    with pytest.raises(ValueError, match="过长"):
        read_table(path, {}, 4)


@pytest.fixture
def workbook():
    pytest.importorskip("defusedxml")
    xlsx = pytest.importorskip("openpyxl")
    book = xlsx.Workbook()
    book.active.title = "方法乙"
    yield book
    book.close()


def test_sheet_selection_and_numeric_headers(tmp_path, workbook):
    path = tmp_path / "comparison.xlsx"
    workbook.active.append([1, 2])
    other = workbook.create_sheet("方法甲")
    other.append(["速度", 2])
    other.append([1.5, -5e3])
    workbook.save(path)
    assert list_sheets(path) == ["方法乙", "方法甲"]
    for options in ({}, {"sheet": "nope"}, {"sheet": []}):
        with pytest.raises(ValueError, match="方法乙、方法甲"):
            read_table(path, options, 2)
    values, meta = read_table(path, {"sheet": "方法甲", "header": True}, 2)
    np.testing.assert_array_equal(values, [[1.5, -5e3]])
    assert meta == {"sheet": "方法甲", "headers": ["速度", "2"]}
    assert json.loads(json.dumps(meta)) == meta
    np.testing.assert_array_equal(read_table(path, {"sheet": "方法乙"}, 2)[0], [[1, 2]])
    path.unlink()  # All handles, including the read-only archive, must be closed.


@pytest.mark.parametrize(
    ("rows", "header", "message"),
    [
        ([], False, "没有数值"),
        ([["a", "b"]], True, "没有数值"),
        ([["a", "b"], [1]], True, "列数"),
        ([[1, 2], [3, 4, 5]], False, "列数"),
        ([[1, 2], [None, 3]], False, "空值"),
        ([[1, 2], [], [3, 4]], False, "为空"),
        ([[True]], False, "数字"),
        ([["3.14"]], False, "数字"),
        ([[date(2020, 1, 1)]], False, "数字"),
        ([["#DIV/0!"]], False, "数字"),
        ([["=1+1"]], False, "公式"),
        ([["=1+1"], [3]], True, "公式"),
    ],
)
def test_xlsx_rejects_incomplete_or_non_numeric_sheets(tmp_path, workbook, rows, header, message):
    path = tmp_path / "invalid.xlsx"
    for row in rows:
        workbook.active.append(row)
    workbook.save(path)
    with pytest.raises(ValueError, match=message):
        read_table(path, {"header": header}, 12)
    path.unlink()


def _rewrite(path, member, before, after):
    with ZipFile(path) as archive:
        entries = {name: archive.read(name) for name in archive.namelist()}
    assert before in entries[member]
    entries[member] = entries[member].replace(before, after, 1)
    with ZipFile(path, "w", compression=ZIP_DEFLATED) as archive:
        for name, payload in entries.items():
            archive.writestr(name, payload)


def test_stale_sheet_dimensions_do_not_truncate_or_bypass_budgets(tmp_path, workbook, monkeypatch):
    path = tmp_path / "a.xlsx"
    workbook.active.append([1, 2])
    workbook.active.append([3, 4])
    workbook.save(path)
    _rewrite(path, "xl/worksheets/sheet1.xml", b"A1:B2", b"A1:A1")
    values, meta = read_table(path, {}, 4)
    np.testing.assert_array_equal(values, [[1, 2], [3, 4]])
    assert meta == {"sheet": "方法乙"}
    with pytest.raises(ValueError, match="3 个值"):
        read_table(path, {}, 3)
    monkeypatch.setattr(tables, "_MAX_XLSX_ROWS", 1)
    with pytest.raises(ValueError, match="1 行"):
        read_table(path, {}, 4)
    monkeypatch.setattr(tables, "_MAX_XLSX_METADATA", 1)
    with pytest.raises(ValueError, match="解压"):
        list_sheets(path)


def test_xlsx_rejects_macros_external_links_and_invalid_xml(tmp_path, workbook):
    path = tmp_path / "a.xlsx"
    path.write_bytes(b"not a workbook")
    with pytest.raises(ValueError, match="安全读取"):
        list_sheets(path)
    workbook.active.append([1])
    workbook.save(path)
    with ZipFile(path, "a") as archive:
        archive.writestr("xl/vbaProject.bin", b"")
    with pytest.raises(ValueError, match="宏"):
        list_sheets(path)
    workbook.save(path)
    _rewrite(path, "[Content_Types].xml", b"<Types", b"<!DOCTYPE Types><Types")
    with pytest.raises(ValueError, match="安全读取"):
        read_table(path, {}, 1)
    workbook.active["A1"].hyperlink = "https://example.invalid"
    workbook.save(path)
    with pytest.raises(ValueError, match="外部引用"):
        list_sheets(path)


def test_conflicting_xlsx_coordinates_do_not_move_observations(tmp_path, workbook):
    path = tmp_path / "shifted.xlsx"
    workbook.active.append([1, 2])
    workbook.active.append([3, 4])
    workbook.save(path)
    _rewrite(path, "xl/worksheets/sheet1.xml", b'r="A2"', b'r="A3"')
    with pytest.raises(ValueError, match="行号"):
        read_table(path, {}, 4)


def test_only_declared_worksheet_parts_receive_streaming_budget(tmp_path, workbook, monkeypatch):
    path = tmp_path / "extra.xlsx"
    workbook.active.append([1])
    workbook.save(path)
    with ZipFile(path) as archive:
        budget = sum(
            entry.file_size for entry in archive.infolist() if "worksheets/" not in entry.filename
        )
    monkeypatch.setattr(tables, "_MAX_XLSX_METADATA", budget)
    assert list_sheets(path) == ["方法乙"]
    with ZipFile(path, "a") as archive:
        archive.writestr("xl/worksheets/extra.xml", b"<styles/>")
    with pytest.raises(ValueError, match="解压"):
        list_sheets(path)
