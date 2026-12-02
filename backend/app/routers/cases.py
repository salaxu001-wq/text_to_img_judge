"""评测用例：CSV 导入与列表。"""

from __future__ import annotations

import csv
import io

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from ..config import CASE_TYPES
from ..database import get_db
from ..judge import normalize_assertions
from ..models import EvaluatorVersion, TestCase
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


@router.get("")
def list_cases(ev_id: int | None = None, db: Session = Depends(get_db)):
    query = db.query(TestCase)
    if ev_id:
        query = query.filter(TestCase.evaluator_version_id == ev_id)
    cases = query.order_by(TestCase.id.asc()).all()
    return [_case_dict(case) for case in cases]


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
