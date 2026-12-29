#!/usr/bin/env python3
# flake8: noqa
"""Consolidate a container app-state directory into a single read-only SQLite DB.

Self-contained, stdlib-only: ships into the task container and runs as a shutdown
command. Reads .db files, SQL dumps, and CSVs from /.apps_data into one .db file.
"""

import csv
import fcntl
import fnmatch
import hashlib
import json
import os
import re
import shutil
import sqlite3
import stat
import sys
import tempfile
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

_BATCH_SIZE = 100_000
_CHUNK_SIZE = 8 * 1024 * 1024

RAW_ALIAS_SOURCE_REL_ENV = "RAW_ALIAS_SOURCE_REL"
RAW_ALIAS_OUTPUT_PATH_ENV = "RAW_ALIAS_OUTPUT_PATH"
RAW_ALIAS_TMP_SUFFIX = ".raw_alias_tmp.db"
_RAW_ALIAS_INELIGIBLE = 3

# Derived search-index sidecars that must never be treated as source data.
# The Google Workspace connector ships a pre-built vector index
# (``workspace_docvec_<hash>.db``) beside its ``workspace.db``: a multi-GB
# embeddings blob with no business rows. Left in the candidate set it can
# out-size ``workspace.db`` and win the shallowest-then-largest ``_best``
# pick, making the baseline a copy of the search index instead of the data
# the agent actually mutates.
_DEFAULT_EXCLUDED_DB_GLOBS: tuple[str, ...] = ("workspace_docvec_*.db",)


def _excluded_db_globs() -> tuple[str, ...]:
    """Active exclusion patterns: ``EXCLUDED_DB_GLOBS`` (comma-separated
    filename globs; set-but-empty disables exclusion) or the default."""
    raw = os.environ.get("EXCLUDED_DB_GLOBS")
    if raw is None:
        return _DEFAULT_EXCLUDED_DB_GLOBS
    return tuple(p.strip() for p in raw.split(",") if p.strip())


def _is_excluded_db(path: Path) -> bool:
    return any(fnmatch.fnmatch(path.name, pattern) for pattern in _excluded_db_globs())


_INSERT_TABLE_RE = re.compile(
    r"INSERT\s+INTO\s+"
    r"(?:(?:\[([^\]]+)\]|`([^`]+)`|'([^']+)'|\"([^\"]+)\"|(\w+))\.)?"
    r"(?:\[([^\]]+)\]|`([^`]+)`|'([^']+)'|\"([^\"]+)\"|(\w+))",
    re.IGNORECASE,
)

_DB_TABLES_HEADER_RE = re.compile(
    r"^[ \t]*#[ \t]*DB_TABLES[ \t]*:[ \t]*(.*)$", re.IGNORECASE | re.MULTILINE
)

# SQL keywords, data types, and common tokens that the regex heuristic in
# ``_extract_table_names_from_code`` might capture as table names.
_SQL_KEYWORDS: frozenset[str] = frozenset(
    {
        # Original set ----------------------------------------------------------
        "select",
        "where",
        "values",
        "set",
        "from",
        "join",
        "into",
        "update",
        "table",
        "if",
        "exists",
        "not",
        "null",
        "true",
        "false",
        "as",
        "on",
        "and",
        "or",
        "order",
        "group",
        "by",
        "having",
        "limit",
        "offset",
        "union",
        "all",
        "distinct",
        "case",
        "when",
        "then",
        "else",
        "end",
        "like",
        "in",
        "between",
        "is",
        # SQL data types --------------------------------------------------------
        "decimal",
        "integer",
        "int",
        "varchar",
        "char",
        "float",
        "double",
        "text",
        "boolean",
        "bool",
        "date",
        "time",
        "timestamp",
        "json",
        "jsonb",
        "blob",
        "real",
        "numeric",
        # JOIN qualifiers / CTE -------------------------------------------------
        "left",
        "right",
        "inner",
        "outer",
        "full",
        "cross",
        "using",
        "with",
        # DDL / DML --------------------------------------------------------------
        "create",
        "insert",
        "delete",
        "alter",
        "drop",
        "primary",
        "key",
        "foreign",
        "constraint",
        "unique",
        "default",
        "check",
        "index",
        "references",
        "cascade",
        "trigger",
        "view",
        # Transaction / procedural -----------------------------------------------
        "begin",
        "commit",
        "rollback",
        "each",
        "row",
        # Aggregation / ordering -------------------------------------------------
        "asc",
        "desc",
        "count",
        "sum",
        "avg",
        "min",
        "max",
        "coalesce",
        "cast",
        # Window functions -------------------------------------------------------
        "over",
        "partition",
        "recursive",
        # INSERT conflict / RETURNING --------------------------------------------
        "returning",
        "conflict",
        "nothing",
        "do",
        # Set operations ---------------------------------------------------------
        "except",
        "intersect",
        # SQLite-specific --------------------------------------------------------
        "replace",
        "autoincrement",
        "temp",
        "temporary",
        # Miscellaneous ----------------------------------------------------------
        "no",
        "action",
        "only",
    }
)

_FILE_EXTENSIONS: frozenset[str] = frozenset(
    {
        "xlsx",
        "xls",
        "csv",
        "tsv",
        "json",
        "jsonl",
        "xml",
        "yaml",
        "yml",
        "txt",
        "log",
        "pdf",
        "doc",
        "docx",
        "html",
        "htm",
        "md",
        "rst",
        "sql",
        "db",
        "sqlite",
        "sqlite3",
        "py",
        "js",
        "ts",
        "jsx",
        "tsx",
        "css",
        "scss",
        "zip",
        "gz",
        "tar",
        "bz2",
        "xz",
        "png",
        "jpg",
        "jpeg",
        "gif",
        "svg",
        "ico",
    }
)


# Same grammar as archipelago's streaming._DB_BASELINE_HEADER_RE: a verifier opts
# into the pre-agent ``baseline`` schema with a header line of its own, so both
# runtimes read one authoring contract.
_DB_BASELINE_HEADER_RE = re.compile(
    r"^[ \t]*#[ \t]*DB_BASELINE[ \t]*:[ \t]*(true|yes|1)[ \t]*$",
    re.IGNORECASE | re.MULTILINE,
)


def extract_baseline_flag_from_code(code: str) -> bool:
    """True when the code opts into baseline DB access via ``# DB_BASELINE: true``.

    Declaring it makes the baseline a HARD dependency: the code then writes
    ``baseline.<table>`` into its SQL, which errors without the attached schema.
    """
    return bool(_DB_BASELINE_HEADER_RE.search(code))


def extract_declared_tables_from_code(code: str) -> set[str]:
    tables: set[str] = set()
    for m in _DB_TABLES_HEADER_RE.finditer(code):
        for token in m.group(1).split(","):
            name = token.strip().strip("`'\"").lower()
            if name:
                tables.add(name)
    return tables


def _extract_table_names_from_code(code: str) -> set[str]:
    tables: set[str] = set()
    # ``(?:\w+\.)?`` so a schema-qualified ref (``analytics.orders``) captures the
    # table (``orders``) — what the loader stores — not the schema.
    for pattern in (
        r"FROM\s+[`'\"]?(?:\w+\.)?(\w+)",
        r"JOIN\s+[`'\"]?(?:\w+\.)?(\w+)",
        r"INTO\s+[`'\"]?(?:\w+\.)?(\w+)",
        r"UPDATE\s+[`'\"]?(?:\w+\.)?(\w+)",
        r"TABLE\s+[`'\"]?(?:\w+\.)?(\w+)",
        r"table_row_count\(\s*[\"'](\w+)[\"']",
        r"table_columns\(\s*[\"'](\w+)[\"']",
        # Bounded by the closing quote and allowing spaces: ``has_table`` names
        # a table that is often referenced nowhere else in the verifier, and a
        # spaced DocType (``tabJournal Entry``) must not truncate at the space.
        r"has_table\(\s*[`\"']([\w -]+)[`\"']",
        r"query_db\(\s*[\"'].*?\bFROM\s+[`\"']?(?:\w+\.)?(\w+)",
    ):
        for m in re.finditer(pattern, code, re.IGNORECASE):
            tables.add(m.group(1).lower())

    tables -= _SQL_KEYWORDS

    # Remove Python import targets: ``from decimal import Decimal``
    for m in re.finditer(r"\bfrom\s+(\w+)\s+import\b", code, re.IGNORECASE):
        tables.discard(m.group(1).lower())

    # Remove file-extension stems: ``from transition.xlsx`` captures both
    # ``transition`` (via the FROM pattern) and ``xlsx`` (via the schema-
    # qualified ``(?:\w+\.)?`` group treating ``transition.`` as a schema).
    # Only match known file extensions so that real schema-qualified SQL
    # references like ``FROM analytics.orders`` are not affected.
    for m in re.finditer(r"\bfrom\s+(\w+)\.(\w+)", code, re.IGNORECASE):
        if m.group(2).lower() in _FILE_EXTENSIONS:
            tables.discard(m.group(1).lower())
            tables.discard(m.group(2).lower())

    return tables


def resolve_table_filter(code: str) -> set[str]:
    # Intentionally a tolerated superset: the extractor may match table-like
    # tokens in prose/strings. Phantom names that map to no real table are
    # simply ignored by the consolidation, and code_verifier's table-presence
    # guard is gated on real DB-API usage — so over-extraction is harmless.
    # Do NOT tighten this: narrowing risks under-scoping a real DB check and
    # producing a spurious "no such table".
    return extract_declared_tables_from_code(code) | _extract_table_names_from_code(
        code
    )


# --- Inlined SQL INSERT parser (chunked, streaming, mysqldump-friendly) ------


class _SQLInsertParser:
    _INSERT_HEADER_RE = re.compile(
        r"\s*INSERT\s+INTO\s+"
        r"(?:(?:\[([^\]]+)\]|`([^`]+)`|'([^']+)'|\"([^\"]+)\"|(\w+))\.)?"
        r"(?:\[([^\]]+)\]|`([^`]+)`|'([^']+)'|\"([^\"]+)\"|(\w+))\s*"
        r"(?:\(([^)]+)\))?\s*VALUES\s*",
        re.IGNORECASE,
    )

    def iter_rows(self, content: str) -> Iterator[tuple[str, dict[str, Any]]]:
        for stmt_start, stmt_end in self._split_statements(content):
            pos = stmt_start
            while pos < stmt_end and content[pos] in (" ", "\t", "\n", "\r"):
                pos += 1
            if stmt_end - pos < 6 or content[pos : pos + 6].upper() != "INSERT":
                continue
            match = self._INSERT_HEADER_RE.match(content, pos=pos, endpos=stmt_end)
            if not match:
                continue
            schema_name = (
                match.group(1)
                or match.group(2)
                or match.group(3)
                or match.group(4)
                or match.group(5)
            )
            table_name_raw = (
                match.group(6)
                or match.group(7)
                or match.group(8)
                or match.group(9)
                or match.group(10)
            )
            if not table_name_raw:
                continue
            table_name = table_name_raw.lower()
            if schema_name and schema_name.lower() != "public":
                table_name = f"{schema_name.lower()}.{table_name}"
            columns_str = match.group(11)
            columns: list[str] | None = None
            if columns_str:
                columns = [c.strip().strip("`'\"") for c in columns_str.split(",")]
            for tuple_str in self._extract_tuples(content, match.end(), stmt_end):
                values = self._parse_tuple_values(tuple_str)
                if columns:
                    row = dict(zip(columns, values, strict=False))
                else:
                    row = {f"col{j}": v for j, v in enumerate(values)}
                yield (table_name, row)

    def _split_statements(self, content: str) -> Iterator[tuple[int, int]]:
        stmt_start = 0
        i = 0
        in_string = False
        string_char: str | None = None
        in_dollar_quote = False
        dollar_tag = ""
        while i < len(content):
            char = content[i]
            if in_dollar_quote:
                if char == "$" and content[i : i + len(dollar_tag)] == dollar_tag:
                    i += len(dollar_tag)
                    in_dollar_quote = False
                    dollar_tag = ""
                else:
                    i += 1
                continue
            if in_string:
                if char == string_char and string_char is not None:
                    escape_type = self._get_quote_escape_type(content, i, string_char)
                    if escape_type is None:
                        in_string = False
                        string_char = None
                    elif escape_type == "doubled":
                        i += 2
                        continue
                i += 1
                continue
            if char == "$":
                j = i + 1
                while j < len(content) and (content[j].isalnum() or content[j] == "_"):
                    j += 1
                if j < len(content) and content[j] == "$":
                    dollar_tag = content[i : j + 1]
                    in_dollar_quote = True
                    i = j + 1
                    continue
            if char in ("'", '"'):
                in_string = True
                string_char = char
                i += 1
                continue
            if char == ";":
                yield (stmt_start, i)
                stmt_start = i + 1
                i += 1
                continue
            i += 1
        if stmt_start < len(content):
            yield (stmt_start, len(content))

    def _get_quote_escape_type(self, s: str, pos: int, quote_char: str) -> str | None:
        if pos == 0:
            return None
        num_backslashes = 0
        check_pos = pos - 1
        while check_pos >= 0 and s[check_pos] == "\\":
            num_backslashes += 1
            check_pos -= 1
        if num_backslashes % 2 == 1:
            return "backslash"
        if pos + 1 < len(s) and s[pos + 1] == quote_char:
            return "doubled"
        return None

    def _extract_tuples(self, content: str, start: int, end: int) -> Iterator[str]:
        depth = 0
        in_string = False
        string_char: str | None = None
        tuple_start = start
        i = start
        while i < end:
            char = content[i]
            if in_string:
                if char == string_char and string_char is not None:
                    escape_type = self._get_quote_escape_type(content, i, string_char)
                    if escape_type is None:
                        in_string = False
                        string_char = None
                    elif escape_type == "doubled":
                        i += 2
                        continue
            elif char in ("'", '"'):
                in_string = True
                string_char = char
            elif char == "(":
                if depth == 0:
                    tuple_start = i + 1
                depth += 1
            elif char == ")":
                depth -= 1
                if depth == 0:
                    yield content[tuple_start:i]
            i += 1

    def _parse_tuple_values(self, tuple_str: str) -> list[Any]:
        values: list[Any] = []
        value_start = 0
        in_string = False
        string_char: str | None = None
        depth = 0
        i = 0
        while i < len(tuple_str):
            char = tuple_str[i]
            if in_string:
                if char == string_char and string_char is not None:
                    escape_type = self._get_quote_escape_type(tuple_str, i, string_char)
                    if escape_type is None:
                        in_string = False
                        string_char = None
                    elif escape_type == "doubled":
                        i += 2
                        continue
            elif char in ("'", '"'):
                in_string = True
                string_char = char
            elif char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
            elif char == "," and depth == 0:
                values.append(self._parse_value(tuple_str[value_start:i].strip()))
                value_start = i + 1
            i += 1
        trailing = tuple_str[value_start:].strip()
        if trailing:
            values.append(self._parse_value(trailing))
        return values

    def _parse_value(self, value_str: str) -> Any:
        if not value_str or value_str.upper() == "NULL":
            return None
        if (value_str.startswith("'") and value_str.endswith("'")) or (
            value_str.startswith('"') and value_str.endswith('"')
        ):
            return self._unescape_sql_string(value_str[1:-1], value_str[0])
        try:
            if "." in value_str:
                return float(value_str)
            return int(value_str)
        except ValueError:
            return value_str

    def _unescape_sql_string(self, s: str, quote_char: str) -> str:
        result: list[str] = []
        i = 0
        while i < len(s):
            char = s[i]
            if char == "\\":
                if i + 1 < len(s):
                    nxt = s[i + 1]
                    mapped = {
                        "\\": "\\",
                        "'": "'",
                        '"': '"',
                        "n": "\n",
                        "r": "\r",
                        "t": "\t",
                        "0": "\0",
                        "b": "\b",
                        "%": "%",
                        "_": "_",
                    }.get(nxt)
                    if mapped is not None:
                        result.append(mapped)
                        i += 2
                        continue
                    result.append(char)
                    i += 1
                else:
                    result.append(char)
                    i += 1
            elif char == quote_char and i + 1 < len(s) and s[i + 1] == quote_char:
                result.append(quote_char)
                i += 2
            else:
                result.append(char)
                i += 1
        return "".join(result)


def _iter_filtered_rows_fast(
    stream: Any, table_filter: set[str] | None
) -> Iterator[tuple[str, dict[str, Any]]]:
    parser = _SQLInsertParser()
    buf = ""
    pos = 0
    eof = False

    def _refill() -> bool:
        nonlocal buf, eof
        if eof:
            return False
        chunk = stream.read(_CHUNK_SIZE)
        if not chunk:
            eof = True
            return False
        buf += chunk
        return True

    def _trim(up_to: int) -> None:
        nonlocal buf, pos
        if up_to > 0:
            buf = buf[up_to:]
            pos -= up_to

    _refill()
    while True:
        m = _INSERT_TABLE_RE.search(buf, pos)
        if m is None:
            if not _refill():
                break
            if len(buf) > _CHUNK_SIZE + 4096:
                _trim(len(buf) - 4096)
            continue
        raw = m.group(6) or m.group(7) or m.group(8) or m.group(9) or m.group(10)
        table_name = (raw or "").lower()
        if table_filter and table_name not in table_filter:
            skip_from = m.end()
            while True:
                semi = buf.find(";\n", skip_from)
                if semi >= 0:
                    pos = semi + 2
                    break
                _trim(max(0, len(buf) - 2))
                skip_from = 0
                if not _refill():
                    pos = len(buf)
                    break
            _trim(pos)
            continue
        stmt_start = m.start()
        search_from = m.end()
        while True:
            semi = buf.find(";\n", search_from)
            if semi >= 0:
                stmt_text = buf[stmt_start : semi + 1]
                pos = semi + 2
                break
            search_from = max(0, len(buf) - 2)
            if not _refill():
                stmt_text = buf[stmt_start:]
                pos = len(buf)
                break
        yield from parser.iter_rows(stmt_text)
        _trim(pos)


# --- Source discovery + loading ----------------------------------------------


# FTS sidecar databases (``<main>.fts.db`` beside ``<main>.db``) hold only
# derived FTS5 index shadow tables — never
# graded state. They must not be consolidation sources: the unfiltered path
# could pick a large sidecar as its single "best" .db (shipping an index
# instead of the connector data), and the filtered union would open it for
# nothing (or fail the strict-sources gate on a sidecar mid-write).
_FTS_SIDECAR_SUFFIX = ".fts.db"


def _walk_files(apps_data_dir: Path, suffix: str) -> list[Path]:
    out: list[Path] = []
    for path in apps_data_dir.rglob(f"*{suffix}"):
        if "__MACOSX" in path.parts or not path.is_file():
            continue
        if suffix == ".db" and path.name.endswith(_FTS_SIDECAR_SUFFIX):
            continue
        out.append(path)
    return out


def _is_sql_dump(path: Path) -> bool:
    return path.name.endswith("_dump.sql") or path.name == "database_dump.sql"


def _order_key(path: Path, base: Path) -> tuple[int, int]:
    # Shallowest, then largest, so a connector's primary .db wins.
    return (len(path.relative_to(base).parts), -path.stat().st_size)


def _best(paths: list[Path], base: Path) -> Path | None:
    if not paths:
        return None
    return min(paths, key=lambda p: _order_key(p, base))


def _flush(
    conn: sqlite3.Connection,
    table_columns: dict[str, tuple[str, ...]],
    pending: dict[str, list[list[Any]]],
) -> None:
    for table_name, rows in pending.items():
        if not rows:
            continue
        n = len(table_columns[table_name])
        ph = ",".join(["?"] * n)
        conn.executemany(f'INSERT INTO "{table_name}" VALUES ({ph})', rows)
    conn.commit()


def _restrict_output_mode(out_path: str) -> None:
    # The output is raw connector data (a pre-agent baseline when run in a
    # delivered image): sqlite3.connect/copyfile create it with the default
    # umask (0644, world-readable), so it must not rely on the parent dir
    # alone to keep the unprivileged agent user out. Only bits are CLEARED
    # (intersect, never set): an already-private output — code_verifier's
    # mkstemp temp file is 0600 — must not gain group read.
    try:
        os.chmod(out_path, stat.S_IMODE(os.stat(out_path).st_mode) & 0o640)
    except OSError:
        pass


def _copy_db(src_db: Path, out_path: str) -> None:
    # Whole-database copy: instant and zero-memory (vs. row-copying, which
    # fetchall()s whole tables → OOM on multi-GB connector DBs), and it preserves
    # the source schema (PRIMARY KEYs / indexes) so the downstream diff can use
    # its fast keyed path. But a raw file copy only grabs the main .db: if the
    # source has a WAL (-wal) or a hot rollback journal (-journal) sidecar,
    # committed/recoverable pages live outside it (a raw copy would miss WAL pages
    # or include un-rolled-back journal pages). In that case open through SQLite —
    # which checkpoints the WAL / rolls back a hot journal — and back up a
    # consistent snapshot page-by-page instead.
    sidecar = any(
        src_db.with_name(src_db.name + ext).exists() for ext in ("-wal", "-journal")
    )
    if sidecar:
        src = sqlite3.connect(str(src_db))  # read-write: enables journal recovery
        dst = sqlite3.connect(out_path)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
    else:
        shutil.copyfile(src_db, out_path)
    _restrict_output_mode(out_path)


def _content_sidecar_exists(path: Path) -> bool:
    return any(Path(f"{path}{suffix}").is_file() for suffix in ("-wal", "-journal"))


def _file_signature(path: Path) -> tuple[int, ...]:
    stat_result = path.stat()
    return (
        stat_result.st_dev,
        stat_result.st_ino,
        stat_result.st_size,
        stat_result.st_mtime_ns,
        stat_result.st_ctime_ns,
    )


def _schema_signature(path: Path) -> tuple[tuple[Any, ...], bool]:
    uri = f"{path.resolve().as_uri()}?mode=ro&immutable=1"
    conn = sqlite3.connect(uri, uri=True)
    try:
        rows = tuple(
            conn.execute(
                "SELECT type, name, tbl_name, sql, rootpage FROM sqlite_master "
                "ORDER BY type, name"
            )
        )
    finally:
        conn.close()
    virtual = any(
        row[0] == "table"
        and (not row[4] or (row[3] or "").lstrip().upper().startswith("CREATE VIRTUAL"))
        for row in rows
    )
    return rows, virtual


def _unlink_db_family(path: Path) -> None:
    for suffix in ("", "-wal", "-shm", "-journal"):
        try:
            Path(f"{path}{suffix}").unlink()
        except FileNotFoundError:
            pass


def _raw_alias_paths(out_path: str, raw_alias_path: str) -> tuple[Path, Path]:
    out = Path(os.path.abspath(out_path))
    out.parent.mkdir(parents=True, exist_ok=True)
    raw = Path(os.path.abspath(raw_alias_path))
    raw_root_path = Path(os.path.abspath(out.parent / "raw"))
    try:
        raw.relative_to(raw_root_path)
    except ValueError as exc:
        raise ValueError(f"raw alias {raw} must stay under {raw_root_path}") from exc
    out_parent = out.parent.resolve()
    raw_root_path.mkdir(mode=0o750, exist_ok=True)
    raw_root = raw_root_path.resolve()
    try:
        raw_root.relative_to(out_parent)
    except ValueError as exc:
        raise ValueError(f"raw alias root {raw_root} escapes {out_parent}") from exc
    os.makedirs(raw.parent, mode=0o750, exist_ok=True)
    try:
        raw.parent.resolve().relative_to(raw_root)
    except ValueError as exc:
        raise ValueError(f"raw alias {raw} must stay under {raw_root}") from exc
    return out, raw


def build_consolidated_db_with_raw_alias(
    apps_data_dir: str,
    out_path: str,
    source_rel: str,
    raw_alias_path: str,
) -> list[str] | None:
    """Build one selected plain DB once; final destinations must be pre-cleared."""
    base = Path(apps_data_dir).resolve()
    if not base.is_dir():
        return None
    db_files = [p for p in _walk_files(base, ".db") if not _is_excluded_db(p)]
    if len(db_files) != 1:
        return None
    source = (base / source_rel).resolve()
    try:
        source.relative_to(base)
    except ValueError:
        return None
    if db_files[0].resolve() != source or _content_sidecar_exists(source):
        return None
    try:
        source_signature = _file_signature(source)
        source_schema, source_virtual = _schema_signature(source)
    except (OSError, sqlite3.Error):
        return None
    names = sorted(
        row[1]
        for row in source_schema
        if row[0] == "table" and not str(row[1]).startswith("sqlite_")
    )
    if not names or source_virtual:
        return None

    out, raw = _raw_alias_paths(out_path, raw_alias_path)
    if any(
        os.path.lexists(f"{path}{suffix}")
        for path in (out, raw)
        for suffix in ("", "-wal", "-shm", "-journal")
    ):
        raise FileExistsError("raw alias destinations must be removed before capture")
    out_tmp = out.with_name(out.name + RAW_ALIAS_TMP_SUFFIX)
    link_tmp = raw.with_name(raw.name + RAW_ALIAS_TMP_SUFFIX)
    _unlink_db_family(out_tmp)
    try:
        link_tmp.unlink()
    except FileNotFoundError:
        pass
    out_installed = False
    try:
        _copy_db(source, str(out_tmp))
        output_schema, output_virtual = _schema_signature(out_tmp)
        if (
            output_virtual
            or output_schema != source_schema
            or _content_sidecar_exists(source)
            or _file_signature(source) != source_signature
        ):
            raise RuntimeError(
                "source changed or output schema diverged during alias capture"
            )
        target = os.path.relpath(out, raw.parent)
        os.symlink(target, link_tmp)
        os.replace(out_tmp, out)
        out_installed = True
        os.replace(link_tmp, raw)
    except BaseException:
        _unlink_db_family(out_tmp)
        try:
            link_tmp.unlink()
        except FileNotFoundError:
            pass
        if out_installed:
            _unlink_db_family(out)
        raise
    return names


def _ro_uri(db_path: Path, immutable: bool = False) -> str:
    """Read-only URI for a source database. ``immutable`` also promises SQLite the
    file cannot change, so it neither locks it nor creates ``-shm``/``-wal``
    sidecars — what a SHARED artifact needs (the pre-agent baseline is read by
    both this runtime and db_diff_sql, and the diff judge fingerprints its
    sidecars). Downgraded to a plain read-only open when a non-empty ``-wal``
    sits beside the file: immutable skips the log and would read stale content.
    """
    if immutable:
        wal = db_path.with_name(f"{db_path.name}-wal")
        try:
            hot = wal.stat().st_size > 0
        except OSError:
            hot = False
        if not hot:
            return f"file:{db_path}?mode=ro&immutable=1"
    return f"file:{db_path}?mode=ro"


def _db_table_names(db_path: Path, immutable: bool = False) -> list[str]:
    src = sqlite3.connect(_ro_uri(db_path, immutable), uri=True)
    try:
        return sorted(
            r[0]
            for r in src.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            )
        )
    finally:
        src.close()


def _load_db_file(
    conn: sqlite3.Connection,
    db_path: Path,
    table_filter: set[str] | None,
    immutable: bool = False,
) -> list[str]:
    # Reached only for the FILTERED case (an unfiltered single .db is whole-file
    # copied by build_consolidated_db). Stream rows in batches — never fetchall().
    loaded: list[str] = []
    src = sqlite3.connect(_ro_uri(db_path, immutable), uri=True)
    try:
        for table in _db_table_names(db_path, immutable):
            if table_filter and table.lower() not in table_filter:
                continue
            # Generated (GENERATED ALWAYS AS) columns cannot be INSERTed into —
            # copy only ordinary columns; the preserved DDL recomputes the rest.
            # PRAGMA table_xinfo "hidden": 0=normal, 2=virtual generated,
            # 3=stored generated.
            cols = [
                r[1] for r in src.execute(f'PRAGMA table_xinfo("{table}")') if r[6] == 0
            ]
            if not cols:
                continue
            col_list = ", ".join(f'"{c}"' for c in cols)
            cur = src.execute(f'SELECT {col_list} FROM "{table}"')
            exists = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                (table,),
            ).fetchone()
            if not exists:
                # Preserve the source DDL (PRIMARY KEY, types) so consumers that
                # key on it — e.g. db_diff_sql's keyed UPDATE diff — behave the
                # same as with a whole-file copy of the source database. A DDL
                # this connection cannot replay (custom collation, extension
                # virtual table) falls back to the plain column list rather
                # than aborting the whole consolidation.
                ddl = src.execute(
                    "SELECT sql FROM sqlite_master WHERE type='table' AND name=?",
                    (table,),
                ).fetchone()
                col_defs = ", ".join(f'"{c}"' for c in cols)
                try:
                    if ddl and ddl[0]:
                        conn.execute(ddl[0])
                    else:
                        conn.execute(f'CREATE TABLE "{table}" ({col_defs})')
                except sqlite3.Error:
                    conn.execute(f'CREATE TABLE "{table}" ({col_defs})')
            col_names = ", ".join(f'"{c}"' for c in cols)
            insert = (
                f'INSERT INTO "{table}" ({col_names}) '
                f"VALUES ({','.join(['?'] * len(cols))})"
            )
            while True:
                batch = cur.fetchmany(10000)
                if not batch:
                    break
                conn.executemany(insert, batch)
            loaded.append(table)
        conn.commit()
    finally:
        src.close()
    return loaded


def _load_sql_dump(
    conn: sqlite3.Connection, dump_path: Path, table_filter: set[str] | None
) -> list[str]:
    table_columns: dict[str, tuple[str, ...]] = {}
    pending: dict[str, list[list[Any]]] = {}
    pending_count = 0
    with dump_path.open("r", encoding="utf-8", errors="replace") as stream:
        # Stream in bounded chunks; never read a multi-GB dump fully into memory.
        row_iter = _iter_filtered_rows_fast(stream, table_filter)
        for table_name, row in row_iter:
            if table_name.startswith("sqlite_"):
                continue
            if table_name not in table_columns:
                columns = tuple(row.keys())
                table_columns[table_name] = columns
                col_defs = ", ".join(f'"{c}"' for c in columns)
                conn.execute(f'CREATE TABLE IF NOT EXISTS "{table_name}" ({col_defs})')
            columns = table_columns[table_name]
            pending.setdefault(table_name, []).append([row.get(c) for c in columns])
            pending_count += 1
            if pending_count >= _BATCH_SIZE:
                _flush(conn, table_columns, pending)
                pending.clear()
                pending_count = 0
    _flush(conn, table_columns, pending)
    return sorted(table_columns.keys())


def _load_csvs(
    conn: sqlite3.Connection, apps_data_dir: Path, table_filter: set[str] | None
) -> list[str]:
    table_columns: dict[str, tuple[str, ...]] = {}
    pending: dict[str, list[list[Any]]] = {}
    pending_count = 0
    for path in sorted(_walk_files(apps_data_dir, ".csv")):
        table = path.stem.lower().replace("-", "_")
        if table_filter and table not in table_filter:
            continue
        with path.open(encoding="utf-8", errors="replace", newline="") as fh:
            reader = csv.DictReader(fh)
            if reader.fieldnames is None:
                continue
            columns = tuple(reader.fieldnames)
            table_columns[table] = columns
            col_defs = ", ".join(f'"{c}"' for c in columns)
            conn.execute(f'CREATE TABLE IF NOT EXISTS "{table}" ({col_defs})')
            for row in reader:
                pending.setdefault(table, []).append([row.get(c) for c in columns])
                pending_count += 1
                if pending_count >= _BATCH_SIZE:
                    _flush(conn, table_columns, pending)
                    pending.clear()
                    pending_count = 0
    _flush(conn, table_columns, pending)
    return sorted(table_columns.keys())


def _dbs_with_tables(
    paths: list[Path], table_filter: set[str], strict_sources: bool = False
) -> list[Path]:
    # DBs that hold at least one referenced (lower-cased) table name. With
    # ``strict_sources`` an unopenable candidate FAILS the consolidation (fail
    # closed): it might own a referenced table, and silently skipping it would
    # produce a valid-looking output missing that table — which a baseline/final
    # diff then misreads as the agent creating or deleting every row. Grading
    # consumers (code_verifier) keep the historical skip so an unrelated
    # unreadable .db beside the graded data does not zero the check.
    out: list[Path] = []
    for path in paths:
        try:
            names = {name.lower() for name in _db_table_names(path)}
        except sqlite3.Error as exc:
            if strict_sources:
                raise RuntimeError(
                    f"table-filtered consolidation: cannot open candidate "
                    f"database {path}: {exc}"
                ) from exc
            continue
        if names & table_filter:
            out.append(path)
    return out


def _load_filtered_union(
    conn: sqlite3.Connection,
    db_files: list[Path],
    base: Path,
    table_filter: set[str],
    strict_sources: bool = False,
) -> list[str]:
    # A db_code_verifier names the tables it queries, and the DB it grades against
    # should contain those tables wherever they live. A multi-connector root (one
    # .db per service under /logs/verifier/<hook>/) keeps each table in
    # a different connector .db, so each referenced table is loaded from the
    # connector database that holds it, unioning matching tables across every app
    # DB. DBs are visited best-first (shallowest, then
    # largest) so a cross-connector name collision resolves deterministically to the
    # first owner. Phantom filter names that match no table load nothing, so
    # resolve_table_filter's over-extraction stays harmless.
    loaded: list[str] = []
    seen: set[str] = set()
    ordered = sorted(
        _dbs_with_tables(db_files, table_filter, strict_sources),
        key=lambda p: _order_key(p, base),
    )
    for db_path in ordered:
        remaining = table_filter - seen
        if not remaining:
            break
        newly = _load_db_file(conn, db_path, remaining)
        seen.update(name.lower() for name in newly)
        loaded.extend(newly)
    return loaded


def build_consolidated_db(
    apps_data_dir: str,
    out_path: str,
    table_filter: set[str] | None = None,
    strict_sources: bool = False,
) -> list[str]:
    base = Path(apps_data_dir)
    if not base.is_dir():
        return []
    # Single-source priority for the UNFILTERED path, mirroring archipelago's
    # db_code_verifier_eval: best raw .db → else single SQL dump → else all CSVs.
    # A table_filter (a db_code_verifier's referenced tables) instead unions those
    # tables across the connector DBs that own them (see _load_filtered_union).
    db_files = [p for p in _walk_files(base, ".db") if not _is_excluded_db(p)]
    best_db = _best(db_files, base)
    if best_db is not None and not table_filter:
        names = _db_table_names(best_db)
        if names:
            _copy_db(best_db, out_path)
            return names
    conn = sqlite3.connect(out_path)
    conn.execute("PRAGMA journal_mode=OFF")
    conn.execute("PRAGMA synchronous=OFF")
    conn.execute("PRAGMA cache_size=-65536")
    loaded: list[str] = []
    try:
        if table_filter:
            loaded = _load_filtered_union(
                conn, db_files, base, table_filter, strict_sources
            )
        elif best_db is not None:
            loaded = _load_db_file(conn, best_db, None)
        if not loaded:
            best_dump = _best(
                [p for p in _walk_files(base, ".sql") if _is_sql_dump(p)], base
            )
            if best_dump is not None:
                loaded = _load_sql_dump(conn, best_dump, table_filter)
        if not loaded:
            loaded = _load_csvs(conn, base, table_filter)
        conn.commit()
    finally:
        conn.close()
        _restrict_output_mode(out_path)
    return sorted(loaded)


# --- Stage-scoped consolidation cache -----------------------------------------
#
# One grading stage runs every db check of a rubric, each in its own process
# (rewardkit may execute a category's checks.py separately), and each one used to
# re-copy its tables out of the same connector databases — the dominant cost of a
# multi-GB bundle's grading stage. What a consolidation contains is fully
# determined by its sources, the table filter and the source files' identities,
# so a build keyed on exactly that can be shared for the rest of the stage.

_CACHE_META_SUFFIX = ".tables.json"


def read_only_uri(db_path: str, immutable: bool = False) -> str:
    """Public form of ``_ro_uri`` for runtimes opening a consolidation this
    module produced (see its docstring for what ``immutable`` promises)."""
    return _ro_uri(Path(db_path), immutable)


def consolidation_sources(apps_data_dir: str) -> list[Path]:
    """Every file a consolidation of this root could read, in a stable order."""
    base = Path(apps_data_dir)
    return sorted(
        {
            path
            for suffix in (".db", ".sql", ".csv")
            for path in _walk_files(base, suffix)
        }
    )


def _content_tag(path: Path) -> bytes:
    """Cheap evidence that a source file's CONTENTS changed.

    stat alone is not enough to key a cache on: two writes inside one filesystem
    timestamp tick can leave the size and mtime identical, and a same-size
    rewrite is exactly what a connector capture does. Reading the ends is O(1) on
    a multi-GB database, and for SQLite the first page carries the header's
    file-change counter, which every write transaction increments — so a rewritten
    database cannot collide with the copy an earlier check already consolidated.
    """
    window = 4096
    try:
        with open(path, "rb") as fh:
            head = fh.read(window)
            try:
                fh.seek(-window, os.SEEK_END)
            except OSError:
                return head
            return head + fh.read(window)
    except OSError as exc:
        # Unreadable is itself part of the identity: it decides what the build
        # produces, and must not read as "same as when it was readable".
        return f"unreadable:{exc.errno}".encode()


def cache_key(kind: str, sources: list[Path], table_filter: set[str] | None) -> str:
    """Identity of a consolidation: reusing an entry must be indistinguishable
    from rebuilding it, so the key covers what decides the CONTENTS — the caller's
    kind (which sources, and which builder), the effective table filter, and each
    source file's device/inode/size/mtime/ctime plus the ends of its bytes. A
    capture that rewrote a connector database after an earlier check consolidated
    it therefore lands on a new key instead of a stale reuse, which would be a
    wrong grade.

    Each source's ``-wal``/``-journal`` sidecars are keyed alongside it, because
    in WAL mode — which the connector databases in a delivered bundle use — a
    committed transaction lands in the ``-wal`` and need not touch the main file
    at all, not even its header change counter, until a checkpoint. The main
    file's bytes are therefore NOT sufficient evidence of what a consolidation
    would read: ``_copy_db`` deliberately goes through SQLite whenever a sidecar
    is present so those pages are included, so the same pages have to be part of
    the identity. Whether a sidecar exists is keyed too — checkpointing one away
    changes nothing logically but must not be mistaken for a different state
    either way.
    """
    digest = hashlib.sha256()
    digest.update(kind.encode("utf-8"))
    digest.update(b"\0filter:")
    digest.update(
        (",".join(sorted(table_filter)) if table_filter else "*").encode("utf-8")
    )
    for path in sources:
        for member in (path, *(_sidecar_paths(path))):
            try:
                signature = str(_file_signature(member))
            except OSError:
                # Absent is as much a fact about the state as present: a source
                # with no -wal is not the same database as one with a hot -wal.
                digest.update(f"\0{member}|absent".encode())
                continue
            digest.update(f"\0{member}|{signature}|".encode())
            digest.update(_content_tag(member))
    return digest.hexdigest()


def _sidecar_paths(path: Path) -> tuple[Path, ...]:
    """The write-ahead log and rollback journal a source may carry."""
    return tuple(
        path.with_name(f"{path.name}{suffix}") for suffix in ("-wal", "-journal")
    )


def build_or_reuse(
    cache_dir: str, key: str, build: Callable[[str], list[str]]
) -> tuple[Path, list[str]]:
    """``(db_path, tables)`` for ``key``, built at most once per ``cache_dir``.

    Concurrency-safe across processes: an exclusive ``fcntl.flock`` on a per-key
    lock file — the mechanism obi_grading_budget._take_unclaimed already uses to
    share grading state between check processes — makes one process build while
    the others wait for it rather than duplicating a multi-GB copy. Waiting is
    never worse than the build they would have run themselves.

    Never partial: the database is built into a temp file in the same directory
    and published with ``os.replace``, and its table list (which a rebuild would
    have returned) is published the same way afterwards. An entry counts as a hit
    only with both present, so an interrupted build is rebuilt, not read.
    """
    directory = Path(cache_dir)
    directory.mkdir(parents=True, mode=0o750, exist_ok=True)
    db_path = directory / f"{key}.db"
    meta_path = directory / f"{key}{_CACHE_META_SUFFIX}"
    with open(directory / f"{key}.lock", "a") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        try:
            if db_path.is_file() and meta_path.is_file():
                return db_path, list(json.loads(meta_path.read_text(encoding="utf-8")))
            fd, tmp_db = tempfile.mkstemp(
                dir=str(directory), prefix=f"{key}.", suffix=".tmp.db"
            )
            os.close(fd)
            try:
                tables = list(build(tmp_db))
                os.replace(tmp_db, db_path)
            except BaseException:
                _unlink_db_family(Path(tmp_db))
                raise
            tmp_meta = f"{meta_path}.tmp"
            Path(tmp_meta).write_text(json.dumps(tables), encoding="utf-8")
            os.replace(tmp_meta, meta_path)
            return db_path, tables
        finally:
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)


def unreadable_baseline_sources(db_paths: list[str]) -> list[str]:
    """Named baseline sources that are absent or unopenable as SQLite.

    build_baseline_db skips those sources so an unrelated broken connector cannot
    zero a check whose tables live elsewhere. That reasoning needs a table
    manifest; a check declaring ``# DB_BASELINE: true`` without ``# DB_TABLES:``
    gives the caller no way to tell "this connector is irrelevant" from "the
    connector I diff against is gone", so it fails closed on any skipped source.
    """
    return [
        str(path)
        for path in (Path(p) for p in db_paths)
        if not path.is_file() or _table_names_or_none(path) is None
    ]


def _table_names_or_none(db_path: Path) -> list[str] | None:
    try:
        return _db_table_names(db_path, immutable=True)
    except sqlite3.Error:
        return None


def build_baseline_db(
    db_paths: list[str], out_path: str, table_filter: set[str] | None = None
) -> list[str]:
    """Union the named PRE-AGENT databases into ``out_path`` — the file a
    db_code_verifier that declared ``# DB_BASELINE: true`` gets attached as its
    ``baseline`` schema.

    Unlike build_consolidated_db this takes an explicit file list rather than a
    root to walk: the baseline root also holds derived artifacts (the capture's
    ``<hook>.diff_final.db`` is FINAL state, and ``raw/`` duplicates the same
    tables), and walking it could load post-agent rows into ``baseline`` — a
    diff that then reads as "nothing changed". The caller names the per-connector
    baselines it created, so there is nothing to classify here.

    Sources are visited largest-first, the tiebreak _load_filtered_union applies to
    the FINAL side, so a table that (against the connector-disjoint layout) lives in
    two sources resolves to the same owner on both sides and the diff compares like
    with like. With a filter the first owner wins outright; unfiltered the rows
    merge, and either way the collision is logged rather than assumed away, since
    picking a different owner per side reads as agent edits. A source that cannot be opened is skipped
    with a warning: an unrelated unreadable connector must not zero a check whose
    tables live elsewhere — a check with no ``# DB_TABLES:`` manifest to place them
    by cannot draw that line, see unreadable_baseline_sources. Returns the loaded
    table names — empty means the caller declared a baseline it cannot have, which
    is a grading ERROR, not a failed check.
    """
    sources = sorted(
        (path for path in (Path(p) for p in db_paths) if path.is_file()),
        key=lambda p: (-p.stat().st_size, str(p)),
    )
    if not sources:
        return []
    conn = sqlite3.connect(out_path)
    conn.execute("PRAGMA journal_mode=OFF")
    conn.execute("PRAGMA synchronous=OFF")
    conn.execute("PRAGMA cache_size=-65536")
    loaded: list[str] = []
    seen: set[str] = set()
    try:
        for source in sources:
            remaining = table_filter - seen if table_filter is not None else None
            if remaining is not None and not remaining:
                break
            try:
                newly = _load_db_file(conn, source, remaining, immutable=True)
            except sqlite3.Error as exc:
                sys.stderr.write(
                    f"[db_consolidate] baseline: cannot read {source}: {exc}\n"
                )
                continue
            # Unfiltered, a repeated table name appends into the table the earlier
            # source created rather than resolving to one owner, so the baseline
            # side can hold rows the filtered FINAL side attributes to a single
            # connector. Log it: silence here reads as "the agent deleted rows".
            if remaining is None:
                merged = seen & {name.lower() for name in newly}
                if merged:
                    sys.stderr.write(
                        f"[db_consolidate] baseline: {source} re-declares "
                        f"{sorted(merged)}; rows merged into the earlier source's "
                        "table\n"
                    )
            seen.update(name.lower() for name in newly)
            loaded.extend(newly)
        conn.commit()
    finally:
        conn.close()
        _restrict_output_mode(out_path)
    return sorted(loaded)


def main() -> int:
    apps_data_dir = os.environ.get("APPS_DATA_DIR", "/.apps_data")
    out_path = os.environ.get(
        "OUTPUT_DB_PATH", "/app/output/db_code_verifier/consolidated.db"
    )
    # Optional comma-separated table allowlist (lowercase table names). Unset or
    # empty keeps every table — the historical behavior.
    raw_filter = os.environ.get("TABLE_FILTER", "")
    table_filter = {t.strip().lower() for t in raw_filter.split(",") if t.strip()}
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    raw_alias_source = os.environ.get(RAW_ALIAS_SOURCE_REL_ENV, "")
    raw_alias_output = os.environ.get(RAW_ALIAS_OUTPUT_PATH_ENV, "")
    if bool(raw_alias_source) != bool(raw_alias_output):
        print(
            f"db_consolidate: {RAW_ALIAS_SOURCE_REL_ENV} and "
            f"{RAW_ALIAS_OUTPUT_PATH_ENV} must be set together",
            file=sys.stderr,
        )
        return 1
    if raw_alias_source:
        if table_filter:
            return _RAW_ALIAS_INELIGIBLE
        aliased = build_consolidated_db_with_raw_alias(
            apps_data_dir, out_path, raw_alias_source, raw_alias_output
        )
        if aliased is None:
            print("db_consolidate: raw alias fast path ineligible")
            return _RAW_ALIAS_INELIGIBLE
        print(len(aliased))
        return 0

    # The shipped baseline/capture scripts run through main(): fail closed on
    # unopenable source databases so a broken filtered baseline aborts loudly
    # instead of being stamped complete.
    tables = build_consolidated_db(
        apps_data_dir, out_path, table_filter or None, strict_sources=True
    )
    print(len(tables))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
