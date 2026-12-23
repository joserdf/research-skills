# /// script
# requires-python = ">=3.10"
# dependencies = ["claude-agent-sdk==0.2.189"]
# [tool.uv]
# exclude-newer = "2026-12-04T00:00:00Z"
# ///
"""Run one eval case in Claude Code through the Claude Agent SDK; evals.py starts it with uv.

Reads a JSON spec on stdin (cwd, prompts, answers, answer_rounds, max_turns,
model, cli, allowed_roots) and writes the session as JSON lines on stdout, in
the shape of `claude -p --output-format stream-json`, with {"_turn": k} before
each prompt. The SDK lets the question tool be answered: a scripted answer,
else the option marked recommended, else the first. Edits and writes outside
the workspace and the run's temporary folder are refused; shell commands are
not confined.

Only your project settings load (setting_sources ["project"]) and no MCP
servers, so your own instructions, skills and servers stay out of the run.
"""

import asyncio
import importlib.util
import json
import os
import sys

from claude_agent_sdk import (AssistantMessage, ClaudeAgentOptions, ClaudeSDKClient, HookMatcher,
                              PermissionResultAllow, PermissionResultDeny, ResultMessage, SystemMessage,
                              TextBlock, ToolResultBlock, ToolUseBlock, UserMessage)

HERE = os.path.dirname(os.path.realpath(__file__))
sys.dont_write_bytecode = True
_spec = importlib.util.spec_from_file_location("evals", os.path.join(HERE, "evals.py"))
evals = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(evals)

WRITERS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}


def emit(item):
    sys.stdout.write(json.dumps(item, default=str) + "\n")
    sys.stdout.flush()


def block(part):
    if isinstance(part, TextBlock):
        return {"type": "text", "text": part.text}
    if isinstance(part, ToolUseBlock):
        return {"type": "tool_use", "id": part.id, "name": part.name, "input": part.input}
    if isinstance(part, ToolResultBlock):
        return {"type": "tool_result", "tool_use_id": part.tool_use_id, "content": part.content,
                "is_error": bool(part.is_error)}
    return None


def record(message):
    parent = getattr(message, "parent_tool_use_id", None)
    if isinstance(message, AssistantMessage):
        parts = [b for b in (block(p) for p in message.content) if b]
        emit({"type": "assistant", "parent_tool_use_id": parent,
              "message": {"id": getattr(message, "message_id", None), "model": message.model, "content": parts}})
    elif isinstance(message, UserMessage):
        content = message.content
        parts = [{"type": "text", "text": content}] if isinstance(content, str) else \
            [b for b in (block(p) for p in content) if b]
        emit({"type": "user", "parent_tool_use_id": parent, "message": {"content": parts}})
    elif isinstance(message, ResultMessage):
        emit({"type": "result", "subtype": message.subtype, "is_error": message.is_error,
              "num_turns": message.num_turns, "session_id": message.session_id,
              "total_cost_usd": getattr(message, "total_cost_usd", None),
              "usage": getattr(message, "usage", None), "result": getattr(message, "result", None)})
    elif isinstance(message, SystemMessage):
        data = message.data if isinstance(message.data, dict) else {}
        emit({"type": "system", "subtype": message.subtype, "tools": data.get("tools"),
              "skills": data.get("skills"), "model": data.get("model")})


def inside(path, roots):
    path = os.path.realpath(path)
    return any(path == os.path.realpath(r) or path.startswith(os.path.realpath(r).rstrip(os.sep) + os.sep)
               for r in roots)


async def main():
    spec = json.loads(sys.stdin.read())
    state = {"answered": 0, "stopped": False}

    async def can_use_tool(name, data, context):
        if name == "AskUserQuestion":
            if state["answered"] >= spec["answer_rounds"]:
                state["stopped"] = True
                return PermissionResultDeny(message="This run gives no answers; it stops here.", interrupt=True)
            state["answered"] += 1
            answers = evals.choose_answers(data.get("questions") or [], spec.get("answers"))
            return PermissionResultAllow(updated_input=dict(data, answers=answers))
        if name in WRITERS:
            path = data.get("file_path") or data.get("notebook_path") or ""
            if path and not inside(os.path.join(spec["cwd"], path), spec["allowed_roots"]):
                return PermissionResultDeny(message="Writes outside the workspace are refused in this run.")
        return PermissionResultAllow(updated_input=data)

    async def keep_open(data, tool_use_id, context):
        return {}

    options = ClaudeAgentOptions(
        cwd=spec["cwd"], setting_sources=["project"], mcp_servers={}, extra_args={"strict-mcp-config": None},
        permission_mode="default", max_turns=spec["max_turns"], model=spec.get("model"), cli_path=spec.get("cli"),
        can_use_tool=can_use_tool, hooks={"PreToolUse": [HookMatcher(matcher=None, hooks=[keep_open])]})
    async with ClaudeSDKClient(options=options) as client:
        for turn, prompt in enumerate(spec["prompts"], 1):
            emit({"_turn": turn, "_round": 0})
            await client.query(prompt)
            async for message in client.receive_response():
                record(message)
            if state["stopped"]:
                emit({"_stopped": "question"})
                break
    emit({"_answered": state["answered"]})


if __name__ == "__main__":
    asyncio.run(main())
