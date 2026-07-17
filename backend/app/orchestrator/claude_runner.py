"""Wraps `claude -p` headless invocations as async agent calls.

No Anthropic API key is used or required — this rides the operator's
existing Claude Code / Claude Team authentication. Each call is stateless:
all context an agent needs must be embedded in the prompt string.

Streams `--output-format stream-json` line by line rather than waiting for
the final result (Phase 16) — this is what lets the task detail page show
real tool-call-level steps (Write/Edit/Read/Bash) as the agent works,
instead of only finding out what happened after the whole call returns.
"""
import asyncio
import json
import os
import time
from dataclasses import dataclass
from typing import Awaitable, Callable, Optional


class ClaudeCallError(Exception):
    pass


@dataclass
class AgentResult:
    text: str
    model: str
    duration_ms: int
    cost_usd: float
    session_id: str
    is_error: bool


def _summarize_tool_use(tool_name: str, tool_input: dict) -> str:
    path = tool_input.get("file_path") or tool_input.get("path")
    basename = os.path.basename(path) if path else None
    if tool_name == "Write":
        return f"Writing {basename or 'a file'}"
    if tool_name == "Edit":
        return f"Editing {basename or 'a file'}"
    if tool_name == "Read":
        return f"Reading {basename or 'a file'}"
    if tool_name == "Bash":
        command = (tool_input.get("command") or "").strip()
        return f"Running: {command[:70]}" + ("…" if len(command) > 70 else "")
    return f"Using {tool_name}"


OnStep = Callable[[str, str], Awaitable[None]]  # (tool_name, summary) -> None


DEFAULT_ALLOWED_TOOLS = "Write,Edit,Bash(mkdir:*)"


async def run_agent(
    prompt: str, model: str, cwd: str, timeout_s: float = 300.0, on_step: Optional[OnStep] = None,
    allowed_tools: str = DEFAULT_ALLOWED_TOOLS,
) -> AgentResult:
    """Invoke `claude -p` headless with the given model and prompt.

    Runs in `cwd` so file-writing agents (frontend/backend devs) land
    their output in the right place on disk. `on_step`, if given, is
    awaited once per tool call the agent makes (Write/Edit/Read/Bash/...),
    as the stream reveals it — real execution visibility, not a
    reconstruction after the fact. `allowed_tools` defaults to the
    write-capable set devs need; QA calls override this with a
    read+execute-only set (no Write/Edit) so it can actually run
    validation commands instead of only reading files (see
    app/agents/prompts.py qa_review_prompt).
    """
    start = time.monotonic()
    proc = await asyncio.create_subprocess_exec(
        "claude",
        "-p", prompt,
        "--model", model,
        "--output-format", "stream-json",
        "--include-partial-messages",
        "--verbose",
        "--allowedTools", allowed_tools,
        cwd=cwd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )

    result_payload = None
    stderr_tail = b""

    async def _consume_stdout():
        nonlocal result_payload
        seen_tool_use_ids = set()
        async for raw_line in proc.stdout:
            line = raw_line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue

            if event.get("type") == "assistant" and on_step:
                for block in event.get("message", {}).get("content", []):
                    if block.get("type") != "tool_use":
                        continue
                    # Each tool_use block reappears in later `assistant`
                    # snapshots as it streams; only act once it has an id
                    # we haven't summarized yet, so one real action doesn't
                    # get reported as multiple steps.
                    block_id = block.get("id")
                    if not block_id or block_id in seen_tool_use_ids:
                        continue
                    seen_tool_use_ids.add(block_id)
                    summary = _summarize_tool_use(block.get("name", "?"), block.get("input", {}) or {})
                    await on_step(block.get("name", "?"), summary)

            if event.get("type") == "result":
                result_payload = event

    async def _consume_stderr():
        nonlocal stderr_tail
        async for raw_line in proc.stderr:
            stderr_tail = (stderr_tail + raw_line)[-2000:]

    try:
        await asyncio.wait_for(
            asyncio.gather(_consume_stdout(), _consume_stderr(), proc.wait()),
            timeout=timeout_s,
        )
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        raise ClaudeCallError(f"claude -p timed out after {timeout_s}s (model={model})")

    if proc.returncode != 0:
        raise ClaudeCallError(
            f"claude -p exited {proc.returncode} (model={model}): {stderr_tail.decode(errors='replace')}"
        )
    if result_payload is None:
        raise ClaudeCallError(f"claude -p produced no result event (model={model}): {stderr_tail.decode(errors='replace')}")

    elapsed_ms = int((time.monotonic() - start) * 1000)

    return AgentResult(
        text=result_payload.get("result", ""),
        model=model,
        duration_ms=result_payload.get("duration_ms", elapsed_ms),
        cost_usd=result_payload.get("total_cost_usd", 0.0),
        session_id=result_payload.get("session_id", ""),
        is_error=result_payload.get("is_error", False),
    )
