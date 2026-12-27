"""Multi-round fragmented OpenAI SSE tool_calls loop with Vision multimodal auto-downgrade."""
from __future__ import annotations

import base64
import json
import time
from pathlib import Path
from typing import Any, Callable, Iterator

import httpx

from app.ai_bridge.tools_registry import AIToolsRegistry, summarize_tool_output
from app.squad.context_and_relay import (
    compact_tool_result_for_llm,
    extract_artifact,
    resolve_mentions,
    safe_parse_json_args,
)
from app.squad.roles_and_skills import MAX_TOOL_ROUNDS


def _stream_one_round(
    client: httpx.Client,
    url: str,
    headers: dict[str, str],
    req_body: dict[str, Any],
    allow_image_downgrade: bool,
    enable_thinking: bool,
    messages: list[dict[str, Any]],
    plain_user_prompt: str,
) -> Iterator[dict[str, Any]]:
    content_parts: list[str] = []
    tool_calls_acc: dict[int, dict[str, str]] = {}

    def _collect(data: dict[str, Any]) -> Iterator[dict[str, Any]]:
        choices = data.get("choices") or []
        if not choices:
            return
        choice = choices[0]
        delta = choice.get("delta") if "delta" in choice else choice.get("message") or {}
        if not isinstance(delta, dict):
            return
        r_delta = delta.get("reasoning_content") or delta.get("thinking")
        if r_delta and enable_thinking:
            yield {"type": "thinking_delta", "delta": str(r_delta)}
        c_delta = delta.get("content")
        if isinstance(c_delta, str) and c_delta:
            content_parts.append(c_delta)
            yield {"type": "text_delta", "delta": c_delta}
        for tc in delta.get("tool_calls") or []:
            idx = int(tc.get("index", 0))
            slot = tool_calls_acc.setdefault(idx, {"id": "", "name": "", "arguments": ""})
            if tc.get("id"):
                slot["id"] = str(tc["id"])
            fn = tc.get("function") or {}
            if fn.get("name"):
                slot["name"] += str(fn["name"])
            if fn.get("arguments"):
                slot["arguments"] += str(fn["arguments"])

    with client.stream("POST", url, json=req_body, headers=headers) as resp:
        if resp.status_code == 400 and allow_image_downgrade:
            messages[-1] = {"role": "user", "content": plain_user_prompt + "\n（当前模型不支持直接读图，请基于黑板中的 SciPy KPI 指标进行专业分析）"}
            req_body["messages"] = messages
            return (yield from _stream_one_round(client, url, headers, req_body, False, enable_thinking, messages, plain_user_prompt))
        if resp.status_code >= 400:
            raise RuntimeError(f"HTTP {resp.status_code}: {resp.read().decode('utf-8', errors='ignore')[:300]}")
        ctype = (resp.headers.get("content-type") or "").lower()
        if "text/event-stream" not in ctype:
            yield from _collect(json.loads(resp.read().decode("utf-8", errors="ignore")))
        else:
            for line in resp.iter_lines():
                s = (line or "").strip()
                if not s.startswith("data:"):
                    continue
                payload = s[5:].strip()
                if payload == "[DONE]":
                    break
                try:
                    chunk = json.loads(payload)
                except Exception:
                    continue
                yield from _collect(chunk)
    return "".join(content_parts), tool_calls_acc


def stream_openai_tool_loop(
    registry: AIToolsRegistry,
    blackboard: dict[str, Any],
    history: list[dict[str, str]],
    ai_prefs: dict[str, Any],
    matched_skills: list[dict[str, Any]],
    record_turn: Callable[[str, dict[str, Any], str, str], None],
    user_prompt: str,
    ctx: dict[str, Any],
    role: dict[str, Any],
    base_url: str,
    api_key: str,
) -> Iterator[dict[str, Any]]:
    model = str(role.get("model") or "deepseek-v4-pro")
    mention_ctx, mention_refs = resolve_mentions(registry, blackboard, user_prompt, ctx)
    yield {"type": "role_start", "role_id": role["id"], "role_name": role["name"], "model": model, "mode": "remote_llm", "skills": [s["name"] for s in matched_skills], "mentions": mention_refs}

    skill_block = "\n\n".join(f"### 技能规范: {s['name']}\n{s['body']}" for s in matched_skills)
    sys_parts = [
        f"你是《点灯大师 (BlinkMaster)》五角色嵌入式多模型 AI 战队的【{role['name']}】。",
        f"专长职责：{role.get('specialty', '')}",
        f"优先推荐工具：{', '.join(role.get('preferred_tools', []))}",
        "工程铁律：\n1. 需要波形数据、PID KPI、源码内容、编译检查、HardFault 解码、SPICE 仿真或 .ioc 网表审查时，必须调用工具获取真实结果，严禁臆测数值。\n2. 修改源代码时必须调用 `ide_propose_code_patch` 提交补丁到 Monaco DiffEditor，绝不假装已写入磁盘。\n3. 回答简洁、结构化、面向 STM32 / C / PCB 硬件工程。",
        f"当前共享黑板状态：\n```json\n{json.dumps(blackboard, ensure_ascii=False)[:3500]}\n```",
    ]
    if skill_block:
        sys_parts.append(f"已按需加载的完整 SKILL.md 技能规范：\n\n{skill_block}")
    if str(ai_prefs.get("globalSystemPrompt") or "").strip():
        sys_parts.append(f"用户全局附加指令：\n{str(ai_prefs['globalSystemPrompt']).strip()}")
    role_sp = str((ai_prefs.get("rolePrompts") or {}).get(role["id"]) or "").strip()
    if role_sp:
        sys_parts.append(f"当前角色【{role['name']}】用户自定义提示词：\n{role_sp}")
    if mention_ctx:
        sys_parts.append(f"用户 @ 引用的实时上下文：\n\n{mention_ctx}")

    messages: list[dict[str, Any]] = [{"role": "system", "content": "\n\n".join(sys_parts)}, *history[-10:]]
    user_content: Any = user_prompt
    used_image = False
    if ai_prefs.get("enableVisionMultimodal", True) and role["id"] == "vision" and ctx.get("attach_image", True) and registry.last_capture:
        plot_path = registry.last_capture.get("plot_path")
        if plot_path and Path(plot_path).exists():
            b64 = base64.b64encode(Path(plot_path).read_bytes()).decode("ascii")
            user_content = [{"type": "text", "text": user_prompt}, {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}}]
            used_image = True
    messages.append({"role": "user", "content": user_content})

    openai_tools = registry.openai_tools()
    url = f"{base_url}/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    is_loopback = any(h in base_url for h in ("127.0.0.1", "localhost"))
    enable_thinking = bool(ai_prefs.get("enableThinkingStream", True))
    max_rounds = max(1, min(12, int(ai_prefs.get("maxToolRounds", MAX_TOOL_ROUNDS))))
    eff_temp = float(ai_prefs.get("temperature", 0.25))
    eff_max_tokens = int(ai_prefs.get("maxTokens", 2048))

    traces: list[dict[str, Any]] = []
    patches: list[dict[str, Any]] = []
    last_patch = last_capture = last_jump = last_audit = None
    final_text = ""

    try:
        with httpx.Client(trust_env=not is_loopback, timeout=60.0) as client:
            for round_idx in range(1, max_rounds + 1):
                if registry.serial_hub.emergency_stopped and round_idx > 1:
                    warn_txt = "\n\n[已触发全局急停，终止后续自动工具调用]"
                    final_text += warn_txt
                    yield {"type": "text_delta", "delta": warn_txt}
                    break
                req_body = {"model": model, "messages": messages, "tools": openai_tools, "tool_choice": "auto", "stream": True, "temperature": eff_temp, "max_tokens": eff_max_tokens}
                content_buf, tool_calls_acc = yield from _stream_one_round(client, url, headers, req_body, used_image and round_idx == 1, enable_thinking, messages, user_prompt)
                if content_buf:
                    final_text += content_buf
                if not tool_calls_acc:
                    break
                assistant_tool_calls = [{"id": tc["id"] or f"call_{round_idx}_{idx}", "type": "function", "function": {"name": tc["name"], "arguments": tc["arguments"] or "{}"}} for idx, tc in sorted(tool_calls_acc.items())]
                messages.append({"role": "assistant", "content": content_buf or None, "tool_calls": assistant_tool_calls})
                for tc in assistant_tool_calls:
                    tname, targs, call_id = tc["function"]["name"], safe_parse_json_args(tc["function"]["arguments"]), tc["id"]
                    yield {"type": "tool_call_start", "call_id": call_id, "tool": tname, "arguments": targs, "round": round_idx}
                    t0 = time.perf_counter()
                    t_res = registry.call_tool(tname, targs, source=f"squad:{role['id']}")
                    dur = round((time.perf_counter() - t0) * 1000.0, 1)
                    summ = summarize_tool_output(tname, t_res)
                    artifact = extract_artifact(tname, t_res)
                    traces.append({"tool": tname, "summary": summ, "ok": bool(t_res.get("ok", True)), "duration_ms": dur})
                    if artifact:
                        if artifact["kind"] == "capture":
                            last_capture = artifact["data"]
                        elif artifact["kind"] == "patch":
                            last_patch = artifact["data"]
                            patches.append(last_patch)
                        elif artifact["kind"] == "jump_to":
                            last_jump = artifact["data"]
                        elif artifact["kind"] == "audit":
                            last_audit = artifact["data"]
                    yield {"type": "tool_call_result", "call_id": call_id, "tool": tname, "ok": bool(t_res.get("ok", True)), "summary": summ, "duration_ms": dur, "artifact": artifact}
                    messages.append({"role": "tool", "tool_call_id": call_id, "content": json.dumps(compact_tool_result_for_llm(tname, t_res), ensure_ascii=False)})

            if not final_text.strip() and traces:
                synth_body = {"model": model, "messages": messages + [{"role": "user", "content": "请基于以上工具执行结果输出最终简洁的工程结论与建议。"}], "stream": True, "temperature": eff_temp, "max_tokens": eff_max_tokens}
                synth_txt, _ = yield from _stream_one_round(client, url, headers, synth_body, False, enable_thinking, messages, user_prompt)
                final_text += synth_txt

        record_turn(user_prompt, role, final_text, "remote_llm")
        yield {"type": "done", "ok": True, "mode": "remote_llm", "role_id": role["id"], "role": f"{role['name']} ({model})", "model": model, "reply": final_text, "tool_traces": traces, "capture": last_capture, "patch": last_patch, "patches": patches, "jump_to": last_jump, "audit": last_audit}
    except Exception as exc:
        err_reply = f"调用外部模型中转站失败：`{exc}`\n\n您可以：\n- 按 **`Ctrl+,`** 检查统一设置中心里的 `Base URL` / `API Key` / 角色模型名；\n- 或点击「本地速跑 / 快捷指令」使用零 Token 闭环硬件工具链。"
        yield {"type": "error", "message": str(exc)}
        yield {"type": "text_delta", "delta": err_reply}
        yield {"type": "done", "ok": True, "mode": "fallback_error", "role_id": role["id"], "role": f"{role['name']} ({model})", "model": model, "reply": err_reply, "tool_traces": traces, "capture": last_capture, "patch": last_patch, "patches": patches, "jump_to": last_jump, "audit": last_audit}
