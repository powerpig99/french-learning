"""Zero-API-key pluggable LLM router (agent_handoff default + optional mlx_local / colab_cli)."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel
from rich.console import Console

from fr_media.config import PipelineConfig

console = Console()
T = TypeVar("T", bound=BaseModel)
TItem = TypeVar("TItem")


def split_balanced(items: list[TItem], max_per_shard: int) -> list[list[TItem]]:
    """
    Partition `items` into the minimum number of balanced contiguous shards,
    each containing at most `max_per_shard` items (differing in size by at most 1).
    """
    if not items:
        return []
    if max_per_shard <= 0 or len(items) <= max_per_shard:
        return [list(items)]
    num_shards = math.ceil(len(items) / max_per_shard)
    base, rem = divmod(len(items), num_shards)
    shards: list[list[TItem]] = []
    pos = 0
    for idx in range(num_shards):
        size = base + (1 if idx < rem else 0)
        shards.append(items[pos : pos + size])
        pos += size
    return shards


def cleanup_stale_task_files(
    tasks_dir: Path, patterns: list[str], *, keep: set[Path] | None = None
) -> None:
    """Remove stale request/manifest files matching `patterns` without touching responses."""
    if not tasks_dir.exists():
        return
    keep_resolved = {p.resolve() for p in (keep or set())}
    for pat in patterns:
        for path in tasks_dir.glob(pat):
            if path.is_file() and path.resolve() not in keep_resolved:
                path.unlink()


class AgentHandoffPending(RuntimeError):
    """Raised when agent_handoff writes a task request and waits for the agent response JSON."""

    def __init__(self, request_path: Path, response_path: Path, prompt_path: Path):
        self.request_path = request_path
        self.response_path = response_path
        self.prompt_path = prompt_path
        super().__init__(
            f"Agent handoff task written to {request_path}. "
            f"Read {prompt_path} and write valid JSON to {response_path}."
        )


def _strip_json_fences(raw_text: str) -> str:
    text = raw_text.strip()
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, flags=re.DOTALL)
    if m:
        return m.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start : end + 1]
    return text


def run_mlx_local_structured(
    prompt_path: Path,
    payload: BaseModel,
    response_model: type[T],
    cfg: PipelineConfig,
) -> T:
    """Run local M4 Pro mlx-lm inference with strict Pydantic validation and 1 automatic retry."""
    try:
        from mlx_lm import generate, load
    except ImportError as exc:
        raise RuntimeError(
            "mlx-lm is not installed. Use default `agent_handoff` mode (zero setup) or run "
            "`uv sync --extra local-llm` inside media-track/."
        ) from exc

    system_prompt = prompt_path.read_text(encoding="utf-8")
    user_json = payload.model_dump_json(indent=2)
    model_name = cfg.llm.mlx_local.model
    console.print(f"[cyan]Loading local MLX LLM ({model_name})...[/cyan]")
    model, tokenizer = load(model_name)

    messages = [
        {"role": "system", "content": system_prompt},
        {
            "role": "user",
            "content": (
                "Process this input JSON and return ONLY valid JSON matching the exact schema:\n\n"
                + user_json
            ),
        },
    ]

    last_err: Exception | None = None
    for attempt in range(2):
        prompt_str = tokenizer.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True
        )
        raw_out = generate(
            model,
            tokenizer,
            prompt=prompt_str,
            max_tokens=cfg.llm.mlx_local.max_tokens,
            temp=cfg.llm.mlx_local.temperature,
            verbose=False,
        )
        cleaned = _strip_json_fences(raw_out)
        try:
            data = json.loads(cleaned)
            return response_model.model_validate(data)
        except Exception as exc:
            last_err = exc
            console.print(f"[yellow]Local MLX JSON parse/validation retry ({attempt + 1}/2): {exc}[/yellow]")
            messages.append({"role": "assistant", "content": raw_out})
            messages.append(
                {
                    "role": "user",
                    "content": f"Your previous JSON failed schema validation: {exc}. Return ONLY corrected valid JSON.",
                }
            )
    raise RuntimeError(f"mlx_local LLM failed schema validation after 2 attempts: {last_err}")


def dispatch_or_prepare_task(
    *,
    request_payload: BaseModel,
    request_path: Path,
    response_path: Path,
    prompt_path: Path,
    response_model: type[T],
    cfg: PipelineConfig,
    backend_override: str | None = None,
) -> T | None:
    """
    Write request_path.
    - In `agent_handoff`: returns None (caller instructs user/agent to populate response_path).
    - In `mlx_local`: runs local mlx-lm, writes response_path, and returns validated response.
    - In `colab_cli`: writes request_path and instructs remote batch execution.
    """
    request_path.parent.mkdir(parents=True, exist_ok=True)
    request_path.write_text(request_payload.model_dump_json(indent=2), encoding="utf-8")
    backend = backend_override or cfg.llm.backend

    if backend == "agent_handoff":
        return None
    if backend == "mlx_local":
        result = run_mlx_local_structured(prompt_path, request_payload, response_model, cfg)
        response_path.write_text(result.model_dump_json(indent=2), encoding="utf-8")
        return result
    if backend == "colab_cli":
        console.print(
            f"[yellow]colab_cli LLM task staged at {request_path}. "
            f"Run on Colab or switch to default `agent_handoff` / `mlx_local`.[/yellow]"
        )
        return None
    raise ValueError(f"Unsupported LLM backend: {backend}")


def load_validated_response(response_path: Path, response_model: type[T]) -> T:
    if not response_path.exists():
        raise FileNotFoundError(
            f"Expected LLM response file not found: {response_path}\n"
            f"Complete the staged task (see AGENT_WORKFLOW.md) and re-run."
        )
    raw = response_path.read_text(encoding="utf-8")
    cleaned = _strip_json_fences(raw)
    return response_model.model_validate_json(cleaned)
