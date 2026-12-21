"""Read Codex rollouts and inventory their metadata without modifying source files."""

from collections import Counter, defaultdict
from contextlib import contextmanager
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


class HistoryError(ValueError):
    pass


@contextmanager
def source_stream(file):
    """Yield decompressed bytes. Decompression failures invalidate the whole import."""
    file = Path(file).expanduser().resolve()
    if file.name.endswith(".jsonl"):
        with file.open("rb") as stream:
            yield stream
        return
    if not file.name.endswith(".jsonl.zst"):
        raise HistoryError("请选择 .jsonl 或 .jsonl.zst 会话文件")
    try:
        from compression import zstd
    except ImportError:
        zstd = None
    if zstd is not None:
        with zstd.open(file, "rb") as stream:
            yield stream
        return
    executable = shutil.which("zstd")
    if not executable:
        raise HistoryError("读取压缩会话需要 Python 3.14 的 compression.zstd 或 PATH 中的 zstd")
    with tempfile.TemporaryFile() as errors:
        process = subprocess.Popen([executable, "--decompress", "--stdout", "--", str(file)],
                                   stdout=subprocess.PIPE, stderr=errors)
        try:
            yield process.stdout
            process.stdout.close()
            if process.wait(timeout=30):
                raise HistoryError(f"压缩会话解码失败，请保留原件 {file.name}")
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
            process.stdout.close()


def records(file):
    """Yield line numbers and complete JSON records, plus one explicit live-tail marker."""
    try:
        with source_stream(file) as stream:
            for line_number, raw in enumerate(stream, 1):
                if not raw.strip():
                    continue
                try:
                    record = json.loads(raw.decode("utf-8-sig"))
                except (json.JSONDecodeError, UnicodeError):
                    if not raw.endswith(b"\n"):
                        yield line_number, None
                        return
                    raise HistoryError(f"会话格式错误，文件 {Path(file).name} 第 {line_number} 行") from None
                if not isinstance(record, dict) or not isinstance(record.get("payload", {}), dict):
                    raise HistoryError(f"会话记录格式错误，文件 {Path(file).name} 第 {line_number} 行")
                yield line_number, record
    except (OSError, EOFError, ValueError) as error:
        if isinstance(error, HistoryError):
            raise
        raise HistoryError(f"读取会话失败 {Path(file).name}，{type(error).__name__}") from error


def metadata(file):
    """Read only session identity and source metadata for the discovery catalog."""
    for line_number, record in records(file):
        if record is None:
            break
        if record.get("type") == "session_meta":
            payload = record["payload"]
            session_id = payload.get("id")
            if not isinstance(session_id, str) or not session_id:
                raise HistoryError(f"会话标识无效 {Path(file).name}")
            return {"sessionId": session_id, "cwd": payload.get("cwd"),
                    "timestamp": payload.get("timestamp", record.get("timestamp")),
                    "originator": payload.get("originator"), "source": payload.get("source")}
        if line_number >= 50:
            break
    raise HistoryError(f"文件缺少 session_meta.id {Path(file).name}")


def discover(home):
    home = Path(home).expanduser().resolve()
    if not home.is_dir():
        raise HistoryError("Codex 目录不存在")
    sessions = {}
    failures = []
    files = sorted({file for folder in ("sessions", "archived_sessions")
                    for pattern in ("*.jsonl", "*.jsonl.zst") for file in (home / folder).rglob(pattern)})
    for file in files:
        try:
            item = metadata(file)
            group = sessions.setdefault(item["sessionId"], {**item, "files": [], "cwds": [], "archived": True})
            group["files"].append(str(file))
            if item["cwd"] and item["cwd"] not in group["cwds"]:
                group["cwds"].append(item["cwd"])
            group["archived"] = group["archived"] and "archived_sessions" in file.relative_to(home).parts
        except (HistoryError, OSError) as error:
            failures.append({"file": str(file), "error": str(error)})
    return {"codexHome": str(home), "fileCount": len(files), "sessionCount": len(sessions),
            "sessions": list(sessions.values()), "failures": failures}


def visible_message(record):
    payload = record.get("payload", {})
    if record.get("type") == "event_msg":
        role = {"user_message": "user", "agent_message": "assistant"}.get(payload.get("type"))
        text = payload.get("message")
        kind = "event"
    elif record.get("type") == "response_item" and payload.get("type") == "message":
        role = payload.get("role")
        content = payload.get("content", [])
        if not isinstance(content, list):
            raise HistoryError("消息 content 格式不支持")
        text = "\n".join(item["text"] for item in content
                         if isinstance(item, dict) and item.get("type") in ("input_text", "output_text")
                         and isinstance(item.get("text"), str))
        kind = "response"
    else:
        return None
    if role not in ("user", "assistant") or not isinstance(text, str) or not text.strip():
        return None
    if role == "assistant" and payload.get("phase") not in (None, "final_answer"):
        return None
    if role == "user" and text.lstrip().startswith(("<environment_context>", "# AGENTS.md instructions",
                                                    "<permissions instructions>", "<turn_aborted>",
                                                    "<send_user_message_question_reply>")):
        return None
    return kind, role, text


def same_visible_event(first, second):
    if first == second:
        return True
    try:
        left = datetime.fromisoformat(first.replace("Z", "+00:00"))
        right = datetime.fromisoformat(second.replace("Z", "+00:00"))
        return abs((left - right).total_seconds()) <= 5
    except (ValueError, TypeError):
        return False


def read_session(files, allow_empty=False):
    session_id = None
    messages = []
    incomplete = 0
    # Names include creation timestamps, so order segments consistently across callers.
    files = sorted({Path(file).expanduser().resolve() for file in files})
    for file in files:
        candidates = []
        file_session = None
        for line_number, record in records(file):
            if record is None:
                incomplete += 1
                break
            if record.get("type") == "session_meta":
                observed = record["payload"].get("id")
                if not isinstance(observed, str) or not observed or (file_session and observed != file_session):
                    raise HistoryError("会话标识无效或不一致")
                file_session = observed
            message = visible_message(record)
            if message:
                timestamp = record.get("timestamp")
                if not isinstance(timestamp, str) or not timestamp:
                    # Strip only compression extension so equivalent encodings have the same identity.
                    timestamp = f"{file.name.removesuffix('.zst')}:{line_number}"
                candidates.append((*message, timestamp, str(file), line_number))
        if not file_session or (session_id and file_session != session_id):
            raise HistoryError("每个文件需有一致的 session_meta.id，一次导入一个会话")
        session_id = file_session
        unmatched = defaultdict(list)
        occurrences = Counter()
        for kind, role, text, timestamp, location, line_number in candidates:
            other = ("response" if kind == "event" else "event", role, text)
            if unmatched[other] and same_visible_event(unmatched[other][-1], timestamp):
                unmatched[other].pop()
                continue
            unmatched[(kind, role, text)].append(timestamp)
            key = (timestamp, role, text)
            occurrence = occurrences[key]
            occurrences[key] += 1
            identity = [session_id, timestamp, role, text]
            # Preserve the existing first-occurrence IDs when migrating the first MVP database.
            if occurrence:
                identity.append(occurrence)
            encoded = json.dumps(identity, ensure_ascii=False, sort_keys=True)
            digest = hashlib.sha256(encoded.encode()).hexdigest()
            messages.append({"role": role, "text": text, "source": f"codex:{session_id}:{digest}",
                             "observed_at": timestamp, "file": location, "line": line_number})
    if not messages and not allow_empty:
        raise HistoryError("所选会话没有可导入的用户消息或助手回答")
    return session_id, messages, incomplete


def read_import_mapping(mapping):
    """Validate explicit source-to-project mappings before any project is changed."""
    mapping = Path(mapping).expanduser().resolve()
    try:
        document = json.loads(mapping.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeError):
        raise HistoryError("导入映射须为 UTF-8 JSON") from None
    if (not isinstance(document, dict) or document.get("format") != "superai-import-map-v1"
            or document.get("boundary") not in ("personal", "company", "public", "unclassified")
            or not isinstance(document.get("projects"), list) or not document["projects"]):
        raise HistoryError("导入映射格式、归属或项目列表无效")
    boundary = document["boundary"]
    prepared = []
    projects_seen = set()
    sessions_seen = set()
    for item in document["projects"]:
        if (not isinstance(item, dict) or not isinstance(item.get("project"), str)
                or not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", item["project"])
                or item["project"] in projects_seen or not isinstance(item.get("sessions"), list)
                or not item["sessions"] or type(item.get("historyOnly", False)) is not bool
                or item.get("boundary", boundary) != boundary):
            raise HistoryError("项目声明、归属或重复项目无效")
        projects_seen.add(item["project"])
        history_only = item.get("historyOnly", False)
        workspace = item.get("workspace")
        if not history_only and (not isinstance(workspace, str) or not workspace.strip()):
            raise HistoryError("活动项目须声明工作目录")
        workspace = (mapping.parent / Path(workspace).expanduser()).resolve() if not history_only else None
        sessions = []
        for session in item["sessions"]:
            if (not isinstance(session, dict) or not isinstance(session.get("sessionId"), str)
                    or not session["sessionId"].strip() or session["sessionId"] in sessions_seen
                    or not isinstance(session.get("files"), list) or not session["files"]
                    or any(not isinstance(file, str) or not file.strip() for file in session["files"])):
                raise HistoryError("会话声明、来源文件或重复会话无效")
            sessions_seen.add(session["sessionId"])
            files = list(dict.fromkeys(str((mapping.parent / Path(file).expanduser()).resolve())
                                       for file in session["files"]))
            sessions.append({"sessionId": session["sessionId"], "files": files})
        prepared.append({"project": item["project"], "workspace": workspace,
                         "historyOnly": history_only, "sessions": sessions})
    return {"mapping": str(mapping), "boundary": boundary, "projects": prepared,
            "mappingHash": hashlib.sha256(json.dumps(document, ensure_ascii=False, sort_keys=True).encode()).hexdigest()}
