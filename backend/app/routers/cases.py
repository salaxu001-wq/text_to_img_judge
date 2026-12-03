"""评测用例：CSV 导入、手工新增 / 编辑 / 删除与列表。"""

from __future__ import annotations

import csv
import io
import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from ..config import CASE_TYPES
from ..database import get_db
from ..judge import normalize_assertions
from ..models import EvaluatorVersion, TestCase, TestResult
from ..schemas import BatchIdsIn, CaseIn
from ..services.records import fmt_dt

router = APIRouter(prefix="/case", tags=["case"])

REQUIRED_COLUMNS = {"case_uid", "prompt"}


def _case_dict(case: TestCase) -> dict:
    try:
        assertions = normalize_assertions(case.assertions, case.case_type)
    except ValueError:
        assertions = []
    return {
        "id": case.id,
        "case_uid": case.case_uid,
        "prompt": case.prompt,
        "case_type": case.case_type,
        "assertions": assertions,
        "assertion_count": len(assertions),
        "ref_img_url": case.ref_img_url or "",
        "expect_note": case.expect_note or "",
        "evaluator_version_id": case.evaluator_version_id,
        "created_at": fmt_dt(case.created_at),
    }


def _prepare_assertions(value, case_type: str) -> str:
    """校验断言并落库为规范化 JSON；空值保持为空，执行时再套默认骨架。"""
    if value is None:
        return ""
    if isinstance(value, list):
        if not value:
            return ""
        text = json.dumps(value, ensure_ascii=False)
    else:
        text = str(value).strip()
        if not text:
            return ""
    normalized = normalize_assertions(text, case_type)
    return json.dumps(normalized, ensure_ascii=False)


def _validate_payload(body: CaseIn, db: Session, exclude_id: int | None = None) -> dict:
    if db.get(EvaluatorVersion, body.evaluator_version_id) is None:
        raise HTTPException(status_code=400, detail="评估器版本不存在")
    case_uid = body.case_uid.strip()
    prompt = body.prompt.strip()
    if not case_uid or not prompt:
        raise HTTPException(status_code=400, detail="case 标识与 prompt 不能为空")

    query = db.query(TestCase).filter(TestCase.case_uid == case_uid)
    if exclude_id is not None:
        query = query.filter(TestCase.id != exclude_id)
    if query.first() is not None:
        raise HTTPException(status_code=400, detail=f"case 标识已存在：{case_uid}")

    case_type = (body.case_type or "").strip().lower()
    if case_type not in CASE_TYPES:
        case_type = "normal"

    try:
        assertions_text = _prepare_assertions(body.assertions, case_type)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    return {
        "case_uid": case_uid,
        "prompt": prompt,
        "case_type": case_type,
        "assertions": assertions_text,
        "ref_img_url": (body.ref_img_url or "").strip(),
        "expect_note": (body.expect_note or "").strip(),
        "evaluator_version_id": body.evaluator_version_id,
    }


@router.get("")
def list_cases(ev_id: int | None = None, db: Session = Depends(get_db)):
    query = db.query(TestCase)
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
    if case is None:
        raise HTTPException(status_code=404, detail="用例不存在")
    if db.query(TestResult).filter(TestResult.case_id == case_id).first() is not None:
        raise HTTPException(status_code=400, detail="该用例已被任务引用，不能删除")
    db.delete(case)
    db.commit()
    return {"ok": True}


@router.post("/batch-delete")
def batch_delete(body: BatchIdsIn, db: Session = Depends(get_db)):
    ids = list(dict.fromkeys(body.ids))
    if not ids:
        raise HTTPException(status_code=400, detail="请选择要删除的用例")

    cases = db.query(TestCase).filter(TestCase.id.in_(ids)).all()
    used_ids = {
        row.case_id
        for row in db.query(TestResult.case_id)
        .filter(TestResult.case_id.in_(ids))
        .all()
    }
    deleted = 0
    blocked = []
    for case in cases:
        if case.id in used_ids:
            blocked.append(case.case_uid)
            continue
        db.delete(case)
        deleted += 1
    db.commit()
    return {"deleted": deleted, "blocked": blocked}


@router.post("/upload")
async def upload_cases(
    file: UploadFile = File(...),
    ev_id: int = Form(...),
    db: Session = Depends(get_db),
):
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
            if db.query(TestCase).filter(TestCase.case_uid == case_uid).first():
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
