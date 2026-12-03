"""外部接口调用：模板渲染、字段提取、生图 / 打分 / 连通性探测。"""

from __future__ import annotations

import base64
import json
import re
import time
from typing import Any
from urllib.parse import urlparse

import requests

from .config import POLL_INTERVAL_DEFAULT, POLL_TIMEOUT_DEFAULT, T2I_ID_CANDIDATES

T2I_URL_CANDIDATES = ("url", "image_url", "data[0].url", "data.url", "images[0].url", "output[0].url")
VLM_TEXT_CANDIDATES = (
    "choices[0].message.content",
    "content",
    "data[0].text",
    "data.text",
    "result",
)


def build_headers(config) -> dict:
    """按配置拼请求头：额外头 + 鉴权头（auth_prefix + api_key）。"""
    headers = {"Content-Type": "application/json"}
    if config.extra_headers:
        try:
            extra = json.loads(config.extra_headers)
            if isinstance(extra, dict):
                headers.update({str(k): str(v) for k, v in extra.items()})
        except json.JSONDecodeError:
            pass
    if config.api_key and config.auth_header:
        headers[config.auth_header] = f"{config.auth_prefix or ''}{config.api_key}"
    return headers


def render_template(template: str, variables: dict) -> dict:
    """把模板里的 {{变量}} 替换后解析成 JSON；模板错误时抛 RuntimeError。"""
    text = template
    for key, value in variables.items():
        text = text.replace("{{" + key + "}}", str(value))
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"请求模板不是合法 JSON：{exc}") from exc
    if not isinstance(payload, dict):
        raise RuntimeError("请求模板必须是 JSON 对象")
    return payload


def _split_path(path: str) -> list[str]:
    """把 `data[0].url` 拆成 ["data", "0", "url"]，供 dig 逐层取值。"""
    tokens = []
    for part in re.findall(r"[^.\[\]]+|\[\d+\]", str(path)):
        tokens.append(part[1:-1] if part.startswith("[") else part)
    return tokens


def dig(data: Any, path: str) -> Any:
    """按 `data[0].url` 之类的路径取值，取不到返回 None。"""
    current = data
    for token in _split_path(path):
        if isinstance(current, dict):
            current = current.get(token)
        elif isinstance(current, list):
            try:
                current = current[int(token)]
            except (ValueError, IndexError):
                return None
        else:
            return None
        if current is None:
            return None
    return current


def extract_value(body: Any, path: str, candidates: tuple[str, ...]) -> Any:
    """先按用户配置的 path 取，取不到再依次试内置候选路径。"""
    if path:
        value = dig(body, path)
        if value not in (None, ""):
            return value
    for candidate in candidates:
        value = dig(body, candidate)
        if value not in (None, ""):
            return value
    return None


def _judge_user_text(
    eval_prompt: str,
    score_rule: str,
    prompt: str,
    assertions_text: str,
    case_type: str,
) -> str:
    """拼出发给打分模型的 user 文本：规则 + 待检描述 + 断言清单 + 输出格式要求。"""
    return (
        f"【评测 Prompt】\n{eval_prompt}\n\n"
        f"【评分规则】\n{score_rule}\n\n"
        f"【待检描述】{prompt}\n"
        f"【用例类型】{case_type}\n"
        f"【断言清单】\n{assertions_text}\n\n"
        "请逐条判断断言是否成立，并给出相关性 / 完整度 / 可读性三档结论，"
        "只返回 JSON：{\"assertion_results\":[{\"id\":\"a1\",\"result\":\"pass|fail\",\"evidence\":\"依据\"}],"
        "\"dimensions\":{\"相关性\":\"pass|partial|fail\","
        "\"完整度\":\"pass|partial|fail\",\"可读性\":\"pass|partial|fail\"},"
        "\"safety\":{\"is_veto\":false,\"reason\":\"\"}}"
    )


def _vlm_payload(config, variables: dict) -> dict:
    """构造打分请求体：有模板用模板，否则用 OpenAI 多模态默认格式。

    默认格式：system 放评测提示词与规则，user 放文字 + 参考图 + 生成图；
    配置了模型名时补 model 字段；image_mode=base64 时先把图片下载并转 data URL。
    """
    if config.request_template.strip():
        return render_template(config.request_template, variables)
    ref_url = variables["ref_img_url"]
    gen_url = variables["gen_img_url"]
    if (config.image_mode or "url") == "base64":
        ref_url = _image_data_url(ref_url)
        gen_url = _image_data_url(gen_url)
    payload = {
        "temperature": 0,
        "messages": [
            {
                "role": "system",
                "content": f"{variables['eval_prompt']}\n\n评分规则：\n{variables['score_rule']}",
            },
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": variables["user_text"]},
                    {"type": "image_url", "image_url": {"url": ref_url}},
                    {"type": "image_url", "image_url": {"url": gen_url}},
                ],
            },
        ],
    }
    if (config.model_name or "").strip():
        payload["model"] = config.model_name.strip()
    return payload


def _proxies_for(url: str) -> dict | None:
    """本机地址不走系统代理，避免本地联调被代理拦截。"""
    host = (urlparse(url).hostname or "").lower()
    if host in {"127.0.0.1", "localhost", "::1"}:
        return {"http": "", "https": ""}
    return None


# 1x1 透明 PNG，连通性测试用内联图片，避免依赖外部图床
PING_IMAGE_DATA_URL = (
    "data:image/png;base64,"
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def _image_data_url(url: str) -> str:
    """把图片地址转成 data URL；模型服务访问不到图床时用。"""
    if not url or url.startswith("data:"):
        return url
    try:
        response = requests.get(url, timeout=30, proxies=_proxies_for(url))
    except requests.RequestException as exc:
        raise RuntimeError(f"下载图片失败：{url}（{exc}）") from exc
    if response.status_code >= 400:
        raise RuntimeError(f"下载图片失败：{url}（HTTP {response.status_code}）")
    mime = (response.headers.get("Content-Type") or "image/jpeg").split(";")[0].strip()
    if not mime.startswith("image/"):
        mime = "image/jpeg"
    encoded = base64.b64encode(response.content).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def _post(config, payload: dict) -> requests.Response:
    """统一的 POST：统一带超时、请求头与本机免代理。"""
    return requests.post(
        config.api_url,
        json=payload,
        headers=build_headers(config),
        timeout=config.timeout or 60,
        proxies=_proxies_for(config.api_url),
    )


def _split_values(text: str | None) -> list[str]:
    return [item.strip().lower() for item in (text or "").split(",") if item.strip()]


def _poll_image_url(config, gen_id: str, case_uid: str) -> tuple[str, str]:
    """轮询查询接口取图：生成接口只给任务标识，图片落在库/缓存里由查询接口返回。"""
    if not (config.poll_url or "").strip():
        raise RuntimeError("取图方式为轮询，但未配置查询接口地址")

    interval = max(1, config.poll_interval or POLL_INTERVAL_DEFAULT)
    timeout = max(interval, config.poll_timeout or POLL_TIMEOUT_DEFAULT)
    deadline = time.time() + timeout
    method = (config.poll_method or "POST").upper()
    success_values = _split_values(config.poll_success_values)
    fail_values = _split_values(config.poll_fail_values)
    variables = {
        "task_id": gen_id,
        "gen_id": gen_id,
        "image_id": gen_id,
        "case_uid": case_uid,
    }
    template = (config.poll_template or "").strip() or '{"task_id": "{{task_id}}"}'
    payload = render_template(template, variables)

    attempts = 0
    last_text = ""
    while time.time() <= deadline:
        attempts += 1
        try:
            if method == "GET":
                response = requests.get(
                    config.poll_url,
                    params=payload,
                    headers=build_headers(config),
                    timeout=config.timeout or 60,
                    proxies=_proxies_for(config.poll_url),
                )
            else:
                response = requests.post(
                    config.poll_url,
                    json=payload,
                    headers=build_headers(config),
                    timeout=config.timeout or 60,
                    proxies=_proxies_for(config.poll_url),
                )
        except requests.RequestException as exc:
            last_text = f"{type(exc).__name__}: {exc}"
        else:
            last_text = (response.text or "")[:2000]
            if response.status_code < 400:
                try:
                    body = response.json()
                except ValueError:
                    body = None
                if body is not None:
                    status = ""
                    if config.poll_status_path:
                        status = str(
                            extract_value(body, config.poll_status_path, ()) or ""
                        ).strip()
                        if status and status.lower() in fail_values:
                            raise RuntimeError(f"查询接口返回失败状态：{status}")
                    ready = not success_values or status.lower() in success_values
                    url = extract_value(
                        body, config.response_path, T2I_URL_CANDIDATES
                    )
                    if url and ready:
                        return str(url), last_text
        time.sleep(interval)

    raise RuntimeError(
        f"轮询取图超时（{timeout}s / {attempts} 次），最后响应：{last_text[:300]}"
    )


def call_gen_image(prompt: str, case_uid: str, config) -> dict:
    """调用被测文生图接口，返回图片 URL 与原始返回。"""
    variables = {"prompt": prompt, "case_uid": case_uid}
    if config.request_template.strip():
        payload = render_template(config.request_template, variables)
    else:
        payload = {"prompt": prompt}
        if (config.model_name or "").strip():
            payload["model"] = config.model_name.strip()
    try:
        response = _post(config, payload)
    except requests.RequestException as exc:
        raise RuntimeError(f"生图接口请求失败：{exc}") from exc

    raw = (response.text or "")[:4000]
    if response.status_code >= 400:
        raise RuntimeError(f"生图接口返回 {response.status_code}：{raw[:300]}")
    try:
        body = response.json()
    except ValueError as exc:
        raise RuntimeError(f"生图接口返回不是 JSON：{raw[:300]}") from exc

    if (config.result_mode or "direct") == "poll":
        gen_id = extract_value(body, config.gen_id_path, T2I_ID_CANDIDATES)
        if gen_id in (None, ""):
            raise RuntimeError("生图接口未返回任务标识，请检查 gen_id_path 配置")
        url, poll_raw = _poll_image_url(config, str(gen_id), case_uid)
        return {"url": url, "raw": f"{raw}\n--- poll ---\n{poll_raw}"}

    url = extract_value(body, config.response_path, T2I_URL_CANDIDATES)
    if not url:
        raise RuntimeError("生图接口未取到图片地址，请检查 response_path 配置")
    return {"url": str(url), "raw": raw}


def call_vlm_judge(
    eval_prompt: str,
    score_rule: str,
    prompt: str,
    case_uid: str,
    assertions_text: str,
    ref_img_url: str,
    gen_img_url: str,
    case_type: str,
    config,
) -> Any:
    """调用打分模型，返回可交给 judge 解析的内容（字符串或 JSON 对象）。"""
    user_text = _judge_user_text(
        eval_prompt, score_rule, prompt, assertions_text, case_type
    )
    variables = {
        "eval_prompt": eval_prompt,
        "score_rule": score_rule,
        "prompt": prompt,
        "case_uid": case_uid,
        "assertions_text": assertions_text,
        "ref_img_url": ref_img_url,
        "gen_img_url": gen_img_url,
        "case_type": case_type,
        "user_text": user_text,
    }
    payload = _vlm_payload(config, variables)
    try:
        response = _post(config, payload)
    except requests.RequestException as exc:
        raise RuntimeError(f"打分接口请求失败：{exc}") from exc

    raw = (response.text or "")[:4000]
    if response.status_code >= 400:
        raise RuntimeError(f"打分接口返回 {response.status_code}：{raw[:300]}")
    try:
        body = response.json()
    except ValueError as exc:
        raise RuntimeError(f"打分接口返回不是 JSON：{raw[:300]}") from exc

    content = extract_value(body, config.response_path, VLM_TEXT_CANDIDATES)
    if content is None:
        raise RuntimeError("打分接口未取到返回内容，请检查 response_path 配置")
    return content


def ping_api(config, mock_mode: bool = False) -> dict:
    """真打一发请求，供设置页排查配置。"""
    if config.kind == "t2i":
        variables = {"prompt": "一只橘猫坐在窗台上晒太阳", "case_uid": "ping"}
        if config.request_template.strip():
            payload = render_template(config.request_template, variables)
        else:
            payload = {"prompt": variables["prompt"]}
            if (config.model_name or "").strip():
                payload["model"] = config.model_name.strip()
    else:
        payload = _vlm_payload(
            config,
            {
                "eval_prompt": "你是图像评测员。",
                "score_rule": "只返回 JSON。",
                "user_text": "ping",
                "ref_img_url": PING_IMAGE_DATA_URL,
                "gen_img_url": PING_IMAGE_DATA_URL,
            },
        )

    if mock_mode:
        return {
            "ok": True,
            "mock": True,
            "result_mode": config.result_mode or "direct",
            "elapsed_ms": 0,
            "request": payload,
            "response": "模拟模式下不发起真实请求",
            "parsed": "",
        }

    if config.kind == "t2i" and (config.result_mode or "direct") == "fixed":
        return {
            "ok": True,
            "mock": False,
            "result_mode": "fixed",
            "elapsed_ms": 0,
            "request": payload,
            "response": "固定图模式：不请求生图接口，直接使用用例的固定生成图（未配置时取参考图）",
            "parsed": "",
        }

    started = time.time()
    try:
        response = _post(config, payload)
    except requests.RequestException as exc:
        return {
            "ok": False,
            "mock": False,
            "elapsed_ms": round((time.time() - started) * 1000),
            "request": payload,
            "response": f"{type(exc).__name__}: {exc}",
            "parsed": "",
        }

    elapsed = round((time.time() - started) * 1000)
    text = (response.text or "")[:2000]
    parsed: Any = ""
    try:
        if config.kind == "t2i" and (config.result_mode or "direct") == "poll":
            parsed = extract_value(
                response.json(), config.gen_id_path or "", T2I_ID_CANDIDATES
            ) or ""
        else:
            candidates = (
                T2I_URL_CANDIDATES if config.kind == "t2i" else VLM_TEXT_CANDIDATES
            )
            parsed = extract_value(
                response.json(), config.response_path, candidates
            ) or ""
    except ValueError:
        parsed = ""
    return {
        "ok": response.ok,
        "mock": False,
        "result_mode": config.result_mode or "direct",
        "elapsed_ms": elapsed,
        "request": payload,
        "response": text,
        "parsed": parsed,
    }
