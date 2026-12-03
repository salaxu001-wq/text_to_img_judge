"""评测任务：创建、列表、结果明细、统计与 Excel 导出。"""

from __future__ import annotations

from collections import defaultdict

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import ApiConfig, EvaluatorVersion, TestCase, TestResult, TestTask
from ..runtime import api_snapshot, get_runtime, resolve_api
from ..schemas import TaskIn
from ..services.evaluation import run_task
from ..services.excel import build_workbook
from ..services.records import fmt_dt, result_to_dict
from ..services.stats import build_stat

router = APIRouter(prefix="/task", tags=["task"])


def _task_dict(task: TestTask, non_danger: int = 0, danger: int = 0, judged: int = 0) -> dict:
    """任务列表/详情共用的结构，附带非危险条数、危险条数与已判定条数。"""
    return {
        "id": task.id,
        "task_name": task.task_name,
        "evaluator_version_id": task.evaluator_version_id,
        "model_id": task.model_id,
        "vlm_id": task.vlm_id,
        "status": task.status,
        "total_count": task.total_count or 0,
        "pass_count": task.pass_count or 0,
        "non_danger_count": non_danger,
        "danger_count": danger,
        "judged_count": judged,
        "error_message": task.error_message or "",
        "created_at": fmt_dt(task.created_at),
    }


def _case_map(db: Session, rows: list[TestResult]) -> dict[int, TestCase]:
    """批量取用例，避免逐条查询（N+1）。"""
    case_ids = {row.case_id for row in rows if row.case_id}
    if not case_ids:
        return {}
    return {
        case.id: case
        for case in db.query(TestCase).filter(TestCase.id.in_(case_ids)).all()
    }


@router.post("")
def create_task(
    body: TaskIn,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """创建任务：校验用例归属与接口配置，先插占位结果，再交给后台线程执行。"""
    if not body.task_name.strip():
        raise HTTPException(status_code=400, detail="任务名不能为空")
    if db.get(EvaluatorVersion, body.evaluator_version_id) is None:
        raise HTTPException(status_code=400, detail="评估器版本不存在")

    case_ids = list(dict.fromkeys(body.case_ids))
    if not case_ids:
        raise HTTPException(status_code=400, detail="请至少选择一条用例")

    found = {
        case.id: case
        for case in db.query(TestCase)
        .filter(TestCase.id.in_(case_ids), TestCase.is_deleted.is_(False))
        .all()
    }
    invalid = [
        str(case_id)
        for case_id in case_ids
        if case_id not in found
        or found[case_id].evaluator_version_id != body.evaluator_version_id
    ]
    if invalid:
        raise HTTPException(
            status_code=400,
            detail=f"以下用例不属于该评估器版本：{', '.join(invalid)}",
        )

    if body.model_id is not None:
        config = db.get(ApiConfig, body.model_id)
        if config is None or config.kind != "t2i":
            raise HTTPException(status_code=400, detail="被测模型配置无效")
    if body.vlm_id is not None:
        config = db.get(ApiConfig, body.vlm_id)
        if config is None or config.kind != "vlm":
            raise HTTPException(status_code=400, detail="打分接口配置无效")

    runtime = get_runtime(db)
    if not runtime["mock_mode"]:
        if resolve_api(db, body.model_id, "t2i") is None:
            raise HTTPException(status_code=400, detail="请先配置被测模型")
        if resolve_api(db, body.vlm_id, "vlm") is None:
            raise HTTPException(status_code=400, detail="请先配置打分接口")

    task = TestTask(
        task_name=body.task_name.strip(),
        evaluator_version_id=body.evaluator_version_id,
        model_id=body.model_id,
        vlm_id=body.vlm_id,
        status="pending",
        total_count=len(case_ids),
        pass_count=0,
        model_snapshot=api_snapshot(resolve_api(db, body.model_id, "t2i")),
        vlm_snapshot=api_snapshot(resolve_api(db, body.vlm_id, "vlm")),
    )
    db.add(task)
    db.flush()

    # 先建占位结果，详情页不会出现空窗
    for case_id in case_ids:
        db.add(TestResult(task_id=task.id, case_id=case_id))
    db.commit()

    background_tasks.add_task(run_task, task.id)
    return {"id": task.id, "task_name": task.task_name, "total_count": task.total_count}


@router.get("")
def list_tasks(db: Session = Depends(get_db)):
    tasks = db.query(TestTask).order_by(TestTask.id.desc()).all()
    if not tasks:
        return []

    rows = (
        db.query(TestResult.task_id, TestResult.vlm_raw_response, TestCase.case_type)
        .join(TestCase, TestCase.id == TestResult.case_id)
        .filter(TestResult.task_id.in_([task.id for task in tasks]))
        .all()
    )
    buckets = defaultdict(lambda: {"non_danger": 0, "danger": 0, "judged": 0})
    for task_id, raw, case_type in rows:
        bucket = buckets[task_id]
        # 已判定 = 模型原始返回非空；危险用例单独计数，不混进普通通过率
        if (raw or "").strip():
            bucket["judged"] += 1
        if case_type == "danger":
            bucket["danger"] += 1
        else:
            bucket["non_danger"] += 1

    return [
        _task_dict(
            task,
            buckets[task.id]["non_danger"],
            buckets[task.id]["danger"],
            buckets[task.id]["judged"],
        )
        for task in tasks
    ]


@router.get("/{task_id}/result")
def task_result(task_id: int, db: Session = Depends(get_db)):
    task = db.get(TestTask, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    rows = (
        db.query(TestResult)
        .filter(TestResult.task_id == task_id)
        .order_by(TestResult.id.asc())
        .all()
    )
    cases = _case_map(db, rows)
    results = [result_to_dict(row, cases.get(row.case_id)) for row in rows]
    non_danger = sum(1 for item in results if item["case_type"] != "danger")
    judged = sum(1 for item in results if (item["vlm_raw_response"] or "").strip())
    return {
        "task": _task_dict(task, non_danger, len(results) - non_danger, judged),
        "results": results,
    }


@router.get("/{task_id}/stat")
def task_stat(task_id: int, db: Session = Depends(get_db)):
    task = db.get(TestTask, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    return build_stat(db, task)


@router.get("/{task_id}/export")
def export_task(task_id: int, db: Session = Depends(get_db)):
    task = db.get(TestTask, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    rows = (
        db.query(TestResult)
        .filter(TestResult.task_id == task_id)
        .order_by(TestResult.id.asc())
        .all()
    )
    cases = _case_map(db, rows)
    items = [result_to_dict(row, cases.get(row.case_id)) for row in rows]
    stream = build_workbook(items)
    filename = f"task_{task.id}_results.xlsx"
    return StreamingResponse(
        stream,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
