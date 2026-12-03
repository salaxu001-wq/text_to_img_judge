"""外部接口配置的增删改查与连通性探测。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..clients import ping_api
from ..database import get_db
from ..models import ApiConfig
from ..runtime import get_runtime
from ..schemas import ApiConfigIn

router = APIRouter(prefix="/config", tags=["api-config"])

API_KINDS = ("t2i", "vlm")


def _api_dict(config: ApiConfig) -> dict:
    """整行转字典（含 api_key，仅本机设置页使用；任务快照会剔除）。"""
    return {column.name: getattr(config, column.name) for column in config.__table__.columns}


def _clear_other_defaults(db: Session, config: ApiConfig) -> None:
    """同类型只能有一个默认配置。"""
    db.query(ApiConfig).filter(
        ApiConfig.kind == config.kind, ApiConfig.id != config.id
    ).update({"is_default": False})


def _validate(body: ApiConfigIn) -> None:
    """入参校验：类型、必填项、取图方式与轮询必填地址。"""
    if body.kind not in API_KINDS:
        raise HTTPException(status_code=400, detail="kind 只能是 t2i 或 vlm")
    if not body.name.strip():
        raise HTTPException(status_code=400, detail="接口名称不能为空")
    if not body.api_url.strip():
        raise HTTPException(status_code=400, detail="接口地址不能为空")
    if (body.result_mode or "direct") not in ("direct", "poll", "fixed"):
        raise HTTPException(
            status_code=400, detail="取图方式只能是 direct、poll 或 fixed"
        )
    if (body.image_mode or "url") not in ("url", "base64"):
        raise HTTPException(
            status_code=400, detail="图片发送方式只能是 url 或 base64"
        )
    if body.kind == "t2i" and (body.result_mode or "direct") == "poll":
        if not (body.poll_url or "").strip():
            raise HTTPException(
                status_code=400, detail="轮询取图需要填写查询接口地址"
            )


def _apply_body(config: ApiConfig, body: ApiConfigIn) -> None:
    """把请求体字段整体覆盖到已有配置（整对象更新语义）。"""
    for field, value in body.model_dump().items():
        setattr(config, field, value)


@router.get("/apis")
def list_apis(
    kind: str | None = None,
    enabled: bool | None = None,
    db: Session = Depends(get_db),
):
    query = db.query(ApiConfig)
    if kind:
        query = query.filter(ApiConfig.kind == kind)
    if enabled is not None:
        query = query.filter(ApiConfig.enabled.is_(enabled))
    return [
        _api_dict(config)
        for config in query.order_by(ApiConfig.kind, ApiConfig.id).all()
    ]


@router.post("/api")
def create_api(body: ApiConfigIn, db: Session = Depends(get_db)):
    _validate(body)
    config = ApiConfig(**body.model_dump())
    db.add(config)
    db.flush()
    if config.is_default or not db.query(ApiConfig).filter(
        ApiConfig.kind == config.kind, ApiConfig.id != config.id
    ).first():
        config.is_default = True
        _clear_other_defaults(db, config)
    db.commit()
    db.refresh(config)
    return _api_dict(config)


@router.put("/api/{api_id}")
def update_api(api_id: int, body: ApiConfigIn, db: Session = Depends(get_db)):
    config = db.get(ApiConfig, api_id)
    if config is None:
        raise HTTPException(status_code=404, detail="接口配置不存在")
    _validate(body)
    _apply_body(config, body)
    if config.is_default:
        _clear_other_defaults(db, config)
    db.commit()
    db.refresh(config)
    return _api_dict(config)


@router.delete("/api/{api_id}")
def delete_api(api_id: int, db: Session = Depends(get_db)):
    config = db.get(ApiConfig, api_id)
    if config is None:
        raise HTTPException(status_code=404, detail="接口配置不存在")
    kind = config.kind
    db.delete(config)
    db.flush()
    if not db.query(ApiConfig).filter(
        ApiConfig.kind == kind, ApiConfig.is_default.is_(True)
    ).first():
        fallback = (
            db.query(ApiConfig)
            .filter(ApiConfig.kind == kind, ApiConfig.enabled.is_(True))
            .order_by(ApiConfig.id)
            .first()
        )
        if fallback is not None:
            fallback.is_default = True
    db.commit()
    return {"ok": True}


@router.post("/api/{api_id}/ping")
def ping(api_id: int, db: Session = Depends(get_db)):
    config = db.get(ApiConfig, api_id)
    if config is None:
        raise HTTPException(status_code=404, detail="接口配置不存在")
    return ping_api(config, mock_mode=get_runtime(db)["mock_mode"])
