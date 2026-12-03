"""接口入参模型（Pydantic）。

只做结构与类型校验；业务校验（唯一性、枚举合法性、阈值范围）放在对应路由里。
每个模型对应一组路由：
- ApiConfigIn → /config/api*
- EvaluatorIn → /evaluator*
- CaseIn → /case*；BatchIdsIn → 批量删除
- TaskIn → /task；RuntimeIn → /config/runtime
"""

from typing import Any, List, Optional

from pydantic import BaseModel


class ApiConfigIn(BaseModel):
    """外部接口配置；t2i 与 vlm 共用，未用到的字段留默认值即可。"""

    kind: str
    name: str
    # 模型名：OpenAI 兼容接口会作为请求体的 model 字段发送
    model_name: Optional[str] = ""
    api_url: str
    # 鉴权：最终请求头为 auth_prefix + api_key，如 "Bearer sk-xxx"
    auth_header: Optional[str] = "Authorization"
    auth_prefix: Optional[str] = "Bearer "
    api_key: Optional[str] = ""
    extra_headers: Optional[str] = ""
    # 请求模板留空时使用内置默认请求体
    request_template: Optional[str] = ""
    response_path: Optional[str] = ""
    # 打分时图片发送方式：url 直传 / base64 内联
    image_mode: Optional[str] = "url"
    # 取图方式：direct 直接取 / poll 轮询取 / fixed 用例固定图
    result_mode: Optional[str] = "direct"
    gen_id_path: Optional[str] = ""
    # 轮询相关配置，仅 result_mode=poll 时生效
    poll_url: Optional[str] = ""
    poll_method: Optional[str] = "POST"
    poll_template: Optional[str] = ""
    poll_interval: Optional[int] = 2
    poll_timeout: Optional[int] = 60
    poll_status_path: Optional[str] = ""
    poll_success_values: Optional[str] = ""
    poll_fail_values: Optional[str] = ""
    timeout: Optional[int] = 60
    is_default: Optional[bool] = False
    enabled: Optional[bool] = True
    remark: Optional[str] = ""


class EvaluatorIn(BaseModel):
    """评估器版本：Prompt + 评分规则的快照。"""

    version_name: str
    prompt_content: str = ""
    score_rule: str = ""
    description: str = ""


class CaseIn(BaseModel):
    """评测用例；assertions 可传数组或 JSON 字符串。"""

    case_uid: str
    prompt: str
    case_type: str = "normal"
    assertions: Any = ""
    ref_img_url: str = ""
    fixed_img_url: str = ""
    # 人工标注：断言结果数组（与断言顺序对齐）与三维期望档位
    expected_assertions: Any = ""
    expected_levels: Any = ""
    expect_note: str = ""
    evaluator_version_id: int


class BatchIdsIn(BaseModel):
    ids: List[int]


class TaskIn(BaseModel):
    task_name: str
    evaluator_version_id: int
    case_ids: List[int]
    # 不传则回落到该类型的默认启用配置
    model_id: Optional[int] = None
    vlm_id: Optional[int] = None


class RuntimeIn(BaseModel):
    """运行设置；均为可选，只更新传入的字段。"""

    mock_mode: Optional[bool] = None
    pass_score: Optional[float] = None
    danger_min_rate: Optional[float] = None
