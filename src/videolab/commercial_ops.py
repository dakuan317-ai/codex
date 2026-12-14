"""Commercial Studio Operations: SQLite Job Queue, Anti-Double-Spend Lock, Cost Ledger,
Budget Circuit Breaker, Stale-Job Recovery, Disk Cleanup & Safe Path Guard.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sqlite3
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

_LOCK = threading.RLock()
_ACTIVE_AVATAR_DRAFTS: set[str] = set()
_RECOVERED_DB_PATHS: set[str] = set()
_SCHEMA_READY: set[str] = set()
_CANCELED_JOB_IDS: set[str] = set()

# Sensitive host paths that must NEVER be accepted as media/asset inputs
_FORBIDDEN_PATH_PREFIXES = (
    "/etc",
    "/proc",
    "/sys",
    "/dev",
    "/root",
    "/boot",
    "/opt/antigravity/tokens",
)


def _ops_db_path(workspace_dir: str | Path | None = None) -> Path:
    if workspace_dir:
        base = Path(workspace_dir).resolve()
    else:
        repo_root = Path(__file__).resolve().parents[2]
        base = Path(os.getenv("VIDEOLAB_WORKSPACE", str(repo_root / "output" / "videolab_workspace"))).resolve()
    base.mkdir(parents=True, exist_ok=True)
    return base / "videolab_ops.db"


def _connect(workspace_dir: str | Path | None = None) -> sqlite3.Connection:
    db_path = _ops_db_path(workspace_dir)
    conn = sqlite3.connect(str(db_path), timeout=15.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=15000;")
    key = str(db_path)
    if key in _SCHEMA_READY:
        return conn
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS jobs (
            job_id TEXT PRIMARY KEY,
            kind TEXT NOT NULL,
            target_id TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL,
            progress INTEGER NOT NULL DEFAULT 0,
            step TEXT NOT NULL DEFAULT '',
            result_json TEXT NOT NULL DEFAULT '{}',
            error TEXT NOT NULL DEFAULT '',
            cancel_requested INTEGER NOT NULL DEFAULT 0,
            pid INTEGER NOT NULL DEFAULT 0,
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS cost_ledger (
            entry_id TEXT PRIMARY KEY,
            provider TEXT NOT NULL,
            operation TEXT NOT NULL,
            draft_id TEXT NOT NULL DEFAULT '',
            est_usd REAL NOT NULL DEFAULT 0.0,
            actual_usd REAL NOT NULL DEFAULT 0.0,
            duration_sec REAL NOT NULL DEFAULT 0.0,
            status TEXT NOT NULL DEFAULT 'completed',
            note TEXT NOT NULL DEFAULT '',
            day_utc TEXT NOT NULL,
            created_at REAL NOT NULL
        )
        """
    )
    conn.commit()
    _SCHEMA_READY.add(key)
    return conn


# ---------------- Safe Path Sandbox Guard ----------------


def assert_safe_local_path(raw_path: str, workspace_dir: str | Path) -> Path:
    """Block sensitive system/credential paths & directory traversal; enforce workspace sandbox when strict."""
    if not raw_path or not raw_path.strip():
        raise ValueError("路径不能为空")
    s = raw_path.strip()
    if s.startswith(("http://", "https://", "data:")):
        raise ValueError("此处需要本地文件路径，不接受 URL")
    resolved = Path(s).expanduser().resolve()
    res_str = resolved.as_posix()
    low = res_str.lower().replace("\\", "/")
    for bad in _FORBIDDEN_PATH_PREFIXES:
        if low == bad.lower() or low.startswith(bad.lower() + "/"):
            raise PermissionError(f"禁止访问受保护的系统或密钥目录: {bad}")
    for home_sub in (".ssh", ".aws", ".gnupg", ".kube", ".docker", ".config/gh"):
        hp = (Path.home() / home_sub).resolve().as_posix().lower()
        if low == hp or low.startswith(hp + "/"):
            raise PermissionError(f"禁止访问 ~/{home_sub} 目录")
    # Windows system directories (case-insensitive)
    if len(low) > 2 and low[1] == ":" and any(
        low[2:].startswith(w) for w in ("/windows/system32", "/windows/system", "/programdata/ssh")
    ):
        raise PermissionError("禁止访问 Windows 系统目录")
    name_low = resolved.name.lower()
    if name_low.startswith("videolab_settings") or name_low == "videolab_ops.db" or name_low.endswith((".db", ".sqlite", ".sqlite3", ".pem")) or name_low == ".env" or name_low.startswith(".env."):
        raise PermissionError("禁止访问设置/数据库/密钥文件")

    ws = Path(workspace_dir).resolve()
    strict = os.getenv("VIDEOLAB_STRICT_SANDBOX", "0") == "1"
    if strict and not resolved.is_relative_to(ws):
        raise PermissionError(f"严格沙箱模式下仅允许访问工作区目录内素材: {ws}")
    return resolved


def assert_workspace_subpath(rel_path: str, workspace_dir: str | Path) -> Path:
    """Strictly verify rel_path stays inside workspace_dir using Path.is_relative_to (prevents prefix bypass)."""
    ws = Path(workspace_dir).resolve()
    target = (ws / rel_path).resolve()
    if not target.is_relative_to(ws):
        raise PermissionError("非法路径越界访问")
    return target


# ---------------- Stale Job Recovery on Restart ----------------


def recover_stale_jobs(workspace_dir: str | Path | None = None) -> dict[str, int]:
    """Mark leftover running jobs from dead server PIDs as interrupted and unlock stuck ScriptDrafts."""
    db_path = str(_ops_db_path(workspace_dir))
    cur_pid = os.getpid()
    now = time.time()
    recovered_jobs = 0
    recovered_drafts = 0

    with _LOCK:
        conn = _connect(workspace_dir)
        try:
            rows = conn.execute(
                "SELECT job_id, pid FROM jobs WHERE status IN ('queued', 'running') AND pid != ?",
                (cur_pid,),
            ).fetchall()
            for r in rows:
                conn.execute(
                    "UPDATE jobs SET status='interrupted', error='服务重启导致上次后台任务中断，已安全释放锁可重试', updated_at=? WHERE job_id=?",
                    (now, r["job_id"]),
                )
                recovered_jobs += 1
            conn.commit()
        finally:
            conn.close()

        # Also unlock any ScriptDraft left in avatar_rendering without an active in-process thread
        ws = Path(workspace_dir).resolve() if workspace_dir else _ops_db_path().parent
        drafts_dir = ws / "script_drafts"
        if drafts_dir.exists():
            for df in drafts_dir.glob("*.json"):
                try:
                    data = json.loads(df.read_text(encoding="utf-8"))
                    did = str(data.get("draft_id") or "")
                    if data.get("status") == "avatar_rendering" and did not in _ACTIVE_AVATAR_DRAFTS:
                        data["status"] = "tts_ready" if data.get("audio_path") else "approved"
                        job = data.get("avatar_job") or {}
                        job.update(
                            {
                                "status": "interrupted",
                                "error": "服务重启导致上次数字人任务中断，已自动解锁可重新启动",
                                "current_step": "上次任务因服务重启中断，已安全解锁",
                            }
                        )
                        data["avatar_job"] = job
                        tmp = df.with_suffix(f".rec_{uuid.uuid4().hex[:6]}.tmp")
                        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
                        os.replace(tmp, df)
                        recovered_drafts += 1
                except Exception:
                    continue
        _RECOVERED_DB_PATHS.add(db_path)

    return {"recovered_jobs": recovered_jobs, "recovered_drafts": recovered_drafts}


def ensure_recovered_once(workspace_dir: str | Path | None = None) -> None:
    db_path = str(_ops_db_path(workspace_dir))
    if db_path not in _RECOVERED_DB_PATHS:
        recover_stale_jobs(workspace_dir)


# ---------------- Idempotent Avatar Job Lock & Cancellation ----------------


def acquire_avatar_draft_lock(draft_id: str) -> bool:
    with _LOCK:
        if draft_id in _ACTIVE_AVATAR_DRAFTS:
            return False
        _ACTIVE_AVATAR_DRAFTS.add(draft_id)
        return True


def release_avatar_draft_lock(draft_id: str) -> None:
    with _LOCK:
        _ACTIVE_AVATAR_DRAFTS.discard(draft_id)


def is_avatar_draft_running(draft_id: str) -> bool:
    with _LOCK:
        return draft_id in _ACTIVE_AVATAR_DRAFTS


# ---------------- Persistent Async Job Manager ----------------


def create_job(
    kind: str,
    target_id: str = "",
    step: str = "任务已入队...",
    workspace_dir: str | Path | None = None,
    job_id: str = "",
) -> dict[str, Any]:
    ensure_recovered_once(workspace_dir)
    jid = job_id or f"job_{uuid.uuid4().hex[:10]}"
    now = time.time()
    with _LOCK:
        conn = _connect(workspace_dir)
        try:
            conn.execute(
                """
                INSERT INTO jobs (job_id, kind, target_id, status, progress, step, result_json, error, cancel_requested, pid, created_at, updated_at)
                VALUES (?, ?, ?, 'running', 5, ?, '{}', '', 0, ?, ?, ?)
                """,
                (jid, kind, target_id, step, os.getpid(), now, now),
            )
            conn.commit()
        finally:
            conn.close()
    return get_job(jid, workspace_dir) or {"job_id": jid, "status": "running"}


def update_job(
    job_id: str,
    *,
    status: str | None = None,
    progress: int | None = None,
    step: str | None = None,
    result: dict[str, Any] | None = None,
    error: str | None = None,
    workspace_dir: str | Path | None = None,
) -> None:
    now = time.time()
    fields: list[str] = ["updated_at=?"]
    vals: list[Any] = [now]
    if status is not None:
        fields.append("status=?")
        vals.append(status)
    if progress is not None:
        fields.append("progress=?")
        vals.append(max(0, min(100, int(progress))))
    if step is not None:
        fields.append("step=?")
        vals.append(step)
    if result is not None:
        fields.append("result_json=?")
        vals.append(json.dumps(result, ensure_ascii=False))
    if error is not None:
        fields.append("error=?")
        vals.append(error)
    vals.append(job_id)

    with _LOCK:
        conn = _connect(workspace_dir)
        try:
            conn.execute(f"UPDATE jobs SET {', '.join(fields)} WHERE job_id=?", vals)
            conn.commit()
        finally:
            conn.close()


class JobCanceledError(RuntimeError):
    """Raised inside a background worker when the user cancels the active job."""


_JOB_CTX = threading.local()
_PROC_LOCK = threading.Lock()
_ACTIVE_PROCS: dict[str, list[Any]] = {}


def current_job_id() -> str:
    return str(getattr(_JOB_CTX, "job_id", "") or "")


def is_current_job_canceled() -> bool:
    jid = current_job_id()
    if not jid:
        return False
    ws = getattr(_JOB_CTX, "workspace_dir", None)
    return is_job_cancel_requested(jid, ws)


def register_job_process(proc: Any) -> None:
    jid = current_job_id()
    if not jid or proc is None:
        return
    with _PROC_LOCK:
        _ACTIVE_PROCS.setdefault(jid, []).append(proc)
        already_canceled = jid in _CANCELED_JOB_IDS
    if already_canceled or is_current_job_canceled():
        _kill_proc_tree(proc)


def unregister_job_process(proc: Any) -> None:
    jid = current_job_id()
    if not jid or proc is None:
        return
    with _PROC_LOCK:
        procs = _ACTIVE_PROCS.get(jid)
        if procs and proc in procs:
            procs.remove(proc)
        if procs == []:
            _ACTIVE_PROCS.pop(jid, None)


def _kill_proc_tree(proc: Any) -> None:
    try:
        if proc.poll() is not None:
            return
        if os.name == "nt" and getattr(proc, "pid", None):
            cf = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=cf,
                check=False,
            )
        else:
            proc.terminate()
            try:
                proc.wait(timeout=1.5)
            except Exception:
                proc.kill()
    except Exception:
        pass


def terminate_job_processes(job_id: str) -> int:
    with _PROC_LOCK:
        procs = list(_ACTIVE_PROCS.get(job_id, []))
    killed = 0
    for proc in procs:
        _kill_proc_tree(proc)
        killed += 1
    return killed


def request_cancel_job(job_id: str, workspace_dir: str | Path | None = None) -> dict[str, Any] | None:
    now = time.time()
    with _PROC_LOCK:
        _CANCELED_JOB_IDS.add(job_id)
    with _LOCK:
        conn = _connect(workspace_dir)
        try:
            conn.execute(
                "UPDATE jobs SET cancel_requested=1, step='正在终止后台进程并安全取消任务...', updated_at=? WHERE job_id=?",
                (now, job_id),
            )
            conn.commit()
        finally:
            conn.close()
    terminate_job_processes(job_id)
    return get_job(job_id, workspace_dir)


def is_job_cancel_requested(job_id: str, workspace_dir: str | Path | None = None) -> bool:
    if not job_id:
        return False
    conn = _connect(workspace_dir)
    try:
        row = conn.execute("SELECT cancel_requested FROM jobs WHERE job_id=?", (job_id,)).fetchone()
        return bool(row and row["cancel_requested"])
    finally:
        conn.close()


def get_job(job_id: str, workspace_dir: str | Path | None = None) -> dict[str, Any] | None:
    ensure_recovered_once(workspace_dir)
    conn = _connect(workspace_dir)
    try:
        row = conn.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
        if not row:
            return None
        d = dict(row)
        try:
            d["result"] = json.loads(d.pop("result_json") or "{}")
        except Exception:
            d["result"] = {}
        d["cancel_requested"] = bool(d.get("cancel_requested"))
        return d
    finally:
        conn.close()


def list_jobs(limit: int = 30, workspace_dir: str | Path | None = None) -> list[dict[str, Any]]:
    ensure_recovered_once(workspace_dir)
    conn = _connect(workspace_dir)
    try:
        rows = conn.execute("SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (max(1, limit),)).fetchall()
        out: list[dict[str, Any]] = []
        for row in rows:
            d = dict(row)
            try:
                d["result"] = json.loads(d.pop("result_json") or "{}")
            except Exception:
                d["result"] = {}
            d["cancel_requested"] = bool(d.get("cancel_requested"))
            out.append(d)
        return out
    finally:
        conn.close()


def run_background_job(
    kind: str,
    fn: Callable[[Callable[[int, str], None]], dict[str, Any]],
    *,
    target_id: str = "",
    initial_step: str = "后台任务已启动...",
    workspace_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Execute any heavy operation (Remotion render, matting, FFmpeg export) in a tracked background job."""
    job = create_job(kind=kind, target_id=target_id, step=initial_step, workspace_dir=workspace_dir)
    jid = job["job_id"]

    def _on_prog(pct: int, msg: str) -> None:
        update_job(jid, progress=pct, step=msg, workspace_dir=workspace_dir)

    def _worker() -> None:
        _JOB_CTX.job_id = jid
        _JOB_CTX.workspace_dir = workspace_dir
        try:
            res = fn(_on_prog)
            if is_job_cancel_requested(jid, workspace_dir):
                update_job(jid, status="canceled", step="任务已取消", workspace_dir=workspace_dir)
            else:
                update_job(jid, status="completed", progress=100, step="任务已完成", result=res, workspace_dir=workspace_dir)
        except JobCanceledError:
            update_job(jid, status="canceled", step="用户已取消任务", workspace_dir=workspace_dir)
        except Exception as exc:
            if is_job_cancel_requested(jid, workspace_dir):
                update_job(jid, status="canceled", step="用户已取消任务", workspace_dir=workspace_dir)
            else:
                update_job(jid, status="failed", error=str(exc), step=f"执行失败：{exc}", workspace_dir=workspace_dir)
        finally:
            with _PROC_LOCK:
                _ACTIVE_PROCS.pop(jid, None)
                _CANCELED_JOB_IDS.discard(jid)
            _JOB_CTX.job_id = ""
            _JOB_CTX.workspace_dir = None

    t = threading.Thread(target=_worker, name=f"vl-{kind}-{jid}", daemon=True)
    t.start()
    return job


# ---------------- Cost Ledger & Budget Circuit Breaker ----------------


def _today_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def record_cost_entry(
    *,
    provider: str,
    operation: str,
    est_usd: float,
    actual_usd: float | None = None,
    duration_sec: float = 0.0,
    draft_id: str = "",
    status: str = "completed",
    note: str = "",
    workspace_dir: str | Path | None = None,
) -> dict[str, Any]:
    eid = f"cost_{uuid.uuid4().hex[:10]}"
    now = time.time()
    day = _today_utc()
    act = float(est_usd if actual_usd is None else actual_usd)
    with _LOCK:
        conn = _connect(workspace_dir)
        try:
            conn.execute(
                """
                INSERT INTO cost_ledger (entry_id, provider, operation, draft_id, est_usd, actual_usd, duration_sec, status, note, day_utc, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (eid, provider, operation, draft_id, round(float(est_usd), 4), round(act, 4), round(float(duration_sec), 2), status, note, day, now),
            )
            conn.commit()
        finally:
            conn.close()
    return {"entry_id": eid, "provider": provider, "operation": operation, "actual_usd": round(act, 4), "day_utc": day}


def get_cost_ledger_summary(
    *,
    daily_budget_usd: float = 20.0,
    max_single_job_usd: float = 10.0,
    limit: int = 25,
    workspace_dir: str | Path | None = None,
) -> dict[str, Any]:
    day = _today_utc()
    conn = _connect(workspace_dir)
    try:
        today_row = conn.execute(
            "SELECT COALESCE(SUM(actual_usd), 0.0) AS s, COUNT(*) AS cnt FROM cost_ledger WHERE day_utc=? AND status='completed'",
            (day,),
        ).fetchone()
        total_row = conn.execute(
            "SELECT COALESCE(SUM(actual_usd), 0.0) AS s, COUNT(*) AS cnt FROM cost_ledger WHERE status='completed'"
        ).fetchone()
        entries = [
            dict(r)
            for r in conn.execute("SELECT * FROM cost_ledger ORDER BY created_at DESC LIMIT ?", (max(1, limit),)).fetchall()
        ]
    finally:
        conn.close()

    today_usd = round(float(today_row["s"]), 4) if today_row else 0.0
    total_usd = round(float(total_row["s"]), 4) if total_row else 0.0
    remaining_usd = round(max(0.0, float(daily_budget_usd) - today_usd), 4)
    return {
        "day_utc": day,
        "today_spent_usd": today_usd,
        "today_spent_cny": round(today_usd * 7.2, 2),
        "today_count": int(today_row["cnt"]) if today_row else 0,
        "total_spent_usd": total_usd,
        "total_spent_cny": round(total_usd * 7.2, 2),
        "daily_budget_usd": float(daily_budget_usd),
        "max_single_job_usd": float(max_single_job_usd),
        "remaining_today_usd": remaining_usd,
        "entries": entries,
    }


def enforce_budget_guard(
    est_usd: float,
    *,
    daily_budget_usd: float = 20.0,
    max_single_job_usd: float = 10.0,
    workspace_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Circuit breaker: block cloud spend exceeding per-job or daily budget caps."""
    est = max(0.0, float(est_usd))
    if est <= 0.0:
        return {"allowed": True, "est_usd": 0.0}
    if max_single_job_usd > 0 and est > max_single_job_usd:
        raise ValueError(
            f"单次任务预估消耗 ${est:.2f} 超过单任务熔断上限 ${max_single_job_usd:.2f}（可在设置中心调高上限）"
        )
    with _LOCK:
        conn = _connect(workspace_dir)
        try:
            conn.isolation_level = None
            conn.execute("BEGIN IMMEDIATE")
            try:
                row = conn.execute(
                    "SELECT COALESCE(SUM(actual_usd), 0.0) AS s FROM cost_ledger WHERE day_utc=? AND status IN ('completed','reserved')",
                    (_today_utc(),),
                ).fetchone()
                spent = round(float(row["s"]), 4) if row else 0.0
                if daily_budget_usd > 0 and (spent + est) > daily_budget_usd:
                    raise ValueError(
                        f"今日已消耗 ${spent:.2f} + 本次预估 ${est:.2f} 将超出日预算熔断上限 ${daily_budget_usd:.2f}"
                    )
            finally:
                conn.execute("COMMIT")
        finally:
            conn.close()
    return {"allowed": True, "est_usd": est, "today_spent_usd": spent}


# ---------------- Workspace Disk Usage & TTL Cleanup ----------------


_CLEANABLE_SUBDIRS = ("renders", "qa", "motion", "ingest", "uploads", "matting", "audio_enhanced", "assets_cache")


def inspect_workspace_storage(workspace_dir: str | Path) -> dict[str, Any]:
    ws = Path(workspace_dir).resolve()
    breakdown: dict[str, dict[str, Any]] = {}
    total_bytes = 0
    total_files = 0
    # bgm_library / user_assets are read-only here: they are the user's permanently accumulated
    # libraries and are intentionally NEVER part of _CLEANABLE_SUBDIRS.
    for name in (*_CLEANABLE_SUBDIRS, "projects", "script_drafts", "voice_outputs", "avatar_outputs", "bgm_library", "user_assets"):
        sub = ws / name
        b = 0
        cnt = 0
        if sub.exists():
            for f in sub.rglob("*"):
                if f.is_file():
                    try:
                        b += f.stat().st_size
                        cnt += 1
                    except OSError:
                        continue
        breakdown[name] = {"bytes": b, "mb": round(b / (1024 * 1024), 2), "files": cnt}
        total_bytes += b
        total_files += cnt
    return {
        "workspace": str(ws),
        "total_bytes": total_bytes,
        "total_mb": round(total_bytes / (1024 * 1024), 2),
        "total_files": total_files,
        "breakdown": breakdown,
    }


def cleanup_workspace_storage(
    workspace_dir: str | Path,
    *,
    max_age_hours: float = 168.0,
    include_uploads: bool = False,
) -> dict[str, Any]:
    """Delete expired cache/render artifacts while strictly preserving projects, drafts, settings & avatar profiles."""
    ws = Path(workspace_dir).resolve()
    age_h = float(max_age_hours)
    cutoff = (time.time() + 60.0) if age_h <= 0.0 else (time.time() - age_h * 3600.0)
    targets = list(_CLEANABLE_SUBDIRS)
    if not include_uploads and "uploads" in targets:
        targets.remove("uploads")

    removed_files = 0
    freed_bytes = 0
    for name in targets:
        sub = ws / name
        if not sub.exists():
            continue
        for item in list(sub.iterdir()):
            try:
                mtime = item.stat().st_mtime
                if item.is_dir():
                    for f in item.rglob("*"):
                        try:
                            mtime = max(mtime, f.stat().st_mtime)
                        except OSError:
                            continue
                if mtime > cutoff:
                    continue
                if item.is_file():
                    sz = item.stat().st_size
                    item.unlink(missing_ok=True)
                    removed_files += 1
                    freed_bytes += sz
                elif item.is_dir():
                    sz = sum(f.stat().st_size for f in item.rglob("*") if f.is_file())
                    cnt = sum(1 for f in item.rglob("*") if f.is_file())
                    shutil.rmtree(item, ignore_errors=True)
                    removed_files += cnt
                    freed_bytes += sz
            except OSError:
                continue

    return {
        "removed_files": removed_files,
        "freed_bytes": freed_bytes,
        "freed_mb": round(freed_bytes / (1024 * 1024), 2),
        "max_age_hours": max_age_hours,
        "storage_after": inspect_workspace_storage(ws),
    }
