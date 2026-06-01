import os
from typing import List, Optional, Set

IGNORE_DIRS = {
    ".git", "__pycache__", ".tox", "venv", ".venv",
    "node_modules", "dist", "build", ".eggs", "*.egg-info"
}

SOURCE_EXTENSIONS = {
    ".py", ".js", ".jsx", ".ts", ".tsx",
    ".java", ".go", ".rs", ".php", ".rb",
    ".c", ".h", ".cpp", ".cc", ".cxx", ".hpp", ".hh", ".hxx",
    ".cs", ".kt", ".kts", ".swift", ".scala",
    ".md",
}

def scan_source_files(repo_path: str, extensions: Optional[Set[str]] = None) -> List[str]:
    """
    Walk the repo directory and return source file paths across common languages.
    Skips common non-source directories.
    """
    source_files = []
    allowed_exts = extensions or SOURCE_EXTENSIONS

    for root, dirs, files in os.walk(repo_path):
        dirs[:] = [
            d for d in dirs
            if d not in IGNORE_DIRS and not d.startswith(".")
        ]
        for fname in files:
            ext = os.path.splitext(fname)[1].lower()
            if ext in allowed_exts:
                source_files.append(os.path.join(root, fname))

    print(f"[scanner] Found {len(source_files)} source files in {repo_path}")
    return source_files


def scan_python_files(repo_path: str) -> List[str]:
    """Backward-compatible wrapper for Python-only scans."""
    return scan_source_files(repo_path, extensions={".py"})
