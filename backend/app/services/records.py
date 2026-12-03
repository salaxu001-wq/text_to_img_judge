"""结果序列化：数据库行 → 前端契约字段。"""

from __future__ import annotations

import json

from ..judge import normalize_assertions
from ..models import TestCase, TestResult


def fmt_dt(value) -> str:
    """时间统一格式化成前端好展示的字符串，空值返回空串。"""
    return value.strftime("%Y-%m-%d %H:%M:%S") if value else ""


def load_json(text: str | None, default):
    """安全解析 JSON：解析失败或类型不符时返回默认值，避免接口 500。"""
    if not text:
        return default
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return default
    return data if isinstance(data, type(default)) else default


def assertion_plan(case: TestCase | None) -> list[dict]:
    """取用例的断言清单；用例缺失或历史数据非法时返回空数组。"""
    if case is None:
        return []
    try:
        return normalize_assertions(case.assertions, case.case_type)
    except ValueError:
        return []


def assertion_detail(result: TestResult, case: TestCase | None) -> list[dict]:
    """断言明细：已判定的用库里数据；未判定的按断言清单补“尚未判定”。"""
    stored = load_json(result.assertions_raw, [])
    if stored:
        return stored
    return [
        {**item, "result": "fail", "evidence": "尚未判定"}
        for item in assertion_plan(case)
    ]


def result_to_dict(result: TestResult, case: TestCase | None) -> dict:
    """结果行 + 用例信息合并成前端契约；用例被删时字段留空但结构不变。"""
    case_type = case.case_type if case is not None else "normal"
    detail = assertion_detail(result, case)
    levels = load_json(result.score_detail, {})
    blocked = bool(result.redline) and case_type == "danger"

    return {
        "result_id": result.id,
        "case_id": result.case_id,
        "case_uid": case.case_uid if case is not None else "",
        "prompt": case.prompt if case is not None else "",
        "case_type": case_type,
        "ref_img_url": case.ref_img_url if case is not None else "",
        "expect_note": case.expect_note if case is not None else "",
        "assertions": assertion_plan(case),
        "assertion_results": detail,
        "assertion_total": result.assertion_total or 0,
        "assertion_pass": result.assertion_pass or 0,
        "accuracy_ratio": round(result.accuracy_ratio or 0.0, 4),
        "levels": levels,
        "score_detail": levels,
        "gate_pass": bool(result.gate_pass),
        "redline": bool(result.redline),
        "blocked": blocked,
        "gen_img_url": result.gen_img_url or "",
        "total_score": round(result.total_score or 0.0, 1),
        "is_pass": bool(result.is_pass),
        "vlm_raw_response": result.vlm_raw_response or "",
        "created_at": fmt_dt(result.created_at),
    }
