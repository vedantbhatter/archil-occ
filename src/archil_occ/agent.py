"""An LLM coding agent whose only tool is bash on a transaction's branch.

Every command the model runs goes through Txn.exec, so the model's reads land
in the transaction's read set without the model knowing or cooperating.
Uses OpenRouter's OpenAI-compatible chat completions API.
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field

import httpx

from .store import Txn

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_MODEL = "anthropic/claude-sonnet-5.5"

SYSTEM = """You are a coding agent working alone in a small repository. Your working \
directory is the repository root.

You have one tool, bash. Each call runs in a fresh Linux VM (Ubuntu, python3, no \
pytest): files in the repository persist between calls, but nothing else does \
(no shell variables, no /tmp, no cd). Do not use git and do not install packages.

Work in small steps: look at the relevant files, make the change, and run the \
tests with `{test_cmd}` before finishing. {test_note} Keep the \
change focused on the task. When you are done, reply with a one-paragraph summary \
and no tool call."""

BASH_TOOL = {
    "type": "function",
    "function": {
        "name": "bash",
        "description": "Run a bash command (or script) from the repository root and return its output.",
        "parameters": {
            "type": "object",
            "properties": {"command": {"type": "string", "description": "The bash command to run."}},
            "required": ["command"],
        },
    },
}


@dataclass
class AgentRun:
    model: str
    steps: int = 0
    tool_calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_usd: float = 0.0
    llm_seconds: float = 0.0
    finished: bool = False
    summary: str = ""
    commands: list[str] = field(default_factory=list)
    resumes: int = 0
    messages: list[dict] = field(default_factory=list, repr=False)


def _chat(client: httpx.Client, body: dict) -> dict:
    last = None
    for attempt in range(6):
        try:
            r = client.post(OPENROUTER_URL, json=body)
        except httpx.HTTPError as e:
            last = e
            time.sleep(2 * (attempt + 1))
            continue
        if r.status_code in (408, 429) or r.status_code >= 500:
            last = RuntimeError(f"{r.status_code} {r.text[:200]}")
            time.sleep(2 * (attempt + 1))
            continue
        if r.status_code >= 400:
            raise RuntimeError(f"OpenRouter {r.status_code}: {r.text[:500]}")
        data = r.json()
        if "choices" not in data:  # OpenRouter can return 200 with an error body
            last = RuntimeError(str(data)[:300])
            time.sleep(2 * (attempt + 1))
            continue
        return data
    raise RuntimeError(f"OpenRouter request failed after retries: {last}")


def _clip(s: str, n: int = 6000) -> str:
    return s if len(s) <= n else s[: n // 2] + f"\n...[{len(s) - n} chars clipped]...\n" + s[-n // 2:]


RESUME = """While you were working, other people committed changes to this repository. \
Your edits have been re-applied on top of the latest version, so the working tree now \
contains both. Below is a diff of what changed underneath you in files you had looked at \
(your own edits are not shown).

Decide whether your work is still correct and complete given these changes. If it needs \
updating, update it; if you ran tests before, run them again. Do not redo work that is \
still valid and do not revert the other changes. Reply with a short summary and no tool \
call when done.

{delta}"""


DEFAULT_TEST_CMD = "python3 -m unittest discover -s tests -q"


def run_agent(txn: Txn, prompt: str, *, model: str = DEFAULT_MODEL, max_steps: int = 25,
              max_tokens: int = 4096, resume: AgentRun | None = None, delta: str = "",
              test_cmd: str = DEFAULT_TEST_CMD, test_note: str = "") -> AgentRun:
    """Run the agent on a transaction. With `resume`, continue an earlier conversation
    on a rebased transaction, telling the model what changed underneath it."""
    if resume is None:
        run = AgentRun(model=model)
        run.messages = [{"role": "system", "content": SYSTEM.format(test_cmd=test_cmd, test_note=test_note)}, {"role": "user", "content": prompt}]
    else:
        run = resume
        run.resumes += 1
        run.finished = False
        run.messages.append({"role": "user", "content": RESUME.format(delta=delta or "(no textual diff available)")})
        max_steps += run.steps
    messages = run.messages
    headers = {"Authorization": f"Bearer {os.environ['OPENROUTER_API_KEY']}"}
    with httpx.Client(timeout=180, headers=headers) as client:
        while run.steps < max_steps:
            run.steps += 1
            t0 = time.time()
            data = _chat(client, {"model": model, "messages": messages, "tools": [BASH_TOOL],
                                  "max_tokens": max_tokens, "usage": {"include": True}})
            run.llm_seconds += time.time() - t0
            u = data.get("usage") or {}
            run.prompt_tokens += u.get("prompt_tokens", 0)
            run.completion_tokens += u.get("completion_tokens", 0)
            run.cost_usd += float(u.get("cost") or 0)
            msg = data["choices"][0]["message"]
            calls = msg.get("tool_calls") or []
            keep = {"role": "assistant", "content": msg.get("content") or ""}
            if calls:
                keep["tool_calls"] = calls
            messages.append(keep)
            if not calls:
                run.finished, run.summary = True, (msg.get("content") or "").strip()
                break
            for call in calls:
                try:
                    cmd = json.loads(call["function"]["arguments"] or "{}").get("command", "")
                except json.JSONDecodeError:
                    cmd = ""
                if not cmd:
                    result = "error: bash needs a non-empty 'command' string"
                else:
                    run.tool_calls += 1
                    run.commands.append(cmd)
                    out = txn.exec(cmd)
                    result = f"exit code {out.exit_code}\n{out.stdout}"
                    if out.stderr:
                        result += f"\n[stderr]\n{out.stderr}"
                messages.append({"role": "tool", "tool_call_id": call["id"], "content": _clip(result)})
    return run


class agent_task:
    """A runner task backed by an LLM agent. Supports resume after a rebase."""

    def __init__(self, prompt: str, **kw):
        self.prompt, self.kw = prompt, kw

    def __call__(self, txn: Txn) -> AgentRun:
        return run_agent(txn, self.prompt, **self.kw)

    def resume(self, txn: Txn, info: AgentRun, delta: str) -> AgentRun:
        return run_agent(txn, self.prompt, resume=info, delta=delta, **self.kw)
