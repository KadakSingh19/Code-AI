"""Simple structural ingestion pipeline.

The pipeline parses source code once and produces two separate projections:
1. relational structural records for file/class/function traversal;
2. code-only text records for embedding.

Persistence is intentionally outside this module.
"""
from __future__ import annotations

import hashlib
import os
from typing import Iterable, List

from .ast_parser import FileInfo
from .id_utils import make_chunk_id, normalize_rel_path
from .semantic_models import (
    ClassRecord,
    EmbeddingRecord,
    ExternalDependencyRecord,
    FileRecord,
    FunctionRecord,
    IngestionResult,
    RelationshipRecord,
)


def _stable_id(prefix: str, *parts: str) -> str:
    value = "|".join(parts)
    digest = hashlib.sha1(value.encode("utf-8", "ignore")).hexdigest()[:16]
    return f"{prefix}_{digest}"


def _language(path: str) -> str:
    return os.path.splitext(path)[1].lower().lstrip(".") or "unknown"


def _module_name(path: str) -> str:
    path = normalize_rel_path(path)
    base, extension = os.path.splitext(path)
    if extension.lower() == ".py" and base.endswith("/__init__"):
        base = base[:-len("/__init__")]
    return base.replace("/", ".")


def _import_candidates(import_name: str) -> set[str]:
    """Normalize common Python/JS import forms for local-file matching."""
    value = import_name.strip().replace("\\", "/")
    value = value.removesuffix(".py")
    value = value.removesuffix("/index")
    value = value.replace("/", ".")
    parts = [part for part in value.split(".") if part]
    return {".".join(parts[:i]) for i in range(len(parts), 0, -1)}


def _embedding_text(file_info: FileInfo, function) -> str:
    """Return source-oriented text only; IDs and graph metadata stay outside."""
    prefix = []
    if function.class_name:
        prefix.append(f"class {function.class_name}")
    prefix.append(f"function {function.name}")
    return "\n".join(prefix + [function.source]).strip()


def build_semantic_records(
    file_infos: Iterable[FileInfo],
    repository_id: str,
) -> IngestionResult:
    file_infos = list(file_infos)
    result = IngestionResult()
    file_ids: dict[str, str] = {}
    file_ids_by_module: dict[str, str] = {}
    class_ids: dict[tuple[str, str], str] = {}
    function_ids_by_name: dict[str, list[str]] = {}

    for file_info in file_infos:
        path = normalize_rel_path(file_info.file_path)
        file_id = _stable_id("file", repository_id, path)
        file_ids[path] = file_id
        file_ids_by_module[_module_name(path)] = file_id
        result.files.append(FileRecord(
            id=file_id,
            path=path,
            language=_language(path),
            source_code=file_info.raw_source,
        ))
    # Resolve imports only after every repository file has an ID.
    for file_info in file_infos:
        path = normalize_rel_path(file_info.file_path)
        file_id = file_ids[path]
        for imported in file_info.imports:
            target_id = next(
                (file_ids_by_module.get(candidate) for candidate in _import_candidates(imported)
                 if file_ids_by_module.get(candidate)),
                None,
            )
            if target_id:
                result.relationships.append(RelationshipRecord(file_id, target_id, "imports"))
            else:
                result.external_dependencies.append(
                    ExternalDependencyRecord(file_id=file_id, dependency_name=imported)
                )

    for file_info in file_infos:
        path = normalize_rel_path(file_info.file_path)
        file_id = file_ids[path]
        for function in file_info.functions:
            class_id = None
            if function.class_name:
                class_key = (path, function.class_name)
                class_id = class_ids.setdefault(
                    class_key,
                    _stable_id("class", repository_id, path, function.class_name),
                )
                if not any(item.id == class_id for item in result.classes):
                    result.classes.append(ClassRecord(class_id, file_id, function.class_name))
                    result.relationships.append(RelationshipRecord(file_id, class_id, "contains"))

            function_id = make_chunk_id(
                path,
                function.start_line,
                function.end_line,
                function.source,
                function_name=function.name,
                class_name=function.class_name,
            )
            result.functions.append(FunctionRecord(
                id=function_id,
                file_id=file_id,
                class_id=class_id,
                name=function.name,
                start_line=function.start_line,
                end_line=function.end_line,
                source_code=function.source,
            ))
            parent_id = class_id or file_id
            result.relationships.append(RelationshipRecord(parent_id, function_id, "contains"))
            function_ids_by_name.setdefault(function.name, []).append(function_id)
            embedding_id = _stable_id("embedding", repository_id, function_id)
            result.embeddings.append(EmbeddingRecord(
                id=embedding_id,
                repository_id=repository_id,
                code_node_id=function_id,
                text=_embedding_text(file_info, function),
            ))

    # Resolve calls only when the target is unambiguous within the repository.
    for file_info in file_infos:
        path = normalize_rel_path(file_info.file_path)
        for function in file_info.functions:
            source_id = make_chunk_id(
                path, function.start_line, function.end_line, function.source,
                function_name=function.name, class_name=function.class_name,
            )
            for call in function.calls:
                targets = function_ids_by_name.get(call, [])
                if len(targets) == 1:
                    result.relationships.append(RelationshipRecord(source_id, targets[0], "calls"))

    return result
