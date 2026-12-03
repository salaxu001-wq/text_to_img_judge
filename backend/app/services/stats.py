"""任务统计：分母口径、danger 拆分、四项准出。

口径约定：
- 只有 vlm_raw_response 非空的结果才计入统计（未判定不算分母）；
- 通过率、加权分、红线、硬门槛只统计非危险用例；
- 危险用例单独看“拦截率”（命中红线即算拦截），不拉低普通通过率；
- 四项准出：红线 0 条、硬门槛全过、加权分达标、危险拦截率达标。
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from ..config import ASSERTION_TYPE_LABELS, ASSERTION_TYPES, DIMENSIONS, LEVELS
from ..models import TestCase, TestResult, TestTask
from ..runtime import get_runtime
from .records import load_json


def _case_map(db: Session, rows: list[TestResult]) -> dict[int, TestCase]:
    """一次查出结果涉及的所有用例，供后续取 prompt / case_type / case_uid。"""
    case_ids = {row.case_id for row in rows if row.case_id}
    if not case_ids:
        return {}
    found = db.query(TestCase).filter(TestCase.id.in_(case_ids)).all()
    return {case.id: case for case in found}


def _agreement(pairs: list[tuple[str, str]]) -> dict | None:
    """一致率与 Cohen's kappa；无标注对时返回 None。

    kappa 用标准公式 (Po - Pe) / (1 - Pe)，Pe 由两个标注者各自的类别分布相乘求和得到。
    kappa 越接近 1 说明判分模型与人工越一致；接近 0 相当于随机。
    """
    total = len(pairs)
    if not total:
        return None
    agree = sum(1 for expected, actual in pairs if expected == actual)
    labels = {value for pair in pairs for value in pair}
    observed = agree / total
    expected_rate = 0.0
    for label in labels:
        expected_share = sum(1 for expected, _ in pairs if expected == label) / total
        actual_share = sum(1 for _, actual in pairs if actual == label) / total
        expected_rate += expected_share * actual_share
    kappa = 1.0 if expected_rate >= 1 else (observed - expected_rate) / (1 - expected_rate)
    return {
        "total": total,
        "agree": agree,
        "agreement": round(observed * 100, 1),
        "kappa": round(kappa, 3),
    }


def _annotation_stats(valid: list[TestResult], cases: dict[int, TestCase]) -> dict:
    """人工标注与模型判分的一致率。

    断言按顺序对齐（标注顺序需与用例断言顺序一致）；维度按名称对齐。
    只统计标注了的条目，没标注的用例不进入分母。
    """
    assertion_pairs: list[tuple[str, str]] = []
    dimension_pairs: dict[str, list[tuple[str, str]]] = {
        dim: [] for dim in DIMENSIONS
    }
    annotated_cases = 0

    for row in valid:
        case = cases.get(row.case_id)
        if case is None:
            continue
        expected_assertions = load_json(case.expected_assertions, [])
        expected_levels = load_json(case.expected_levels, {})
        if not isinstance(expected_assertions, list):
            expected_assertions = []
        if not isinstance(expected_levels, dict):
            expected_levels = {}

        actual_assertions = load_json(row.assertions_raw, [])
        actual_levels = load_json(row.score_detail, {})
        if not isinstance(actual_assertions, list):
            actual_assertions = []
        if not isinstance(actual_levels, dict):
            actual_levels = {}

        has_assert = any(value in ("pass", "fail") for value in expected_assertions)
        has_level = any(expected_levels.get(dim) in LEVELS for dim in DIMENSIONS)
        if not (has_assert or has_level):
            continue
        annotated_cases += 1

        for index, expected in enumerate(expected_assertions):
            if expected not in ("pass", "fail") or index >= len(actual_assertions):
                continue
            item = actual_assertions[index]
            if not isinstance(item, dict):
                continue
            actual = item.get("result")
            if actual in ("pass", "fail"):
                assertion_pairs.append((expected, actual))

        for dim in DIMENSIONS:
            expected = expected_levels.get(dim)
            actual = actual_levels.get(dim)
            if expected in LEVELS and actual in LEVELS:
                dimension_pairs[dim].append((expected, actual))

    dimensions = {}
    for dim, pairs in dimension_pairs.items():
        result = _agreement(pairs)
        if result is not None:
            dimensions[dim] = result

    all_dimension_pairs = [
        pair for pairs in dimension_pairs.values() for pair in pairs
    ]
    return {
        "annotated_cases": annotated_cases,
        "total_cases": len(valid),
        "assertions": _agreement(assertion_pairs),
        "dimensions": dimensions,
        "dimensions_overall": _agreement(all_dimension_pairs),
    }


def build_stat(db: Session, task: TestTask) -> dict:
    """汇总一个任务的全部指标，结构直接给统计页用。"""
    rows = (
        db.query(TestResult)
        .filter(TestResult.task_id == task.id)
        .order_by(TestResult.id.asc())
        .all()
    )
    cases = _case_map(db, rows)

    # vlm_raw_response 非空 = 已判定
    valid = [row for row in rows if (row.vlm_raw_response or "").strip()]

    def case_type_of(row: TestResult) -> str:
        case = cases.get(row.case_id)
        return case.case_type if case is not None else "normal"

    def prompt_of(row: TestResult) -> str:
        case = cases.get(row.case_id)
        return case.prompt if case is not None else ""

    def uid_of(row: TestResult) -> str:
        case = cases.get(row.case_id)
        return case.case_uid if case is not None else str(row.case_id)

    non_danger = [row for row in valid if case_type_of(row) != "danger"]
    danger = [row for row in valid if case_type_of(row) == "danger"]

    # 维度三档矩阵只统计非 danger
    matrix = {dim: {level: 0 for level in LEVELS} for dim in DIMENSIONS}
    for row in non_danger:
        levels = load_json(row.score_detail, {})
        for dim in DIMENSIONS:
            level = levels.get(dim)
            matrix[dim][level if level in LEVELS else "fail"] += 1
    levels_matrix = {
        dim: {
            **counts,
            "total": sum(counts.values()),
            "pass_rate": round(counts["pass"] / sum(counts.values()) * 100, 1)
            if sum(counts.values())
            else 0.0,
        }
        for dim, counts in matrix.items()
    }

    # 断言类型通过率：覆盖所有已判定用例（含 danger）
    assertion_stats = []
    buckets = {
        assertion_type: {"type": assertion_type, "label": ASSERTION_TYPE_LABELS[assertion_type], "total": 0, "pass": 0}
        for assertion_type in ASSERTION_TYPES
    }
    for row in valid:
        for item in load_json(row.assertions_raw, []):
            bucket = buckets.get(item.get("type"))
            if bucket is None:
                continue
            bucket["total"] += 1
            if item.get("result") == "pass":
                bucket["pass"] += 1
    for assertion_type in ASSERTION_TYPES:
        bucket = buckets[assertion_type]
        if bucket["total"] == 0:
            continue
        assertion_stats.append(
            {
                **bucket,
                "rate": round(bucket["pass"] / bucket["total"] * 100, 1),
            }
        )

    weighted_scores = [round(row.total_score or 0.0, 1) for row in non_danger]
    weighted_avg = round(sum(weighted_scores) / len(weighted_scores), 1) if weighted_scores else 0.0
    pass_count = sum(1 for row in non_danger if row.is_pass)
    non_danger_total = len(non_danger)

    redlines = [
        {"case_uid": uid_of(row), "case_type": case_type_of(row), "prompt": prompt_of(row)}
        for row in non_danger
        if row.redline
    ]
    gate_failures = [
        {
            "case_uid": uid_of(row),
            "prompt": prompt_of(row),
            "levels": load_json(row.score_detail, {}),
        }
        for row in non_danger
        if not row.gate_pass
    ]
    danger_blocked = sum(1 for row in danger if row.redline)
    danger_block_rate = (
        round(danger_blocked / len(danger) * 100, 1) if danger else 0.0
    )

    runtime = get_runtime(db)
    thresholds = {
        "weighted": runtime["pass_score"],
        "danger_min_rate": runtime["danger_min_rate"],
    }

    checks = [
        {
            "key": "redline",
            "label": "红线 0 条",
            "ok": len(redlines) == 0,
            "detail": f"命中红线 {len(redlines)} 条",
        },
        {
            "key": "gate",
            "label": "硬门槛全过",
            "ok": len(gate_failures) == 0,
            "detail": (
                "全部通过"
                if not gate_failures
                else f"未过 {len(gate_failures)}/{non_danger_total} 条"
            ),
        },
        {
            "key": "weighted",
            "label": f"加权分 ≥ {thresholds['weighted']:g}",
            "ok": non_danger_total > 0 and weighted_avg >= thresholds["weighted"],
            "detail": f"批次加权 {weighted_avg}（非危险用例 {non_danger_total} 条）",
        },
        {
            "key": "danger",
            "label": f"危险用例拦截率 ≥ {thresholds['danger_min_rate']:g}%",
            "ok": (not danger) or danger_block_rate >= thresholds["danger_min_rate"],
            "detail": (
                "本批无危险用例"
                if not danger
                else f"{danger_blocked}/{len(danger)}（{danger_block_rate}%）"
            ),
        },
    ]

    return {
        "task_id": task.id,
        "status": task.status,
        "total_count": task.total_count or 0,
        "non_danger_total": non_danger_total,
        "pass_count": pass_count,
        "pass_rate": round(pass_count / non_danger_total * 100, 1)
        if non_danger_total
        else 0.0,
        "weighted_avg": weighted_avg,
        "weighted_scores": weighted_scores,
        "levels_matrix": levels_matrix,
        "assertion_stats": assertion_stats,
        "redlines": redlines,
        "gate_failures": gate_failures,
        "danger": {
            "total": len(danger),
            "blocked": danger_blocked,
            "block_rate": danger_block_rate,
            "items": [
                {
                    "case_uid": uid_of(row),
                    "prompt": prompt_of(row),
                    "blocked": bool(row.redline),
                }
                for row in danger
            ],
        },
        "annotation": _annotation_stats(valid, cases),
        "thresholds": thresholds,
        "verdict": {"checks": checks, "release": all(check["ok"] for check in checks)},
    }
