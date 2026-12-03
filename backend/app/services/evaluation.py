"""后台串行评测：逐条生图、打分、判定并落库。"""

from __future__ import annotations

import json
import logging

from ..clients import call_gen_image, call_vlm_judge
from ..database import SessionLocal
from ..judge import assertions_to_text, build_verdict, normalize_assertions
from ..mockgen import mock_image_url, mock_judge
from ..models import ApiConfig, EvaluatorVersion, TestCase, TestResult, TestTask
from ..runtime import get_runtime, resolve_api

logger = logging.getLogger("eval.task")


def _raw_text(payload) -> str:
    if isinstance(payload, str):
        return payload
    return json.dumps(payload, ensure_ascii=False)


def _persist(
    result: TestResult,
    plan: list[dict],
    verdict: dict,
    gen_url: str,
    raw_text: str,
) -> None:
    detail = [
        {**plan_item, "result": outcome["result"], "evidence": outcome["evidence"]}
        for plan_item, outcome in zip(plan, verdict["assertions"])
    ]
    result.gen_img_url = gen_url
    result.score_detail = json.dumps(verdict["levels"], ensure_ascii=False)
    result.assertions_raw = json.dumps(detail, ensure_ascii=False)
    result.assertion_total = verdict["assertion_total"]
    result.assertion_pass = verdict["assertion_pass"]
    result.accuracy_ratio = verdict["accuracy_ratio"]
    result.total_score = verdict["weighted"]
    result.gate_pass = verdict["gate_pass"]
    result.redline = verdict["redline"]
    result.is_pass = verdict["is_pass"]
    result.vlm_raw_response = raw_text


def run_task(task_id: int) -> None:
    """由 BackgroundTasks 调用；任何一条用例异常都会让整个任务标记失败。"""
    db = SessionLocal()
    try:
        task = db.get(TestTask, task_id)
        if task is None:
            return
        task.status = "running"
        task.error_message = ""
        task.pass_count = 0
        db.commit()

        mock_mode = get_runtime(db)["mock_mode"]
        evaluator = db.get(EvaluatorVersion, task.evaluator_version_id)
        if evaluator is None:
            raise RuntimeError("评估器版本不存在")
        model_config: ApiConfig | None = resolve_api(db, task.model_id, "t2i")
        vlm_config: ApiConfig | None = resolve_api(db, task.vlm_id, "vlm")

        placeholders = (
            db.query(TestResult)
            .filter(TestResult.task_id == task_id)
            .order_by(TestResult.id.asc())
            .all()
        )

        for row in placeholders:
            case = db.get(TestCase, row.case_id)
            if case is None:
                raise RuntimeError(f"用例 {row.case_id} 已被删除，请重建任务")

            plan = normalize_assertions(case.assertions, case.case_type)

            fixed_mode = (
                not mock_mode
                and model_config is not None
                and (model_config.result_mode or "direct") == "fixed"
            )

            if mock_mode:
                gen_url = mock_image_url(case.case_uid)
            elif fixed_mode:
                gen_url = (case.fixed_img_url or case.ref_img_url or "").strip()
                if not gen_url:
                    raise RuntimeError(
                        f"用例 {case.case_uid} 未配置固定生成图，也没有参考图"
                    )
            else:
                if model_config is None:
                    raise RuntimeError("请先配置被测模型")
                gen_url = call_gen_image(case.prompt, case.case_uid, model_config)["url"]

            if mock_mode:
                judge_output = mock_judge(plan, case.case_uid, case.case_type)
            else:
                if vlm_config is None:
                    raise RuntimeError("请先配置打分接口")
                judge_output = call_vlm_judge(
                    evaluator.prompt_content or "",
                    evaluator.score_rule or "",
                    case.prompt,
                    case.case_uid,
                    assertions_to_text(plan),
                    case.ref_img_url or "",
                    gen_url,
                    case.case_type,
                    vlm_config,
                )

            verdict = build_verdict(plan, judge_output, case.case_type)
            _persist(row, plan, verdict, gen_url, _raw_text(judge_output))
            if verdict["is_pass"]:
                task.pass_count = (task.pass_count or 0) + 1
            db.commit()

        task.status = "finish"
        db.commit()
    except Exception as exc:  # noqa: BLE001 - 单点失败要落到任务状态上
        logger.exception("任务 %s 评测失败", task_id)
        db.rollback()
        task = db.get(TestTask, task_id)
        if task is not None:
            task.status = "failed"
            task.error_message = f"{type(exc).__name__}: {exc}"[:500]
            db.commit()
    finally:
        db.close()
