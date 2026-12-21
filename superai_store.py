"""SQLite transactions, schema upgrades and durable records shared by CLI and worker."""

from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
from uuid import uuid4

APPLICATION_ID = 0x53414D31
ARCHIVE_ID = 0x53414D42


class UserError(ValueError):
    pass


def sync_directory(path):
    """Make a newly created file's directory entry durable on Linux."""
    if os.name == "posix":
        descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)



def now():
    return datetime.now(timezone.utc).isoformat()



@contextmanager
def database(path, allow_archive=False):
    path = Path(path).expanduser().resolve()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        if os.name == "posix":
            os.fchmod(descriptor, 0o600)
        os.fsync(descriptor)
        os.close(descriptor)
        sync_directory(path.parent)
    except FileExistsError:
        pass
    if os.name == "posix":
        os.chmod(path, 0o600)
    db = sqlite3.connect(path, timeout=10, isolation_level=None)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA synchronous=FULL")
        observed_id = db.execute("PRAGMA application_id").fetchone()[0]
        db.execute("BEGIN" if allow_archive and observed_id == ARCHIVE_ID else "BEGIN IMMEDIATE")
        application_id = db.execute("PRAGMA application_id").fetchone()[0]
        if not application_id:
            if db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
                raise UserError("该文件已包含其他数据库，请选择独立资料库")
            db.execute(f"PRAGMA application_id={APPLICATION_ID}")
            db.execute("PRAGMA user_version=9")
            statements = [
                "CREATE TABLE projects (id TEXT PRIMARY KEY, workspace TEXT NOT NULL, boundary TEXT NOT NULL, "
                "mode TEXT NOT NULL DEFAULT 'active')",
                "CREATE TABLE sessions (id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id))",
                "CREATE TABLE messages (id INTEGER PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id), "
                "role TEXT NOT NULL, text TEXT NOT NULL, source TEXT NOT NULL UNIQUE, observed_at TEXT NOT NULL, "
                "source_file TEXT, source_line INTEGER)",
                "CREATE TABLE runs (id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id), "
                "task TEXT NOT NULL, workspace TEXT NOT NULL, context_ids TEXT NOT NULL, prompt TEXT NOT NULL, "
                "prompt_hash TEXT NOT NULL, state TEXT NOT NULL, answer TEXT, diagnostic TEXT, "
                "output_dir TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, "
                "context_selection TEXT, execution TEXT, stop_requested TEXT, stop_reason TEXT, "
                "stop_confirmation TEXT, stop_evidence TEXT)",
                "CREATE TABLE revocations (message_id INTEGER PRIMARY KEY REFERENCES messages(id), "
                "reason TEXT NOT NULL, observed_at TEXT NOT NULL)",
                "CREATE TABLE tasks (id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id), "
                "title TEXT NOT NULL, request TEXT NOT NULL, status TEXT NOT NULL, plan_version INTEGER NOT NULL, "
                "dispatched_plan_version INTEGER, "
                "created_at TEXT NOT NULL, updated_at TEXT NOT NULL)",
                "CREATE TABLE task_events (id INTEGER PRIMARY KEY, task_id TEXT NOT NULL REFERENCES tasks(id), "
                "kind TEXT NOT NULL, actor TEXT NOT NULL, agent TEXT, body TEXT NOT NULL, reference TEXT, "
                "observed_at TEXT NOT NULL)",
                "CREATE INDEX task_events_order ON task_events(task_id,id)",
                "CREATE INDEX active_workspace ON runs(workspace) WHERE state='unknown'",
            ]
            for statement in statements:
                db.execute(statement)
        elif application_id != APPLICATION_ID and not (allow_archive and application_id == ARCHIVE_ID):
            raise UserError("资料库类型或版本不支持，请保留原文件；历史备份只允许查询")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if application_id == ARCHIVE_ID and allow_archive:
            if version not in (3, 4, 5, 6, 7, 8, 9, 10):
                raise UserError("历史备份版本不支持")
            yield db
            db.commit()
            return
        if version == 1:
            db.execute("ALTER TABLE runs ADD COLUMN context_selection TEXT")
            db.execute("PRAGMA user_version=2")
            version = 2
        if version == 2:
            db.execute("ALTER TABLE runs ADD COLUMN execution TEXT")
            db.execute("PRAGMA user_version=3")
            version = 3
        if version == 3:
            db.execute("CREATE TABLE revocations(message_id INTEGER PRIMARY KEY REFERENCES messages(id), "
                       "reason TEXT NOT NULL, observed_at TEXT NOT NULL)")
            db.execute("PRAGMA user_version=4")
            version = 4
        if version == 4:
            db.execute("ALTER TABLE projects ADD COLUMN mode TEXT NOT NULL DEFAULT 'active'")
            db.execute("PRAGMA user_version=5")
            version = 5
        if version == 5:
            db.execute("DROP INDEX IF EXISTS active_project")
            run_columns = {row[1] for row in db.execute("PRAGMA table_info(runs)")}
            if "workspace" in run_columns:
                db.execute("CREATE INDEX IF NOT EXISTS active_workspace ON runs(workspace) WHERE state='unknown'")
            db.execute("PRAGMA user_version=6")
            version = 6
        if version == 6:
            existing_columns = {row[1] for row in db.execute("PRAGMA table_info(runs)")}
            for column in ("stop_requested TEXT", "stop_reason TEXT", "stop_confirmation TEXT", "stop_evidence TEXT"):
                if column.split()[0] not in existing_columns:
                    db.execute(f"ALTER TABLE runs ADD COLUMN {column}")
            db.execute("PRAGMA user_version=7")
            version = 7
        if version == 7:
            db.execute("CREATE TABLE tasks (id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id), "
                       "title TEXT NOT NULL, request TEXT NOT NULL, status TEXT NOT NULL, plan_version INTEGER NOT NULL, "
                       "created_at TEXT NOT NULL, updated_at TEXT NOT NULL)")
            db.execute("CREATE TABLE task_events (id INTEGER PRIMARY KEY, task_id TEXT NOT NULL REFERENCES tasks(id), "
                       "kind TEXT NOT NULL, actor TEXT NOT NULL, agent TEXT, body TEXT NOT NULL, reference TEXT, "
                       "observed_at TEXT NOT NULL)")
            db.execute("CREATE INDEX task_events_order ON task_events(task_id,id)")
            db.execute("PRAGMA user_version=8")
            version = 8
        if version == 8:
            db.execute("ALTER TABLE tasks ADD COLUMN dispatched_plan_version INTEGER")
            db.execute("PRAGMA user_version=9")
            version = 9
        if version == 9:
            db.execute("CREATE TABLE workstation_turns (id TEXT PRIMARY KEY, request TEXT NOT NULL, "
                       "project TEXT REFERENCES projects(id), state TEXT NOT NULL, reply TEXT, plan TEXT, "
                       "diagnostic TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)")
            db.execute("CREATE TABLE workstation_tasks (turn_id TEXT NOT NULL REFERENCES workstation_turns(id), "
                       "task_id TEXT NOT NULL UNIQUE REFERENCES tasks(id), agent TEXT NOT NULL, "
                       "PRIMARY KEY(turn_id,task_id))")
            db.execute("PRAGMA user_version=10")
            version = 10
        if version != 10:
            raise UserError("资料库类型或版本不支持，请保留原文件")
        yield db
        db.commit()
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()



def project_record(db, project):
    row = db.execute("SELECT * FROM projects WHERE id=?", (project,)).fetchone()
    if not row:
        raise UserError("项目尚未登记")
    result = dict(row)
    result.setdefault("mode", "active")
    return result



def inspect(path, attempt):
    with database(path, allow_archive=True) as db:
        row = db.execute("SELECT * FROM runs WHERE id=?", (attempt,)).fetchone()
        if not row:
            raise UserError("运行记录不存在")
        result = dict(row)
    result["context_ids"] = json.loads(result["context_ids"])
    result["context_selection"] = json.loads(result["context_selection"]) if result["context_selection"] else None
    result["execution"] = json.loads(result["execution"]) if result["execution"] else None
    return result



def atomic_json(file, value):
    temporary = file.with_name(file.name + "." + uuid4().hex + ".tmp")
    try:
        with temporary.open("x", encoding="utf-8") as stream:
            stream.write(encode(value))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, file)
        sync_directory(file.parent)
    finally:
        temporary.unlink(missing_ok=True)

