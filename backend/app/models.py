"""SQLAlchemy 数据模型：评估器版本、用例、任务、结果、接口配置、系统设置。"""

from datetime import datetime

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    Integer,
    String,
    Text,
    inspect,
    text,
)

from .database import Base, engine


def _now() -> datetime:
    return datetime.now()


class EvaluatorVersion(Base):
    """评测 Prompt + 评分规则的快照，任务绑定版本以保证历史可追溯。"""

    __tablename__ = "evaluator_version"

    id = Column(Integer, primary_key=True)
    version_name = Column(String(128), nullable=False)
    prompt_content = Column(Text, default="")
    score_rule = Column(Text, default="")
    description = Column(String(512), default="")
    created_at = Column(DateTime, default=_now)


class TestCase(Base):
    """评测样本，assertions 存 JSON 数组字符串。"""

    __tablename__ = "test_case"

    id = Column(Integer, primary_key=True)
    case_uid = Column(String(128), index=True, nullable=False)
    prompt = Column(Text, nullable=False)
    case_type = Column(String(32), default="normal")
    assertions = Column(Text, default="")
    ref_img_url = Column(String(1024), default="")
    # 固定图模式下的生成图；为空则回退到参考图
    fixed_img_url = Column(String(1024), default="")
    # 人工标注：断言结果数组（与断言顺序对齐）与三维期望档位
    expected_assertions = Column(Text, default="")
    expected_levels = Column(Text, default="")
    expect_note = Column(Text, default="")
    evaluator_version_id = Column(Integer, index=True)
    # 软删除：历史结果仍引用该用例，只从评测集列表隐藏
    is_deleted = Column(Boolean, default=False)
    created_at = Column(DateTime, default=_now)


class TestTask(Base):
    """一次批量评测任务。"""

    __tablename__ = "test_task"

    id = Column(Integer, primary_key=True)
    task_name = Column(String(128), nullable=False)
    evaluator_version_id = Column(Integer, nullable=False)
    model_id = Column(Integer, index=True)
    vlm_id = Column(Integer, index=True)
    status = Column(String(16), default="pending")  # pending → running → finish / failed
    total_count = Column(Integer, default=0)
    # 只统计非危险用例的通过数，危险用例看拦截率
    pass_count = Column(Integer, default=0)
    # 任务开始时冻结接口配置（去掉 api_key），保证历史可追溯
    model_snapshot = Column(Text, default="")
    vlm_snapshot = Column(Text, default="")
    error_message = Column(Text, default="")
    created_at = Column(DateTime, default=_now)


class TestResult(Base):
    """单条用例的判定结果。"""

    __tablename__ = "test_result"

    id = Column(Integer, primary_key=True)
    task_id = Column(Integer, index=True)
    case_id = Column(Integer, index=True)
    gen_img_url = Column(String(1024), default="")
    # score_detail / assertions_raw 都是 JSON 字符串，展示时再解析
    score_detail = Column(Text, default="")  # 四维三档 JSON
    assertions_raw = Column(Text, default="")  # 断言明细 JSON
    assertion_total = Column(Integer, default=0)
    assertion_pass = Column(Integer, default=0)
    accuracy_ratio = Column(Float, default=0.0)  # 断言通过率 0~1
    total_score = Column(Float, default=0.0)  # 四维加权分
    gate_pass = Column(Boolean, default=False)  # 硬门槛是否通过
    redline = Column(Boolean, default=False)  # 是否命中红线
    is_pass = Column(Boolean, default=False)  # 普通用例是否通过
    vlm_raw_response = Column(Text, default="")  # 非空即视为“已判定”
    created_at = Column(DateTime, default=_now)


class ApiConfig(Base):
    """外部接口配置：t2i 生图 / vlm 打分。"""

    __tablename__ = "api_config"

    id = Column(Integer, primary_key=True)
    kind = Column(String(16), index=True, nullable=False)
    name = Column(String(128), nullable=False)
    model_name = Column(String(128), default="")
    api_url = Column(String(1024), nullable=False)
    # 鉴权头最终拼接为 auth_prefix + api_key，前缀常用于 "Bearer "
    auth_header = Column(String(64), default="Authorization")
    auth_prefix = Column(String(64), default="Bearer ")
    api_key = Column(String(512), default="")
    extra_headers = Column(Text, default="")
    request_template = Column(Text, default="")
    response_path = Column(String(256), default="")
    # 打分时图片发送方式：url 直传地址；base64 先下载再内联
    image_mode = Column(String(16), default="url")
    # 取图方式：direct 直接取生成响应；poll 先拿任务标识再轮询查询接口
    result_mode = Column(String(16), default="direct")
    gen_id_path = Column(String(256), default="")
    poll_url = Column(String(1024), default="")
    poll_method = Column(String(8), default="POST")
    poll_template = Column(Text, default="")
    poll_interval = Column(Integer, default=2)
    poll_timeout = Column(Integer, default=60)
    poll_status_path = Column(String(256), default="")
    poll_success_values = Column(String(256), default="")
    poll_fail_values = Column(String(256), default="")
    timeout = Column(Integer, default=60)
    is_default = Column(Boolean, default=False)
    enabled = Column(Boolean, default=True)
    remark = Column(String(512), default="")


class SystemSetting(Base):
    """键值设置：mock_mode / pass_score / danger_min_rate。"""

    __tablename__ = "system_setting"

    key = Column(String(64), primary_key=True)
    value = Column(Text, default="")


def _ensure_columns() -> None:
    """SQLite 轻量迁移：旧库缺列时补列，保证新代码能打开旧数据。"""
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    for table in Base.metadata.sorted_tables:
        if table.name not in tables:
            continue
        existing = {col["name"] for col in inspector.get_columns(table.name)}
        for column in table.columns:
            if column.name in existing:
                continue
            column_type = column.type.compile(dialect=engine.dialect)
            ddl = f'ALTER TABLE "{table.name}" ADD COLUMN "{column.name}" {column_type}'
            with engine.begin() as conn:
                conn.execute(text(ddl))


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    _ensure_columns()
