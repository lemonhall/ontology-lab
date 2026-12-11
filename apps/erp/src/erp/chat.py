"""A small agent loop over the ERP tool surface.

The model is whatever OpenAI-compatible endpoint you configure; the tools are
the same registry the MCP server exposes. The loop is deliberately boring:
call model → run tools → feed results back → answer. No streaming, no memory
beyond the browser session.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass

from . import config
from .agent_tools import execute_tool, openai_tools

SYSTEM_PROMPT = (
    "你是「雁塔精密机械」实验性 ERP 的助手。你可以查询本体、读取单据、执行动作。"
    "规则：1) 先查再答，不要编造单号或金额；2) 修改数据前先用 list_actions 确认动作可用；"
    "3) 只调用工具，不要声称自己执行了没有调用的操作；4) 回答用中文，简洁，给出单据号和关键数字。"
    "遇到断供、延期、质量类事件时：先用 inventory_position 查该物料的供需平衡，再对事件执行 assess，"
    "用 get_object(include_children=true) 读影响明细（scm.impact），然后给出方案；需要补单时用 expedite，"
    "但要说明这会创建草稿采购订单、仍需人工确认。一次只做必要的工具调用，不要重复搜索。"
)


@dataclass
class LlmConfig:
    base_url: str
    api_key: str
    model: str

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)


class ChatError(RuntimeError):
    pass


def load_llm_config() -> LlmConfig:
    data: dict = {}
    path = config.DATA_DIR / "llm.json"
    if path.exists():
        try:
            data = json.loads(path.read_text("utf-8"))
        except (OSError, json.JSONDecodeError):
            data = {}
    return LlmConfig(
        base_url=(os.environ.get("ERP_LLM_BASE_URL") or data.get("base_url")
                  or "https://api.deepseek.com/v1").rstrip("/"),
        api_key=(os.environ.get("ERP_LLM_API_KEY")
                 or os.environ.get("DEEPSEEK_API_KEY")
                 or data.get("api_key") or ""),
        model=os.environ.get("ERP_LLM_MODEL") or data.get("model") or "deepseek-chat",
    )


def chat_completion(cfg: LlmConfig, messages: list[dict], tools: list[dict],
                    timeout: int = 90) -> dict:
    body = {
        "model": cfg.model,
        "messages": messages,
        "temperature": 0.2,
        "tools": tools,
        "tool_choice": "auto",
    }
    request = urllib.request.Request(
        f"{cfg.base_url}/chat/completions",
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {cfg.api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:300]
        raise ChatError(f"HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise ChatError(f"无法连接模型服务：{exc.reason}") from exc


def run_chat(session, cfg: LlmConfig, history: list[dict], max_rounds: int = 10):
    """Run one turn. Returns (reply, trace)."""
    convo = [{"role": "system", "content": SYSTEM_PROMPT}] + history
    trace: list[dict] = []

    for _ in range(max_rounds):
        response = chat_completion(cfg, convo, openai_tools())
        try:
            message = response["choices"][0]["message"]
        except (KeyError, IndexError) as exc:
            raise ChatError("模型返回格式异常") from exc

        tool_calls = message.get("tool_calls") or []
        if not tool_calls:
            return message.get("content") or "", trace

        convo.append({
            "role": "assistant",
            "content": message.get("content") or "",
            "tool_calls": tool_calls,
        })
        for call in tool_calls:
            function = call.get("function") or {}
            name = function.get("name") or ""
            try:
                args = json.loads(function.get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {}
            ok, payload = execute_tool(session, name, args)
            trace.append({
                "tool": name,
                "args": args,
                "ok": ok,
                "result": payload,
            })
            convo.append({
                "role": "tool",
                "tool_call_id": call.get("id"),
                "content": json.dumps(payload, ensure_ascii=False, default=str),
            })

    return "（已达到工具调用轮数上限，先停在这里。可以说「继续」或换个问法。）", trace
