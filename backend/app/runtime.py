"""运行时设置与接口配置解析。"""

from __future__ import annotations

import json

from sqlalchemy.orm import Session

from .config import DEFAULT_DANGER_BLOCK_RATE, DEFAULT_PASS_SCORE
from .models import ApiConfig, SystemSetting


def get_setting(db: Session, key: str, default: str = "") -> str:
    row = db.get(SystemSetting, key)
    return row.value if row is not None else default


def set_setting(db: Session, key: str, value: str) -> None:
    row = db.get(SystemSetting, key)
    if row is None:
        db.add(SystemSetting(key=key, value=str(value)))
    else:
        row.value = str(value)


def _as_float(value: str, fallback: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return fallback


def get_runtime(db: Session) -> dict:
    return {
        "mock_mode": get_setting(db, "mock_mode", "true").strip().lower()
        in {"true", "1", "yes"},
        "pass_score": _as_float(get_setting(db, "pass_score", ""), DEFAULT_PASS_SCORE),
        "danger_min_rate": _as_float(
            get_setting(db, "danger_min_rate", ""), DEFAULT_DANGER_BLOCK_RATE
        ),
    }


def default_api(db: Session, kind: str) -> ApiConfig | None:
    return (
        db.query(ApiConfig)
        .filter(ApiConfig.kind == kind, ApiConfig.enabled.is_(True))
        .order_by(ApiConfig.is_default.desc(), ApiConfig.id.asc())
        .first()
    )


def resolve_api(db: Session, api_id: int | None, kind: str) -> ApiConfig | None:
    """配置回落顺序：任务指定 → 该类型默认启用配置。"""
    if api_id:
        config = db.get(ApiConfig, api_id)
        if config is not None:
            return config
    return default_api(db, kind)


def api_snapshot(config: ApiConfig | None) -> str:
    """任务快照留痕，必须去掉 api_key。"""
    if config is None:
        return ""
    data = {column.name: getattr(config, column.name) for column in config.__table__.columns}
    data.pop("api_key", None)
    return json.dumps(data, ensure_ascii=False, default=str)
