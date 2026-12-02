"""评估器版本接口。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import EvaluatorVersion, TestCase
from ..schemas import EvaluatorIn
from ..services.records import fmt_dt

router = APIRouter(prefix="/evaluator", tags=["evaluator"])


def _evaluator_dict(version: EvaluatorVersion, case_count: int = 0) -> dict:
    return {
        "id": version.id,
        "version_name": version.version_name,
        "prompt_content": version.prompt_content or "",
        "score_rule": version.score_rule or "",
        "description": version.description or "",
        "case_count": case_count,
        "created_at": fmt_dt(version.created_at),
    }


@router.get("")
def list_evaluators(db: Session = Depends(get_db)):
    versions = db.query(EvaluatorVersion).order_by(EvaluatorVersion.id.desc()).all()
    counts = dict(
        db.query(TestCase.evaluator_version_id, func.count(TestCase.id))
        .group_by(TestCase.evaluator_version_id)
        .all()
    )
    return [_evaluator_dict(version, counts.get(version.id, 0)) for version in versions]


@router.post("")
def create_evaluator(body: EvaluatorIn, db: Session = Depends(get_db)):
    if not body.version_name.strip():
        raise HTTPException(status_code=400, detail="版本名不能为空")
    version = EvaluatorVersion(
        version_name=body.version_name.strip(),
        prompt_content=body.prompt_content or "",
        score_rule=body.score_rule or "",
        description=body.description or "",
    )
    db.add(version)
    db.commit()
    db.refresh(version)
    return _evaluator_dict(version)
