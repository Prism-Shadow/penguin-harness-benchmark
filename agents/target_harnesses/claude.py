"""Claude Code's noninteractive Anthropic Messages adapter."""

import base64
import json
import mimetypes

from .common import Invocation, Outcome, TargetRequest, Unsupported, json_lines, materialize_state


def prepare(req: TargetRequest) -> Invocation:
    model = req.model
    if model["protocol"] != "anthropic-messages":
        raise Unsupported("Claude Code requires an Anthropic Messages endpoint")
    thinking = model.get("thinking")
    if thinking and thinking not in {"low", "medium", "high", "xhigh", "max"}:
        raise Unsupported(f"Claude Code cannot set reasoning effort {thinking!r}")
    materialize_state(
        req,
        workspace=req.work_dir,
        skills_dir=req.work_dir / ".claude" / "skills",
        instructions=req.work_dir / "CLAUDE.md",
    )
    argv = [
        req.executable, "--print", "--verbose", "--input-format", "stream-json",
        "--output-format", "stream-json", "--model", model["model"],
        "--permission-mode", "dontAsk", "--allowedTools", "Read,Write,Edit,Bash,Glob,Grep",
        "--disallowedTools", "WebSearch,WebFetch",
        "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
        "--no-session-persistence", "--setting-sources", "project",
    ]
    if thinking:
        argv.extend(["--effort", thinking])
    # Claude's SDK appends /v1/messages itself, including at gateway prefixes.
    base_url = model["base_url"].rstrip("/").removesuffix("/v1")
    env = {
        "ANTHROPIC_BASE_URL": base_url,
        "ANTHROPIC_API_KEY": req.api_key,
        "CLAUDE_CONFIG_DIR": str(req.home / ".claude"),
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
        "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
        "CLAUDE_CODE_SUBAGENT_MODEL": model["model"],
        "ANTHROPIC_DEFAULT_HAIKU_MODEL": model["model"],
        "ANTHROPIC_DEFAULT_SONNET_MODEL": model["model"],
        "ANTHROPIC_DEFAULT_OPUS_MODEL": model["model"],
    }
    content = []
    for image in req.images:
        media_type = mimetypes.guess_type(image.name)[0]
        if media_type not in {"image/png", "image/jpeg", "image/gif", "image/webp"}:
            raise Unsupported(f"Claude Code cannot attach image type {media_type!r}")
        data = base64.b64encode(image.read_bytes()).decode("ascii")
        content.append({"type": "image", "source": {"type": "base64", "media_type": media_type, "data": data}})
    content.append({"type": "text", "text": req.prompt})
    user_message = {"type": "user", "message": {"role": "user", "content": content}}
    return Invocation(argv=argv, env=env, stdin=json.dumps(user_message, ensure_ascii=False) + "\n")


def parse(req: TargetRequest, stdout: str, stderr: str) -> Outcome:
    events = json_lines(stdout)
    result = next((event for event in reversed(events) if event.get("type") == "result"), None)
    if result is None:
        raise ValueError("Claude Code trace has no final result")
    if result.get("is_error") or result.get("subtype") != "success":
        raise ValueError(f"Claude Code reported {result.get('subtype')!r}")
    return Outcome(
        answer=result.get("result", ""),
        events=events,
        usage=result.get("usage") or {},
        metadata={"model_usage": result.get("modelUsage") or {}},
    )
