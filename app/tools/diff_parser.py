"""Utilities for parsing unified Git diffs."""

from __future__ import annotations

import re
import subprocess
from typing import Any


HUNK_HEADER_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")


def parse_unified_diff(raw_diff: str) -> list[dict[str, Any]]:
    """Parse a unified git diff string into per-file structured metadata."""
    files: list[dict[str, Any]] = []
    current_file: dict[str, Any] | None = None
    current_line_no = 0

    for line in raw_diff.splitlines():
        if line.startswith("diff --git "):
            if current_file is not None:
                files.append(current_file)
            parts = line.split()
            b_path = parts[3][2:] if len(parts) >= 4 and parts[3].startswith("b/") else "unknown"
            current_file = {
                "filename": b_path,
                "added_lines": [],
                "removed_lines": [],
                "code_snapshot": "",
                "raw_hunks": [],
            }
            continue

        if current_file is None:
            continue

        if line.startswith("+++ b/"):
            current_file["filename"] = line[6:].strip()
            continue

        hunk_match = HUNK_HEADER_RE.match(line)
        if hunk_match:
            current_line_no = int(hunk_match.group(1))
            current_file["raw_hunks"].append(line)
            continue

        if line.startswith("+") and not line.startswith("+++"):
            content = line[1:]
            current_file["added_lines"].append({"line": current_line_no, "content": content})
            current_file["raw_hunks"].append(line)
            current_line_no += 1
        elif line.startswith("-") and not line.startswith("---"):
            current_file["removed_lines"].append(line[1:])
            current_file["raw_hunks"].append(line)
        elif line.startswith(" "):
            content = line[1:]
            current_file["added_lines"].append({"line": current_line_no, "content": content})
            current_file["raw_hunks"].append(line)
            current_line_no += 1

    if current_file is not None:
        files.append(current_file)

    for f in files:
        f["code_snapshot"] = "\n".join(item["content"] for item in f["added_lines"])

    return files


def get_local_git_diff(repo_path: str = ".", staged: bool = False) -> str:
    """Read git diff directly from a local repository."""
    cmd = ["git", "-C", repo_path, "diff"]
    if staged:
        cmd.append("--cached")
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    return result.stdout
