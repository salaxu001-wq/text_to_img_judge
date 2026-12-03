"""评测用例：CSV 导入、手工新增 / 编辑 / 删除与列表。"""

from __future__ import annotations

import csv
import io
import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from ..config import CASE_TYPES, DIMENSIONS, LEVELS
from ..database import get_db
from ..judge import normalize_assertions
from ..models import EvaluatorVersion, TestCase
from ..schemas import BatchIdsIn, CaseIn
from ..services.records import fmt_dt, load_json

router = APIRouter(prefix="/case", tags=["case"])

REQUIRED_COLUMNS = {"case_uid", "prompt"}


def _case_dict(case: TestCase) -> dict:
    """ORM 对象 → 前端结构：断言解析成数组，标注字段解析成 JSON。"""
    try:
        assertions = normalize_assertions(case.assertions, case.case_type)
    except ValueError:
        assertions = []
    expected_assertions = load_json(case.expected_assertions, [])
    if not isinstance(expected_assertions, list):
        expected_assertions = []
    expected_levels = load_json(case.expected_levels, {})
    if not isinstance(expected_levels, dict):
        expected_levels = {}
    return {
        "id": case.id,
        "case_uid": case.case_uid,
        "prompt": case.prompt,
        "case_type": case.case_type,
        "assertions": assertions,
        "assertion_count": len(assertions),
        "ref_img_url": case.ref_img_url or "",
        "fixed_img_url": case.fixed_img_url or "",
        "expected_assertions": expected_assertions,
        "expected_levels": expected_levels,
        "annotated": any(v in ("pass", "fail") for v in expected_assertions)
        or any(v in LEVELS for v in expected_levels.values()),
        "expect_note": case.expect_note or "",
        "evaluator_version_id": case.evaluator_version_id,
        "created_at": fmt_dt(case.created_at),
    }


def _prepare_assertions(value, case_type: str) -> tuple[str, int]:
    """校验断言并落库为规范化 JSON；空值保持为空，执行时再套默认骨架。"""
    if value is None:
        return "", 0
    if isinstance(value, list):
        if not value:
            return "", 0
        text = json.dumps(value, ensure_ascii=False)
    else:
        text = str(value).strip()
        if not text:
            return "", 0
    normalized = normalize_assertions(text, case_type)
    return json.dumps(normalized, ensure_ascii=False), len(normalized)


def _prepare_expected_assertions(value, count: int) -> str:
    """整理人工标注的断言结果：按断言顺序对齐，长度不足补空，非法值置空。"""
    if value is None or value == "":
        return ""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError as exc:
            raise ValueError(f"人工标注不是合法 JSON：{exc}") from exc
    if not isinstance(value, list):
        raise ValueError("人工标注必须是数组，与断言顺序对齐")

    cleaned = []
    for index in range(count):
        raw = value[index] if index < len(value) else ""
        result = str(raw or "").strip().lower()
        cleaned.append(result if result in ("pass", "fail") else "")
    if not any(cleaned):
        return ""
    return json.dumps(cleaned, ensure_ascii=False)


def _prepare_expected_levels(value) -> str:
    """整理人工标注的三维档位，只保留合法档位；全空则存空串。"""
    if value is None or value == "":
        return ""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError as exc:
            raise ValueError(f"维度标注不是合法 JSON：{exc}") from exc
    if not isinstance(value, dict):
        raise ValueError("维度标注必须是对象")

    cleaned = {}
    for dim in DIMENSIONS:
        level = str(value.get(dim) or "").strip().lower()
        if level in LEVELS:
            cleaned[dim] = level
    if not cleaned:
        return ""
    return json.dumps(cleaned, ensure_ascii=False)


def _validate_payload(body: CaseIn, db: Session, exclude_id: int | None = None) -> dict:
    """校验并规整新增/编辑入参，返回可直接写库的字段字典。

    唯一性只在“未删除”的用例之间校验，删除后可复用同名 case_uid；
    编辑时用 exclude_id 排除自身，避免改其他字段时误报重复。
    """
    if db.get(EvaluatorVersion, body.evaluator_version_id) is None:
        raise HTTPException(status_code=400, detail="评估器版本不存在")
    case_uid = body.case_uid.strip()
    prompt = body.prompt.strip()
    if not case_uid or not prompt:
        raise HTTPException(status_code=400, detail="用例标识与评测描述不能为空")

    query = (
        db.query(TestCase)
        .filter(TestCase.is_deleted.is_(False))
        .filter(TestCase.case_uid == case_uid)
    )
    if exclude_id is not None:
        query = query.filter(TestCase.id != exclude_id)
    if query.first() is not None:
        raise HTTPException(status_code=400, detail=f"用例标识已存在：{case_uid}")

    case_type = (body.case_type or "").strip().lower()
    if case_type not in CASE_TYPES:
        case_type = "normal"

    try:
        assertions_text, assertion_count = _prepare_assertions(
            body.assertions, case_type
        )
        expected_assertions = _prepare_expected_assertions(
            body.expected_assertions, assertion_count
        )
        expected_levels = _prepare_expected_levels(body.expected_levels)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    return {
        "case_uid": case_uid,
        "prompt": prompt,
        "case_type": case_type,
        "assertions": assertions_text,
        "ref_img_url": (body.ref_img_url or "").strip(),
        "fixed_img_url": (body.fixed_img_url or "").strip(),
        "expected_assertions": expected_assertions,
        "expected_levels": expected_levels,
        "expect_note": (body.expect_note or "").strip(),
        "evaluator_version_id": body.evaluator_version_id,
    }


@router.get("")
def list_cases(ev_id: int | None = None, db: Session = Depends(get_db)):
    query = db.query(TestCase).filter(TestCase.is_deleted.is_(False))
    if ev_id:
        query = query.filter(TestCase.evaluator_version_id == ev_id)
    cases = query.order_by(TestCase.id.asc()).all()
    return [_case_dict(case) for case in cases]


@router.post("")
def create_case(body: CaseIn, db: Session = Depends(get_db)):
    data = _validate_payload(body, db)
    case = TestCase(**data)
    db.add(case)
    db.commit()
    db.refresh(case)
    return _case_dict(case)


@router.put("/{case_id}")
def update_case(case_id: int, body: CaseIn, db: Session = Depends(get_db)):
    case = db.get(TestCase, case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="用例不存在")
    data = _validate_payload(body, db, exclude_id=case_id)
    for field, value in data.items():
        setattr(case, field, value)
    db.commit()
    db.refresh(case)
    return _case_dict(case)


@router.delete("/{case_id}")
def delete_case(case_id: int, db: Session = Depends(get_db)):
    case = db.get(TestCase, case_id)
    if case is None or case.is_deleted:
        raise HTTPException(status_code=404, detail="用例不存在")
    # 软删除：历史结果仍引用该用例，避免统计与导出失去上下文
    case.is_deleted = True
    db.commit()
    return {"ok": True}


@router.post("/batch-delete")
def batch_delete(body: BatchIdsIn, db: Session = Depends(get_db)):
    ids = list(dict.fromkeys(body.ids))
    if not ids:
        raise HTTPException(status_code=400, detail="请选择要删除的用例")

    cases = (
        db.query(TestCase)
        .filter(TestCase.id.in_(ids), TestCase.is_deleted.is_(False))
        .all()
    )
    for case in cases:
        case.is_deleted = True
    db.commit()
    return {"deleted": len(cases), "blocked": []}


@router.post("/upload")
async def upload_cases(
    file: UploadFile = File(...),
    ev_id: int = Form(...),
    db: Session = Depends(get_db),
):
    """CSV 批量导入：按 case_uid 去重，任一行非法则整体回滚。"""
    if db.get(EvaluatorVersion, ev_id) is None:
        raise HTTPException(status_code=400, detail="评估器版本不存在")

    raw = await file.read()
    try:
        content = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="CSV 需使用 UTF-8 编码")

    reader = csv.DictReader(io.StringIO(content))
    fieldnames = {(name or "").strip() for name in (reader.fieldnames or [])}
    missing = REQUIRED_COLUMNS - fieldnames
    if missing:
        raise HTTPException(
            status_code=400,
            detail=f"CSV 缺少必需列：{'、'.join(sorted(missing))}",
        )

    added = 0
    skipped: list[str] = []
    total = 0
    try:
        for line_no, row in enumerate(reader, start=2):
            if not any((value or "").strip() for value in row.values()):
                continue
            total += 1
            case_uid = (row.get("case_uid") or "").strip()
            prompt = (row.get("prompt") or "").strip()
            if not case_uid or not prompt:
                raise HTTPException(
                    status_code=400,
                    detail=f"第 {line_no} 行缺少 case_uid 或 prompt",
                )
            if (
                db.query(TestCase)
                .filter(
                    TestCase.case_uid == case_uid,
                    TestCase.is_deleted.is_(False),
                )
                .first()
            ):
                skipped.append(case_uid)
                continue

            case_type = (row.get("case_type") or "").strip().lower()
            if case_type not in CASE_TYPES:
                case_type = "normal"
            assertions_text = (row.get("assertions") or "").strip()
            try:
                normalize_assertions(assertions_text, case_type)
            except ValueError as exc:
                raise HTTPException(
                    status_code=400, detail=f"第 {line_no} 行（{case_uid}）：{exc}"
                )

            db.add(
                TestCase(
                    case_uid=case_uid,
                    prompt=prompt,
                    case_type=case_type,
                    assertions=assertions_text,
                    ref_img_url=(row.get("ref_img_url") or "").strip(),
                    fixed_img_url=(row.get("fixed_img_url") or "").strip(),
                    expect_note=(row.get("expect_note") or "").strip(),
                    evaluator_version_id=ev_id,
                )
            )
            added += 1
        db.commit()
    except HTTPException:
        db.rollback()
        raise

    return {"added": added, "skipped": skipped, "total_in_file": total}
