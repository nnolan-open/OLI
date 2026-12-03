"""
File displacement helper.
"""
import os
from pathlib import Path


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
