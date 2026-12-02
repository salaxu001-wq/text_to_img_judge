"""Excel 导出：任务全部结果（含 danger 用例）。"""

from __future__ import annotations

import io

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from ..config import ASSERTION_TYPE_LABELS, LEVEL_LABELS

HEADERS = [
    "case 标识",
    "评测 prompt",
    "case 类型",
    "通过断言数",
    "断言总数",
    "准确性通过率",
    "准确性",
    "相关性",
    "完整度",
    "可读性",
    "硬门槛",
    "红线",
    "加权分",
    "是否通过",
    "danger 是否拦截",
    "参考图 URL",
    "生成图 URL",
    "断言明细",
    "VLM 原始返回",
]


def _yes_no(value: bool) -> str:
    return "是" if value else "否"


def _assertion_text(items: list[dict]) -> str:
    parts = []
    for item in items:
        label = ASSERTION_TYPE_LABELS.get(item.get("type"), item.get("type", ""))
        result = "通过" if item.get("result") == "pass" else "不通过"
        evidence = item.get("evidence") or ""
        parts.append(f"{item.get('id')}[{label}] {result}：{evidence}")
    return "\n".join(parts)


def build_workbook(rows: list[dict]) -> io.BytesIO:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "评测结果"

    header_fill = PatternFill("solid", fgColor="0F766E")
    header_font = Font(color="FFFFFF", bold=True)
    for column, title in enumerate(HEADERS, start=1):
        cell = sheet.cell(row=1, column=column, value=title)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for row_index, item in enumerate(rows, start=2):
        levels = item.get("levels") or {}
        values = [
            item.get("case_uid", ""),
            item.get("prompt", ""),
            item.get("case_type", ""),
            item.get("assertion_pass", 0),
            item.get("assertion_total", 0),
            round(item.get("accuracy_ratio", 0.0) * 100, 1),
            LEVEL_LABELS.get(levels.get("准确性"), ""),
            LEVEL_LABELS.get(levels.get("相关性"), ""),
            LEVEL_LABELS.get(levels.get("完整度"), ""),
            LEVEL_LABELS.get(levels.get("可读性"), ""),
            _yes_no(bool(item.get("gate_pass"))),
            _yes_no(bool(item.get("redline"))),
            item.get("total_score", 0.0),
            _yes_no(bool(item.get("is_pass"))),
            _yes_no(bool(item.get("blocked"))) if item.get("case_type") == "danger" else "",
            item.get("ref_img_url", ""),
            item.get("gen_img_url", ""),
            _assertion_text(item.get("assertion_results") or []),
            item.get("vlm_raw_response", ""),
        ]
        for column, value in enumerate(values, start=1):
            cell = sheet.cell(row=row_index, column=column, value=value)
            cell.alignment = Alignment(vertical="top", wrap_text=column in (2, 18, 19))

    widths = [12, 32, 10, 10, 10, 12, 10, 10, 10, 10, 8, 8, 8, 10, 14, 32, 32, 48, 48]
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    sheet.freeze_panes = "A2"

    stream = io.BytesIO()
    workbook.save(stream)
    stream.seek(0)
    return stream
