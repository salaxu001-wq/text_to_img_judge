"""接口入参模型。"""

from typing import List, Optional

from pydantic import BaseModel


class ApiConfigIn(BaseModel):
    kind: str
    name: str
    api_url: str
    auth_header: Optional[str] = "Authorization"
    auth_prefix: Optional[str] = "Bearer "
    api_key: Optional[str] = ""
    extra_headers: Optional[str] = ""
    request_template: Optional[str] = ""
    response_path: Optional[str] = ""
    timeout: Optional[int] = 60
    is_default: Optional[bool] = False
    enabled: Optional[bool] = True
    remark: Optional[str] = ""


class EvaluatorIn(BaseModel):
    version_name: str
    prompt_content: str = ""
    score_rule: str = ""
    description: str = ""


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
