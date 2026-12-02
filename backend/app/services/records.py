"""结果序列化：数据库行 → 前端契约字段。"""

from __future__ import annotations

import json

from ..judge import normalize_assertions
from ..models import TestCase, TestResult


def fmt_dt(value) -> str:
    return value.strftime("%Y-%m-%d %H:%M:%S") if value else ""


def load_json(text: str | None, default):
    if not text:
        return default
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return default
    return data if isinstance(data, type(default)) else default


def assertion_plan(case: TestCase | None) -> list[dict]:
    if case is None:
        return []
    try:
        return normalize_assertions(case.assertions, case.case_type)
    except ValueError:
        return []


def assertion_detail(result: TestResult, case: TestCase | None) -> list[dict]:
    stored = load_json(result.assertions_raw, [])
    if stored:
        return stored
    return [
        {**item, "result": "fail", "evidence": "尚未判定"}
        for item in assertion_plan(case)
    ]


def result_to_dict(result: TestResult, case: TestCase | None) -> dict:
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
