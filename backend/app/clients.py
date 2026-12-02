"""外部接口调用：模板渲染、字段提取、生图 / 打分 / 连通性探测。"""

from __future__ import annotations

import json
import re
import time
from typing import Any

import requests

T2I_URL_CANDIDATES = ("url", "image_url", "data[0].url", "data.url", "images[0].url", "output[0].url")
VLM_TEXT_CANDIDATES = (
    "choices[0].message.content",
    "content",
    "data[0].text",
    "data.text",
    "result",
)


def build_headers(config) -> dict:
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
    if config.request_template.strip():
        return render_template(config.request_template, variables)
    return {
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
                    {"type": "image_url", "image_url": {"url": variables["ref_img_url"]}},
                    {"type": "image_url", "image_url": {"url": variables["gen_img_url"]}},
                ],
            },
        ],
    }


def _post(config, payload: dict) -> requests.Response:
    return requests.post(
        config.api_url,
        json=payload,
        headers=build_headers(config),
        timeout=config.timeout or 60,
    )


def call_gen_image(prompt: str, case_uid: str, config) -> dict:
    """调用被测文生图接口，返回图片 URL 与原始返回。"""
    variables = {"prompt": prompt, "case_uid": case_uid}
    payload = (
        render_template(config.request_template, variables)
        if config.request_template.strip()
        else {"prompt": prompt}
    )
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
        payload = (
            render_template(config.request_template, variables)
            if config.request_template.strip()
            else {"prompt": variables["prompt"]}
        )
    else:
        payload = _vlm_payload(
            config,
            {
                "eval_prompt": "你是图像评测员。",
                "score_rule": "只返回 JSON。",
                "user_text": "ping",
                "ref_img_url": "https://picsum.photos/seed/ping-ref/320/320",
                "gen_img_url": "https://picsum.photos/seed/ping-gen/320/320",
            },
        )

    if mock_mode:
        return {
            "ok": True,
            "mock": True,
            "elapsed_ms": 0,
            "request": payload,
            "response": "mock 模式下不发起真实请求",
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
        candidates = T2I_URL_CANDIDATES if config.kind == "t2i" else VLM_TEXT_CANDIDATES
        parsed = extract_value(
            response.json(), config.response_path, candidates
        ) or ""
    except ValueError:
        parsed = ""
    return {
        "ok": response.ok,
        "mock": False,
        "elapsed_ms": elapsed,
        "request": payload,
        "response": text,
        "parsed": parsed,
    }
