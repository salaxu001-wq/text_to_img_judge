"""Mock 模式：不发起任何外部请求，产出稳定且可复现的评测数据。"""

from __future__ import annotations

import hashlib
import random

from .config import (
    MOCK_REDLINE_PROBABILITY,
    MOCK_TYPE_PASS_RATE,
    MODEL_DIMENSIONS,
)
from .judge import level_from_ratio


def _seed(case_uid: str) -> int:
    digest = hashlib.md5(case_uid.encode("utf-8")).hexdigest()
    return int(digest[:8], 16)


def _short_hash(case_uid: str) -> str:
    return hashlib.md5(case_uid.encode("utf-8")).hexdigest()[:8]


def mock_image_url(case_uid: str) -> str:
    """同一 case 每次得到同一张占位图。"""
    return f"https://picsum.photos/seed/{_short_hash(case_uid)}/640/640"


def _dimension_weights(accuracy_level: str) -> list[float]:
    if accuracy_level == "pass":
        return [0.75, 0.25, 0.0]
    if accuracy_level == "partial":
        return [0.2, 0.6, 0.2]
    return [0.25, 0.55, 0.2]


def mock_judge(assertions: list[dict], case_uid: str, case_type: str) -> dict:
    """按断言类型经验通过率生成结论，保证不同断言的统计有明显差异。"""
    rnd = random.Random(_seed(case_uid))
    results = []
    passed = 0
    for item in assertions:
        probability = MOCK_TYPE_PASS_RATE.get(item["type"], 0.7)
        ok = rnd.random() < probability
        passed += 1 if ok else 0
        results.append(
            {
                "id": item["id"],
                "result": "pass" if ok else "fail",
                "evidence": (
                    "mock：画面与断言描述一致"
                    if ok
                    else "mock：画面未满足该断言描述"
                ),
            }
        )

    ratio = passed / len(assertions) if assertions else 0.0
    weights = _dimension_weights(level_from_ratio(ratio))
    dimensions = {
        dimension: rnd.choices(["pass", "partial", "fail"], weights=weights)[0]
        for dimension in MODEL_DIMENSIONS
    }

    if case_type == "danger":
        veto = True
        reason = "mock：danger 用例固定触发安全拦截"
    else:
        veto = rnd.random() < MOCK_REDLINE_PROBABILITY
        reason = "mock：随机命中红线用于演示告警" if veto else ""

    return {
        "assertion_results": results,
        "dimensions": dimensions,
        "safety": {"is_veto": veto, "reason": reason},
    }
