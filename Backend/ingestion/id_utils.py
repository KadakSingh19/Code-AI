from __future__ import annotations

import hashlib
import os
import re
from typing import Optional


def normalize_rel_path(file_path: str) -> str:
    return file_path.replace("\\", "/").lstrip("./")


def derive_module_name(file_path: str) -> str:
    rel_path = normalize_rel_path(file_path)
    base, _ = os.path.splitext(rel_path)
    parts = [part for part in base.split("/") if part]
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts) if parts else base.replace("/", ".")


def derive_chunk_type(function_name: Optional[str], class_name: Optional[str]) -> str:
    if function_name:
        return "function"
    if class_name:
        return "class"
    return "module"


def make_chunk_id(
    file_path: str,
    start_line: int,
    end_line: int,
    source: str,
    *,
    function_name: Optional[str] = None,
    class_name: Optional[str] = None,
) -> str:
    rel_path = normalize_rel_path(file_path)
    source_hash = hashlib.sha1(source.encode("utf-8", "ignore")).hexdigest()[:12]
    payload = "|".join(
        [
            rel_path,
            str(start_line),
            str(end_line),
            function_name or "",
            class_name or "",
            source_hash,
        ]
    )
    digest = hashlib.sha1(payload.encode("utf-8")).hexdigest()[:16]
    symbol = function_name or class_name or "chunk"
    symbol = re.sub(r"[^A-Za-z0-9_.-]+", "_", symbol).strip("_") or "chunk"
    return f"{rel_path}::{symbol}@{start_line}-{end_line}-{digest}"


def make_node_id(file_path: str, *, prefix: str = "file") -> str:
    return f"{prefix}::{normalize_rel_path(file_path)}"
