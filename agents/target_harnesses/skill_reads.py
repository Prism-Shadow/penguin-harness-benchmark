"""Verify experiment Skill contents in model-visible native tool results."""

import hashlib
import json
import re
from dataclasses import dataclass

from .common import standalone_skill_name


@dataclass(frozen=True)
class SkillDocument:
    path: str
    workspace_path: str
    sha256: str
    text: str


def skill_documents(source):
    if source is None:
        return []
    single = source / "SKILL.md"
    if single.is_file():
        name = standalone_skill_name(single)
        entries = [(single, f"skills/{name}/SKILL.md")]
    else:
        entries = [(path, path.relative_to(source).as_posix())
                   for path in sorted((source / "skills").glob("*/SKILL.md")) if path.is_file()]
    documents = []
    for path, workspace_path in entries:
        data = path.read_bytes()
        text = data.decode("utf-8")
        if not text.strip():
            raise ValueError(f"Empty experiment Skill: {workspace_path}")
        documents.append(SkillDocument(path.relative_to(source).as_posix(), workspace_path,
                                       hashlib.sha256(data).hexdigest(), text))
    return documents


def reader_prompt(reader, docs, task):
    if docs:
        manifest = "\n".join(f"- {d.workspace_path}" for d in docs)
        index = ("The experiment installed the following Skill files in the task workspace. "
                 "Before solving, use a native tool to read the full content of each listed file "
                 "(for example, cat the exact paths).\n" + manifest)
    else:
        index = "The experiment installed no task-solving Skill files."
    return f"{reader}\n{index}\n\n{task}"


def _text(blocks):
    if isinstance(blocks, str):
        return blocks
    return "\n".join(b["text"] for b in blocks or [] if isinstance(b, dict)
                     and b.get("type") == "text" and isinstance(b.get("text"), str))


def _calls(harness, events):
    """Yield (event index, tool name, arguments, successful model-visible output)."""
    calls = {}
    for i, event in enumerate(events):
        kind = event.get("type")
        if harness == "codex" and kind == "item.completed":
            item = event.get("item", {})
            if (item.get("type") == "command_execution" and item.get("exit_code") == 0
                    and item.get("status") == "completed"):
                yield i, "exec_command", {"cmd": item["command"]}, item["aggregated_output"]
        elif harness == "penguin" and kind == "model_msg" and not event.get("origin"):
            p = event["payload"]
            if p.get("type") == "tool_call":
                calls[p["tool_call_id"]] = (p["name"], json.loads(p["arguments"]))
            elif p.get("type") == "tool_call_output" and p.get("status") == "completed":
                name, args = calls.get(p.get("tool_call_id"), ("", {}))
                yield i, name, args, _text(p.get("output"))
        elif harness == "dsh":
            if kind == "tool_call":
                calls[event["callId"]] = (event["tool"], event["input"])
            elif kind == "tool_result" and event.get("status") == "completed":
                name, args = calls.get(event.get("callId"), ("", {}))
                output = _text(event.get("result"))
                if name == "skill":
                    # Native DSH activation separates the loaded Markdown body
                    # from its resource listing, omitting the YAML frontmatter.
                    match = re.fullmatch(
                        r'<skill_content name="([^"\n]+)">\n<skill_resources>\n'
                        r'Base directory for this skill: ([^\r\n]+)\n'
                        r'.*?</skill_resources>\n\n<skill_instructions>\n'
                        r'(.*?)\n</skill_instructions>\n</skill_content>\s*', output, re.S,
                    )
                    if match and match[1] == args.get("name"):
                        yield i, "skill_body", {"path": match[2] + "/SKILL.md"}, match[3]
                else:
                    yield i, name, args, output
        elif harness == "pi" and kind == "message_end":
            m = event["message"]
            if m.get("role") == "assistant":
                for b in m.get("content", []):
                    if b.get("type") == "toolCall":
                        calls[b["id"]] = (b["name"], b["arguments"])
            elif m.get("role") == "toolResult" and not m.get("isError"):
                name, args = calls.get(m.get("toolCallId"), ("", {}))
                yield i, name, args, _text(m.get("content"))
        elif harness == "claude" and kind in ("assistant", "user"):
            for b in event.get("message", {}).get("content", []):
                if not isinstance(b, dict):
                    continue
                if kind == "assistant" and b.get("type") == "tool_use":
                    calls[b["id"]] = (b["name"], b["input"])
                elif kind == "user" and b.get("type") == "tool_result" and not b.get("is_error"):
                    name, args = calls.get(b.get("tool_use_id"), ("", {}))
                    yield i, name, args, _text(b.get("content"))
                elif (kind == "user" and event.get("isSynthetic") and b.get("type") == "text"
                      and b.get("text", "").startswith("Base directory for this skill: ")):
                    # Claude's native Skill activation injects the full Markdown body in a
                    # separate session message. Its preceding "Launching skill" receipt is metadata.
                    base, sep, body = b["text"].partition("\n\n")
                    path = base.removeprefix("Base directory for this skill: ").strip()
                    if sep:
                        yield i, "skill_body", {"path": path + "/SKILL.md"}, body


_NUMBER = re.compile(r"^[ \t]*\d+(?:\t|→|:\s?|\|\s?)", re.MULTILINE)


def _read_through(output, lines, start):
    # Native windows and shell pagination may distribute a long file over several calls.
    # Only advance through consecutive full lines of the source in their original order.
    end = start
    for candidate in (output, _NUMBER.sub("", output)):
        shown = candidate.splitlines()
        for offset, first in enumerate(shown):
            if first != lines[start]:
                continue
            pos = start + 1
            while pos < len(lines) and offset + pos - start < len(shown):
                if shown[offset + pos - start] != lines[pos]:
                    break
                pos += 1
            end = max(end, pos)
            if pos == len(lines):
                return end
    return end


def _skill_body(text):
    # Claude Skill omits YAML frontmatter in its native activation message.
    return re.sub(r"\A---\r?\n.*?\r?\n---(?:\r?\n|\Z)", "", text, count=1, flags=re.S).strip("\r\n")


def read_receipt(harness, events, docs):
    files = [{"path": d.path, "sha256": d.sha256, "event_index": None} for d in docs]
    if not docs:
        return {"status": "not_applicable", "files": files}
    progress = [0] * len(docs)
    lines = [doc.text.splitlines() for doc in docs]
    paths = [re.compile(r"(?<![\w.-])" + re.escape(doc.workspace_path) + r"(?![\w./-])") for doc in docs]
    for i, name, args, output in _calls(harness, events):
        if name.lower() not in {"read", "read_file", "bash", "exec_command", "skill_body"}:
            continue
        ref = args.get("path") or args.get("file_path") or args.get("command") or args.get("cmd") or ""
        for n, (doc, evidence) in enumerate(zip(docs, files)):
            if evidence["event_index"] is not None or not paths[n].search(ref):
                continue
            if name == "skill_body":
                body = _skill_body(doc.text).splitlines()
                complete = bool(body) and _read_through(output, body, 0) == len(body)
            else:
                progress[n] = _read_through(output, lines[n], progress[n])
                complete = progress[n] == len(lines[n])
            if complete:
                evidence["event_index"] = i
    status = "verified" if all(f["event_index"] is not None for f in files) else "missing"
    return {"status": status, "files": files}
