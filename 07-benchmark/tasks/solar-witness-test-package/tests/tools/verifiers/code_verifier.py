#!/usr/bin/env python3
# flake8: noqa
"""Programmatic runtime for the ``llm_code_verifier`` / ``db_code_verifier`` evals.

Shipped at ``tools/verifiers/code_verifier.py`` and invoked as the
``score.command`` for each code-verifier rubric. Exposes the
trajectory + a read-only snapshot ctx (with ``query_db`` for db verifiers), and
writes the score JSON the evaluator expects. Self-contained, stdlib only (plus the sibling
``db_consolidate`` module for db verifiers).
"""

import base64
import importlib.util
import json
import os
import signal
import sqlite3
import sys
import tempfile
import traceback
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))


class _CheckTimeout(Exception):
    pass


def _install_timeout(seconds: int) -> None:
    """Arm a SIGALRM that raises _CheckTimeout from inside check(ctx).

    SIGALRM is Unix-only (task containers are Linux, matching CODE_EXECUTION's
    runtime which also relies on Linux semantics). seconds <= 0 disables the
    alarm so a misconfigured rubric doesn't accidentally kill a fast check.
    """
    if seconds <= 0:
        return

    def _handle(signum: int, frame: Any) -> None:  # noqa: ARG001
        raise _CheckTimeout(f"check(ctx) exceeded {seconds}s timeout")

    signal.signal(signal.SIGALRM, _handle)
    signal.alarm(seconds)


def _clear_timeout() -> None:
    signal.alarm(0)


# ---------------------------------------------------------------------------
# SnapshotCtx with logical→physical prefix mapping
#
# Studio production ships ctx with snapshot_dir="/" and allowed_subdirs=
# ("filesystem", ".apps_data"). Task containers place those trees at
# /app/files and /.apps_data respectively, so user code that references
# "filesystem/foo.txt" or ".apps_data/xero/data.db" needs the prefix
# rewritten before hitting disk. This is the only meaningful divergence
# from archipelago's SnapshotCtx.
# ---------------------------------------------------------------------------


# Set by a caller that grades a whole rubric in one stage (obi_checks_runtime):
# the directory this process shares its consolidations through. Unset for
# archipelago's own grading path, which keeps the per-check build below.
_CACHE_DIR_ENV = "DB_CONSOLIDATION_CACHE_DIR"
# Set by a caller that wants to tell a timed-out check apart from a failed one.
_TIMEOUT_NOTE_PATH_ENV = "TIMEOUT_NOTE_PATH"


def _note_timeout(detail: str) -> None:
    """Record that check(ctx) hit its own timeout, for a caller that asked to know.

    NOT in the score file: that payload is a strict ``{score, status}`` whose
    ``invalid`` means "this check could not be scored at all" to every reader of
    it, while a timeout still produces a fail-closed ``0.0`` score. So the fact
    is reported out of band, to the path in ``TIMEOUT_NOTE_PATH`` —
    obi_checks_runtime turns it into the same labelled grading-budget diagnostic
    that a never-launched check produces, instead of a bare 0 that reads as a
    verdict. With no such path (archipelago) nothing changes at all.
    """
    path = os.environ.get(_TIMEOUT_NOTE_PATH_ENV, "")
    if not path:
        return
    try:
        Path(path).write_text(detail[:200], encoding="utf-8")
    except OSError as exc:
        sys.stderr.write(f"[code_verifier] could not record the timeout: {exc}\n")


def _read_only_uri(db_path: Path, shared: bool) -> str:
    """``mode=ro`` rejects writes at the OS level so check code cannot mutate app
    state even via ``PRAGMA query_only=OFF``.

    A SHARED stage-cache entry is opened ``immutable=1`` on top of that: it is
    published once and never written again, and an immutable open neither locks
    it nor drops ``-wal``/``-shm`` sidecars beside a file other check processes
    are reading at the same time.
    """
    import db_consolidate

    return db_consolidate.read_only_uri(str(db_path), immutable=shared)


def _unlink_temp(path: Path | None) -> Path | None:
    """Delete a temp consolidation DB. Returns what is still on disk (None once
    gone), so a failed unlink stays recorded rather than being forgotten."""
    if path is None:
        return None
    try:
        path.unlink()
    except FileNotFoundError:
        return None
    except OSError:
        return path
    return None


class _MountedSnapshotCtx:
    def __init__(
        self,
        mounts: dict[str, Path],
        trajectory: dict[str, Any] | None,
        table_filter: set[str] | None = None,
        baseline_dbs: list[Path] | None = None,
    ) -> None:
        self._mounts: dict[str, Path] = {
            prefix: physical.resolve()
            for prefix, physical in mounts.items()
            if physical.is_dir()
        }
        self._trajectory = trajectory or {}
        self._table_filter = table_filter
        # Per-connector PRE-AGENT databases, attached as the ``baseline`` schema
        # when the check declared ``# DB_BASELINE: true``. Empty for a check that
        # never asked, and for a bundle exported without a baseline at all.
        self._baseline_dbs = list(baseline_dbs or [])
        self._cache_dir = os.environ.get(_CACHE_DIR_ENV, "")
        self._consolidated: sqlite3.Connection | None = None
        self._consolidated_path: Path | None = None
        self._baseline_path: Path | None = None
        self._baseline_tables: list[str] = []

    def close(self) -> None:
        connection = self._consolidated
        self._consolidated = None
        if connection is not None:
            try:
                connection.close()
            except Exception:
                pass
        self._consolidated_path = _unlink_temp(self._consolidated_path)
        # After the connection: the ATTACHed baseline is only released with it.
        self._baseline_tables = []
        self._baseline_path = _unlink_temp(self._baseline_path)

    @property
    def trajectory(self) -> list[dict[str, Any]]:
        messages = self._trajectory.get("messages") or []
        return list(messages)

    @property
    def final_answer(self) -> str:
        value = self._trajectory.get("final_answer")
        if not isinstance(value, str):
            return ""
        return value

    @property
    def trajectory_status(self) -> str:
        return str(self._trajectory.get("status", ""))

    def read_text(self, path: str, encoding: str = "utf-8") -> str:
        return self._resolve(path).read_text(encoding=encoding)

    def read_bytes(self, path: str) -> bytes:
        return self._resolve(path).read_bytes()

    def read_json(self, path: str) -> Any:
        return json.loads(self.read_text(path))

    def sqlite_connect(self, path: str) -> sqlite3.Connection:
        absolute = self._resolve(path)
        return sqlite3.connect(f"file:{absolute}?mode=ro", uri=True)

    # db_code_verifier API: a read-only view of the app state, built per
    # archipelago's db_code_verifier_eval — single best .db, else one SQL dump,
    # else all CSVs, filtered to the tables the verifier references.
    def query_db(self, sql: str, params: tuple[Any, ...] = ()) -> list[tuple[Any, ...]]:
        return self._db().execute(sql, params).fetchall()

    def list_tables(self) -> list[str]:
        """List the app tables, lowercased — as archipelago's SnapshotCtx does.

        The raw ``sqlite_master`` set is mixed-case WITHIN ONE DATABASE, out of
        the ``db_consolidate`` cascade: ``.db``- and dump-loaded tables keep the
        source's case (an H2 dump yields ``REPORT_CARD``) while tables
        synthesised from CSV take the filename stem's (``Collection.csv`` ->
        ``collection``). A real snapshot returns ``["REPORT_CARD",
        "collection"]``, and nothing in a verifier's own source says which half
        it is looking at, so the guard every verifier writes —
        ``if "report_card" not in ctx.list_tables()`` — was a coin flip. Losing
        it fails a trajectory that is actually correct, because the query it
        guards would have succeeded: SQLite resolves identifiers
        case-insensitively, so the Python-side check was the only thing that
        could disagree with its own SQL.

        Safe in both directions: a name taken from here and handed back to
        ``query_db`` / ``table_columns`` / ``table_row_count`` still resolves
        against an upper-case-stored table, so those need no normalisation of
        their own.

        Sorted after lowercasing rather than by ``ORDER BY name``, which sorts
        on the stored spelling and would put every upper-case name ahead of
        every lower-case one.
        """
        rows = (
            self._db()
            .execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%'"
            )
            .fetchall()
        )
        return sorted(r[0].lower() for r in rows)

    def has_table(self, table: str) -> bool:
        """True when the app database holds *table*, ignoring case.

        Kept in step with archipelago's ``SnapshotCtx.has_table``, which
        carries the reasoning: the same verifier is graded by either runtime,
        so both must answer a table guard identically.
        """
        rows = (
            self._db()
            .execute(
                "SELECT 1 FROM sqlite_master "
                "WHERE type='table' AND lower(name) = lower(?) LIMIT 1",
                (table,),
            )
            .fetchall()
        )
        return bool(rows)

    def table_columns(self, table: str) -> list[str]:
        rows = self._db().execute(f'PRAGMA table_info("{table}")').fetchall()
        return [r[1] for r in rows]

    def table_row_count(self, table: str) -> int:
        rows = self._db().execute(f'SELECT COUNT(*) FROM "{table}"').fetchall()
        return int(rows[0][0]) if rows else 0

    def baseline_tables(self) -> list[str]:
        """Tables loaded into the attached ``baseline`` schema (empty when the
        check declared no baseline, or when none could be loaded)."""
        self._db()
        return list(self._baseline_tables)

    def _reuse(
        self, kind: str, sources: list[Path], build: Callable[[str], list[str]]
    ) -> tuple[Path, list[str]] | None:
        """A consolidation shared with the rest of the grading stage, or ``None``
        to build this check its own copy.

        ``None`` whenever no stage cache is configured (archipelago's grading path
        runs this same runtime) and on ANY cache failure: rebuilding per check
        costs time, whereas grading against whatever a broken cache holds costs
        correctness.

        Running out of time is not a cache failure. The check's own SIGALRM can
        fire while this waits on another process's lock or copies the tables, and
        retrying the same multi-GB work privately with the alarm already spent
        just walks into the outer kill with no score file — an unlabelled 0. So a
        timeout is left to propagate.
        """
        if not self._cache_dir:
            return None
        try:
            import db_consolidate

            return db_consolidate.build_or_reuse(
                self._cache_dir,
                db_consolidate.cache_key(kind, sources, self._table_filter or None),
                build,
            )
        except _CheckTimeout:
            raise
        except Exception as exc:
            sys.stderr.write(
                f"[code_verifier] stage consolidation cache unusable ({exc}); "
                "building this check's own copy\n"
            )
            return None

    def _db(self) -> sqlite3.Connection:
        if self._consolidated is not None:
            return self._consolidated
        try:
            db_path, shared = self._consolidated_source()
            self._consolidated = sqlite3.connect(
                _read_only_uri(db_path, shared), uri=True
            )
            self._attach_baseline(self._consolidated)
        except BaseException:
            self.close()
            raise
        return self._consolidated

    def _private_db_path(self, prefix: str) -> Path:
        """A temp DB owned by this ctx alone, deleted by ``close()``."""
        fd, path = tempfile.mkstemp(prefix=prefix, suffix=".db")
        os.close(fd)
        return Path(path)

    def _consolidated_source(self) -> tuple[Path, bool]:
        """``(path, shared)`` of the database to open as ``main``.

        ``shared`` marks a stage-cache entry: every db check with the same sources
        and table filter reads that one file, so it is opened immutably and left
        in place by ``close()``. Without a stage cache each check builds the
        private copy it always has.
        """
        import db_consolidate

        base = self._mounts.get(".apps_data")
        if base is None or not base.is_dir():
            self._consolidated_path = self._private_db_path("db_code_verifier_")
            return self._consolidated_path, False
        build = partial(
            db_consolidate.build_consolidated_db,
            str(base),
            table_filter=self._table_filter or None,
        )
        reused = self._reuse(
            f"final:{base}", db_consolidate.consolidation_sources(str(base)), build
        )
        if reused is not None:
            return reused[0], True
        self._consolidated_path = self._private_db_path("db_code_verifier_")
        build(str(self._consolidated_path))
        return self._consolidated_path, False

    def _attach_baseline(self, conn: sqlite3.Connection) -> None:
        """Attach the pre-agent state as the ``baseline`` schema, so a check that
        declared it can diff ``main.<table>`` against ``baseline.<table>`` — the
        contract archipelago's db_code_verifier already implements.

        Same table filter as ``main`` so the two sides carry the same columns and
        an ``EXCEPT`` between them lines up. Read-only on both ends: the temp copy
        keeps the check from mutating the shared ``/opt/baseline`` artifact, and
        build_baseline_db reads the sources immutably so it leaves no sidecars on
        a file the diff judge fingerprints.
        """
        if not self._baseline_dbs:
            return
        import db_consolidate

        sources = [str(path) for path in self._baseline_dbs]
        build = partial(
            db_consolidate.build_baseline_db,
            sources,
            table_filter=self._table_filter or None,
        )
        # Shared like the final side and keyed separately from it: a
        # baseline-declaring check consolidates twice, and both halves are the
        # same function of sources that do not change during the stage.
        reused = self._reuse(
            "baseline:" + "|".join(sorted(sources)),
            [path for path in self._baseline_dbs if path.is_file()],
            build,
        )
        if reused is not None:
            baseline_path, self._baseline_tables = reused[0], list(reused[1])
            shared = True
        else:
            self._baseline_path = self._private_db_path("db_code_verifier_baseline_")
            baseline_path = self._baseline_path
            self._baseline_tables = build(str(baseline_path))
            shared = False
        if not self._baseline_tables:
            # Leave the schema unattached: main() turns a declared-but-empty
            # baseline into ERROR, and a check that somehow ran anyway must hit
            # "no such table" rather than silently diff against nothing.
            return
        conn.execute(
            "ATTACH DATABASE ? AS baseline",
            (_read_only_uri(baseline_path, shared),),
        )

    def reload_unfiltered(self) -> None:
        """Drop the table filter and rebuild the consolidated DB from scratch.

        Prose read as SQL can BE the whole filter ("...from the inbox" -> ``the``)
        and consolidate to nothing while the app DB is healthy. Mirrors
        archipelago's db_code_verifier retry. Via `close()` so the first temp is
        unlinked here rather than orphaned when `_db()` overwrites its path."""
        self.close()
        self._table_filter = None

    def exists(self, path: str) -> bool:
        try:
            return self._resolve(path).exists()
        except (PermissionError, ValueError):
            return False

    def list_files(self, glob: str = "**/*") -> list[str]:
        normalized = glob.removeprefix("./")
        searches: list[tuple[str, Path, str]] = []
        matched = False
        for prefix, base in self._mounts.items():
            if normalized == prefix or normalized.startswith(f"{prefix}/"):
                remainder = normalized[len(prefix) :].lstrip("/") or "**/*"
                searches.append((prefix, base, remainder))
                matched = True
                break
        if not matched:
            for prefix, base in self._mounts.items():
                searches.append((prefix, base, normalized))

        matches: set[str] = set()
        for prefix, base, pattern in searches:
            if not base.is_dir():
                continue
            for path in base.glob(pattern):
                if not path.is_file():
                    continue
                try:
                    resolved = path.resolve()
                    rel = resolved.relative_to(base)
                except (ValueError, OSError):
                    continue
                matches.add(f"{prefix}/{rel.as_posix()}")
        return sorted(matches)

    def _resolve(self, path: str) -> Path:
        norm = path.lstrip("/")
        for prefix, base in self._mounts.items():
            if norm == prefix or norm.startswith(f"{prefix}/"):
                remainder = norm[len(prefix) :].lstrip("/")
                candidate = (base / remainder).resolve()
                try:
                    candidate.relative_to(base)
                except ValueError as exc:
                    raise PermissionError(f"path escapes mount: {path}") from exc
                return candidate
        raise PermissionError(f"path not under any allowed mount: {path}")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def _write_score(path: str, score: float, status: str, details: str) -> None:
    """Write the minimal score JSON and surface ``details`` via stderr.

    The on-disk payload is intentionally a strict ``{score, status}`` to
    match the sibling ``code_execution.py`` runtime — the
    evaluator is known to accept that shape, and shipping extra
    fields risks (a) strict-schema rejection and (b) leaking internal
    traceback fragments into evaluator-visible logs.
    ``details`` still goes to stderr so failures stay diagnosable.
    """
    if details:
        sys.stderr.write(f"[code_verifier] {status}: {details}\n")
    score_path = Path(path)
    score_path.parent.mkdir(parents=True, exist_ok=True)
    payload: dict[str, Any] = {"score": score, "status": status}
    score_path.write_text(json.dumps(payload), encoding="utf-8")


def _load_trajectory(conversation_path: str) -> dict[str, Any]:
    if not conversation_path:
        return {}
    p = Path(conversation_path)
    if not p.exists():
        return {}
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    status = ""
    is_atif = False
    if isinstance(raw, list):
        messages = raw
    elif isinstance(raw, dict):
        steps = raw.get("steps")
        if isinstance(steps, list):
            is_atif = True
            messages = []
            # Keep this mapping aligned with trajectory_messages.atif_to_messages.
            for step in steps:
                if not isinstance(step, dict):
                    continue
                source = step.get("source")
                role = {
                    "system": "system",
                    "user": "user",
                    "agent": "assistant",
                }.get(source if isinstance(source, str) else "")
                if role is None:
                    continue
                tool_calls = []
                raw_tool_calls = step.get("tool_calls") or []
                if not isinstance(raw_tool_calls, list):
                    raw_tool_calls = []
                for tool_call in raw_tool_calls:
                    if not isinstance(tool_call, dict):
                        continue
                    arguments = tool_call.get("arguments")
                    tool_calls.append(
                        {
                            "call_id": str(tool_call.get("tool_call_id") or ""),
                            "function": str(
                                tool_call.get("function_name") or "unknown"
                            ),
                            "arguments": (
                                arguments if isinstance(arguments, dict) else {}
                            ),
                        }
                    )
                message = {"role": role, "content": step.get("message") or None}
                if tool_calls:
                    message["tool_calls"] = tool_calls
                messages.append(message)
                observation = step.get("observation") or {}
                if not isinstance(observation, dict):
                    observation = {}
                results = observation.get("results") or []
                if not isinstance(results, list):
                    results = []
                for result in results:
                    if not isinstance(result, dict):
                        continue
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": result.get("source_call_id"),
                            "content": result.get("content"),
                        }
                    )
        elif isinstance(raw.get("messages"), list):
            messages = raw["messages"]
            raw_status = raw.get("status")
            if isinstance(raw_status, str):
                status = raw_status
        else:
            return {}
    else:
        return {}
    final_answer = ""
    if is_atif:
        for step in reversed(steps):
            if not isinstance(step, dict) or step.get("source") != "agent":
                continue
            content = step.get("message")
            if isinstance(content, str):
                text = content
            elif isinstance(content, list):
                text = " ".join(
                    part["text"]
                    for part in content
                    if isinstance(part, dict)
                    and isinstance(part.get("text"), str)
                    and part["text"]
                )
            else:
                text = ""
            if text.strip():
                final_answer = text
                break
        raw_final_answer = raw.get("final_answer")
        if not final_answer and isinstance(raw_final_answer, str):
            return {
                "messages": messages,
                "final_answer": raw_final_answer,
                "status": status,
            }
        fallback_messages = raw.get("messages")
        if not final_answer and isinstance(fallback_messages, list):
            for msg in reversed(fallback_messages):
                if not isinstance(msg, dict) or msg.get("role") != "assistant":
                    continue
                content = msg.get("content")
                if isinstance(content, str):
                    text = content
                elif isinstance(content, list):
                    text = " ".join(
                        part["text"]
                        for part in content
                        if isinstance(part, dict)
                        and isinstance(part.get("text"), str)
                        and part["text"]
                    )
                else:
                    text = ""
                if text.strip():
                    final_answer = text
                    break
        return {"messages": messages, "final_answer": final_answer, "status": status}
    for msg in reversed(messages):
        if isinstance(msg, dict) and msg.get("role") == "assistant":
            content = msg.get("content")
            if isinstance(content, str):
                final_answer = content
            break
    return {"messages": messages, "final_answer": final_answer, "status": status}


def _coerce_result(raw: object) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {
            "passed": False,
            "details": f"check() must return a dict, got {type(raw).__name__}",
        }
    if "passed" not in raw:
        return {
            "passed": False,
            "details": "check() result missing required key: 'passed'",
        }
    return {
        "passed": bool(raw["passed"]),
        "details": str(raw.get("details", "")),
    }


def main() -> int:
    score_path = os.environ.get(
        "SCORE_PATH", "/app/output/llm_code_verifier_score.json"
    )
    encoded = os.environ.get("CHECK_CODE_B64", "")
    verifier_id = os.environ.get("VERIFIER_ID", "llm_code_verifier")
    conversation_path = os.environ.get("CONVERSATION_PATH", "")
    filesystem_root = Path(os.environ.get("FILESYSTEM_ROOT", "/app/files"))
    apps_data_root = Path(os.environ.get("APPS_DATA_ROOT", "/.apps_data"))
    try:
        timeout_seconds = int(os.environ.get("TIMEOUT_SECONDS", "300"))
    except ValueError:
        timeout_seconds = 300

    # Load the check code. Normally it arrives base64-encoded in CHECK_CODE_B64,
    # but a check larger than the OS single-env-string limit (~128KB) cannot be
    # passed that way (execve fails with E2BIG before the scorer runs). For those
    # the exporter ships the raw check as a sibling file resolved from
    # VERIFIER_ID, so no oversized value crosses the process boundary.
    if encoded:
        try:
            code = base64.b64decode(encoded.encode("ascii")).decode("utf-8")
        except Exception as exc:
            _write_score(score_path, 0.0, "invalid", f"base64 decode failed: {exc}")
            return 1
    else:
        checkcode_dir = (Path(__file__).resolve().parent / "checkcode").resolve()
        code_file = (checkcode_dir / f"{verifier_id}.py").resolve()
        # Path containment: VERIFIER_ID is an internal id, but never let it
        # escape the checkcode dir via traversal — require a direct child.
        if code_file.parent != checkcode_dir or not code_file.is_file():
            _write_score(
                score_path,
                0.0,
                "invalid",
                "missing CHECK_CODE_B64 and no checkcode file",
            )
            return 1
        try:
            code = code_file.read_text(encoding="utf-8")
        except Exception as exc:
            # Mirror the b64 path: a corrupt baked file writes invalid instead
            # of crashing without a score.json.
            _write_score(
                score_path, 0.0, "invalid", f"checkcode file read failed: {exc}"
            )
            return 1

    # No in-container AST gate runs at grade time.
    
    
    

    # db verifiers scope the consolidation to the tables the code references
    # (matches archipelago); non-db verifiers don't touch the DB.
    is_db = bool(os.environ.get("DB_VERIFIER"))
    table_filter: set[str] | None = None
    # The AUTHORITATIVE half: the guard below trusts a declaration, not a regex.
    declared_tables: set[str] = set()
    # ``# DB_BASELINE: true`` in the check's own header: it will query
    # ``baseline.<table>``, so the pre-agent schema is a hard dependency, not a
    # nicety. BASELINE_DBS lists the per-connector pre-agent databases the
    # exporter created (empty in a bundle exported without a baseline at all).
    wants_baseline = False
    baseline_dbs: list[Path] = []
    if is_db:
        import db_consolidate

        table_filter = db_consolidate.resolve_table_filter(code)
        declared_tables = db_consolidate.extract_declared_tables_from_code(code)
        wants_baseline = db_consolidate.extract_baseline_flag_from_code(code)
        if wants_baseline:
            baseline_dbs = [
                Path(part)
                for part in os.environ.get("BASELINE_DBS", "").split(os.pathsep)
                if part
            ]

    trajectory = _load_trajectory(conversation_path)
    ctx = _MountedSnapshotCtx(
        mounts={"filesystem": filesystem_root, ".apps_data": apps_data_root},
        trajectory=trajectory,
        table_filter=table_filter,
        baseline_dbs=baseline_dbs,
    )

    try:
        # Arm the timeout before any DB work: the table-presence guard's
        # ctx.list_tables() triggers the .apps_data consolidation, which counts
        # against the verifier's time budget like check(ctx). Also bounds
        # module-level code that spins before ``def check`` is defined.
        _install_timeout(timeout_seconds)
        try:
            # If the code references tables but the filtered load yielded none,
            # the capture is broken — surface ERROR rather than a silent false
            # fail. Checking "zero loaded" (not name-by-name) is robust to
            # schema-qualified names that the filter regex can't fully match.
            # Gate on real DB usage: a file-only check can carry phantom table
            # names extracted from prose in its source (e.g. ".docx" -> 'docx',
            # "FCStd" -> 'fcstd'), which must not be read as a broken DB capture.
            uses_db_api = any(
                api in code
                for api in (
                    "query_db",
                    "list_tables",
                    "has_table",
                    "table_row_count",
                    "table_columns",
                )
            )
            if is_db and table_filter and uses_db_api and not ctx.list_tables():
                # Recover a prose phantom, but only when nothing AUTHORITATIVE
                # named a table: a declared `# DB_TABLES:` entry that does not
                # load is a real broken capture. See reload_unfiltered.
                if not declared_tables:
                    ctx.reload_unfiltered()
                if not ctx.list_tables():
                    _write_score(
                        score_path,
                        0.0,
                        "invalid",
                        f"referenced tables {sorted(table_filter)} not found in app database",
                    )
                    return 1

            # A declared baseline that isn't there must fail LOUDLY (archipelago's
            # rule). Letting the check run instead grades every seed row as
            # agent-created, or — for the guards, whose except-clause commonly
            # swallows the "no such table: baseline.x" — reports PASS having
            # compared nothing. After the filter guard above, so a reload_unfiltered
            # rebuild is reflected here rather than invalidated by it.
            if wants_baseline and uses_db_api:
                baseline_tables = {name.lower() for name in ctx.baseline_tables()}
                # Per-table, not just "some baseline loaded": one unreadable
                # connector among several leaves a non-empty baseline that is
                # missing exactly the table this check diffs against, which is
                # the silent-miscompare case all over again. A declared table
                # absent from BOTH sides is not a baseline problem (nothing to
                # diff), so only the ones present in the final state count.
                missing = {
                    table
                    for table in declared_tables
                    & {n.lower() for n in ctx.list_tables()}
                    if table not in baseline_tables
                }
                # No manifest to reason with: any source build_baseline_db skipped
                # could be the connector this check diffs, and the baseline it did
                # load (an unrelated connector) would mask that.
                unreadable = (
                    []
                    if declared_tables
                    else db_consolidate.unreadable_baseline_sources(
                        [str(path) for path in baseline_dbs]
                    )
                )
                if not baseline_tables or missing or unreadable:
                    detail = (
                        f"declared tables {sorted(missing)} missing from it"
                        if missing
                        else f"sources {sorted(unreadable)} are unreadable and the "
                        "check declares no '# DB_TABLES:' manifest to scope them"
                        if unreadable
                        else "no pre-agent baseline could be loaded"
                    )
                    _write_score(
                        score_path,
                        0.0,
                        "invalid",
                        f"check declares '# DB_BASELINE: true' but {detail} "
                        f"(sources: {[str(p) for p in baseline_dbs]})",
                    )
                    return 1

            with tempfile.TemporaryDirectory(prefix="code_verifier_") as tmpdir:
                module_path = Path(tmpdir) / f"verifier_{verifier_id}.py"
                module_path.write_text(code, encoding="utf-8")
                spec = importlib.util.spec_from_file_location(
                    f"verifier_{verifier_id}", module_path
                )
                if spec is None or spec.loader is None:
                    _write_score(
                        score_path, 0.0, "invalid", "could not load verifier module"
                    )
                    return 1
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                check = getattr(module, "check", None)
                if check is None or not callable(check):
                    _write_score(
                        score_path,
                        0.0,
                        "invalid",
                        "verifier did not define check(ctx)",
                    )
                    return 1
                raw = check(ctx)
        finally:
            try:
                _clear_timeout()
            finally:
                ctx.close()
    except _CheckTimeout as exc:
        # Fail closed with a score — plus, for a caller that asked,
        # the fact that this 0.0 is a non-verdict rather than a finding.
        _note_timeout(str(exc))
        _write_score(score_path, 0.0, "valid", str(exc))
        return 0
    except Exception as exc:
        details = f"verifier raised: {type(exc).__name__}: {exc}"
        sys.stderr.write(traceback.format_exc())
        _write_score(score_path, 0.0, "valid", details)
        return 0

    result = _coerce_result(raw)
    score = 1.0 if result["passed"] else 0.0
    # Exit 0 for any valid score (even 0.0); non-zero is reserved for "invalid".
    _write_score(score_path, score, "valid", result["details"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
