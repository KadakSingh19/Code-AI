"""Small, persistence-neutral records produced by repository ingestion.

These records deliberately contain no NetworkX objects and no retrieval state.
They can be written to PostgreSQL later without changing the parser.
"""
from dataclasses import dataclass, field
from typing import Optional


@dataclass(frozen=True)
class FileRecord:
    id: str
    path: str
    language: str
    source_code: str


@dataclass(frozen=True)
class ClassRecord:
    id: str
    file_id: str
    name: str
    start_line: int | None = None
    end_line: int | None = None
    source_code: str = ""
    docstring: str = ""


@dataclass(frozen=True)
class FunctionRecord:
    id: str
    file_id: str
    class_id: Optional[str]
    name: str
    start_line: int
    end_line: int
    source_code: str


@dataclass(frozen=True)
class RelationshipRecord:
    source_id: str
    target_id: str
    relationship_type: str


@dataclass(frozen=True)
class ExternalDependencyRecord:
    file_id: str
    dependency_name: str


@dataclass(frozen=True)
class EmbeddingRecord:
    id: str
    repository_id: str
    code_node_id: str
    text: str


@dataclass
class IngestionResult:
    files: list[FileRecord] = field(default_factory=list)
    classes: list[ClassRecord] = field(default_factory=list)
    functions: list[FunctionRecord] = field(default_factory=list)
    relationships: list[RelationshipRecord] = field(default_factory=list)
    external_dependencies: list[ExternalDependencyRecord] = field(default_factory=list)
    embeddings: list[EmbeddingRecord] = field(default_factory=list)
