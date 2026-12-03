"""接口入参模型。"""

from typing import Any, List, Optional

from pydantic import BaseModel


class ApiConfigIn(BaseModel):
    kind: str
    name: str
    model_name: Optional[str] = ""
    api_url: str
    auth_header: Optional[str] = "Authorization"
    auth_prefix: Optional[str] = "Bearer "
    api_key: Optional[str] = ""
    extra_headers: Optional[str] = ""
    request_template: Optional[str] = ""
    response_path: Optional[str] = ""
    image_mode: Optional[str] = "url"
    result_mode: Optional[str] = "direct"
    gen_id_path: Optional[str] = ""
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
    version_name: str
    prompt_content: str = ""
    score_rule: str = ""
    description: str = ""


class CaseIn(BaseModel):
    case_uid: str
    prompt: str
    case_type: str = "normal"
    assertions: Any = ""
    ref_img_url: str = ""
    fixed_img_url: str = ""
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
    model_id: Optional[int] = None
    vlm_id: Optional[int] = None


class RuntimeIn(BaseModel):
    mock_mode: Optional[bool] = None
    pass_score: Optional[float] = None
    danger_min_rate: Optional[float] = None
