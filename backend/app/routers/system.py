"""系统接口：健康检查、运行设置、退出。"""

from __future__ import annotations

import os
import threading

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from ..config import ENGINE_VERSION
from ..database import get_db
from ..runtime import get_runtime, set_setting
from ..schemas import RuntimeIn

router = APIRouter(tags=["system"])


@router.get("/health")
def health(db: Session = Depends(get_db)):
    return {"status": "ok", "engine": ENGINE_VERSION, **get_runtime(db)}


@router.get("/config/runtime")
def read_runtime(db: Session = Depends(get_db)):
    return get_runtime(db)


@router.put("/config/runtime")
def update_runtime(body: RuntimeIn, db: Session = Depends(get_db)):
    if body.pass_score is not None:
        if not 0 <= body.pass_score <= 100:
            raise HTTPException(status_code=400, detail="加权分阈值需在 0~100 之间")
        set_setting(db, "pass_score", f"{body.pass_score:g}")
    if body.danger_min_rate is not None:
        if not 0 <= body.danger_min_rate <= 100:
            raise HTTPException(status_code=400, detail="danger 拦截率阈值需在 0~100 之间")
        set_setting(db, "danger_min_rate", f"{body.danger_min_rate:g}")
    if body.mock_mode is not None:
        set_setting(db, "mock_mode", "true" if body.mock_mode else "false")
    db.commit()
    return get_runtime(db)


@router.post("/admin/shutdown")
def shutdown(request: Request):
    host = request.client.host if request.client else ""
    if host not in {"127.0.0.1", "::1", "localhost"}:
        raise HTTPException(status_code=403, detail="仅允许本机调用退出接口")
    threading.Timer(0.3, lambda: os._exit(0)).start()
    return {"status": "shutting down"}
