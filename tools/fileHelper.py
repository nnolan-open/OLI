"""
File helper utilities for the MCP server.
Includes path validation, file operations, and file displacement.
"""

import time
import sqlite3
import os
import json
from pathlib import Path


WORK_DIR = Path("./WorkSpace/").resolve()
WORK_DIR.mkdir(parents=True, exist_ok=True)


def displaceFile(filepath: str, limit: int = 8) -> bool:
    """
    Rotate a file with numeric suffixes: move existing .1 through .limit-1
    up one slot, remove .limit if it exists, then rename the original file
    to .1.

    Args:
        filepath: Path to the file to displace.
        limit: Maximum number of displaced copies to keep (default 8).

    Returns:
        True on success.

    Raises:
        ValueError: If arguments are invalid.
        FileNotFoundError: If the original file does not exist.
        RuntimeError: If a rename/unlink operation fails.
    """
    if not filepath or not isinstance(filepath, str):
        raise ValueError("filepath must be a non-empty string")
    if not isinstance(limit, int) or limit < 1:
        raise ValueError("limit must be a positive integer")

    path = Path(filepath)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {filepath}")
    if not path.is_file():
        raise ValueError(f"Path is not a file: {filepath}")

    try:
        # Remove oldest slot
        oldest = Path(f"{filepath}.{limit}")
        if oldest.exists():
            oldest.unlink()

        # Shift slots down
        for i in range(limit - 1, 0, -1):
            src = Path(f"{filepath}.{i}")
            dst = Path(f"{filepath}.{i + 1}")
            if src.exists():
                src.rename(dst)

        # Promote original file
        path.rename(Path(f"{filepath}.1"))
        return True
    except (OSError, IOError) as e:
        raise RuntimeError(f"Failed to displace file {filepath}: {e}")


def validate_path(user_path: str, work_dir: Path = None) -> Path:
    """
    Validate and resolve a user-provided file path against the fake-chroot
    work directory.

    Args:
        user_path: The path provided by the user/tool caller. Can be relative
                  or absolute (absolute paths are joined to the work dir).
        work_dir:  Optional override for the work directory. Defaults to the
                  module-level WORK_DIR.

    Returns:
        The resolved, validated pathlib.Path within the work directory.

    Raises:
        ValueError: If the resolved path escapes the work directory.
    """
    if work_dir is None:
        work_dir = WORK_DIR

    if not user_path:
        return work_dir

    candidate = (work_dir / user_path).resolve()

    if not (str(candidate) == str(work_dir) or str(candidate).startswith(str(work_dir) + "/")):
        raise ValueError(f"Path escapes work directory: {user_path} -> {candidate}")

    return candidate

def human_size(size_bytes) -> str:
    """Return human-readable file size (ls -h style)."""
    if size_bytes >= 1024**3:
        return f"{size_bytes / 1024**3:.1f}G"
    elif size_bytes >= 1024**2:
        return f"{size_bytes / 1024**2:.1f}M"
    elif size_bytes >= 1024:
        return f"{size_bytes / 1024:.1f}K"
    return str(size_bytes)


def create_sqlite_db(filepath: str, schema_sql: str = None) -> str:
    """
    Create a new SQLite database file. Optionally execute schema SQL to set up tables.
    
    Args:
        filepath: Path to create the database file at
        schema_sql: Optional SQL statements to create tables/indices
    
    Returns:
        Success message
    """
    try:
        conn = sqlite3.connect(filepath)
        cursor = conn.cursor()
        
        if schema_sql:
            cursor.executescript(schema_sql)
        
        conn.commit()
        conn.close()
        
        if schema_sql:
            return f"Created SQLite database at {filepath} with schema"
        else:
            return f"Created empty SQLite database at {filepath}"
    except sqlite3.Error as e:
        return f"Error creating database: {e}"


def query_sqlite(filepath: str, query: str, params: list = None) -> str:
    """
    Execute a SQL query against a SQLite database file.
    
    Args:
        filepath: Path to the SQLite database file
        query: SQL query to execute
        params: Optional list of parameters for parameterized queries
    
    Returns:
        Query results as JSON string, or error message
    """
    try:
        conn = sqlite3.connect(filepath)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        if params:
            cursor.execute(query, params)
        else:
            cursor.execute(query)
        
        # Check if it's a SELECT query that returns rows
        if query.strip().upper().startswith("SELECT"):
            rows = cursor.fetchall()
            # Convert rows to list of dicts for JSON serialization
            results = [dict(row) for row in rows]
            conn.close()
            return json.dumps(results)
        else:
            # For INSERT/UPDATE/DELETE, return affected rows count
            affected = cursor.rowcount
            conn.commit()
            conn.close()
            return json.dumps({"affected_rows": affected})
            
    except sqlite3.Error as e:
        return json.dumps({"error": str(e)})
