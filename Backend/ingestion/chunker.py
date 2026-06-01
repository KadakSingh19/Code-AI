from typing import List, Dict
from ingestion.ast_parser import FileInfo, FunctionNode
from ingestion.id_utils import derive_chunk_type, derive_module_name, make_chunk_id


FILE_IO_HINTS = {
    "open", "read", "write", "writelines", "readlines", "mkdir", "makedirs",
    "remove", "unlink", "rename", "rmdir", "save", "load", "dump", "loads",
}

NETWORK_HINTS = {
    "get", "post", "put", "patch", "delete", "request", "send", "recv",
    "urlopen", "fetch",
}

DB_HINTS = {
    "execute", "executemany", "commit", "rollback", "insert", "update", "delete",
    "find", "find_one", "save", "query", "upsert",
}


def _classify_function_type(fn: FunctionNode) -> str:
    """
    Restrict type to: controller | service | utility | helper | unknown.
    """
    name = fn.name.lower()
    source = fn.source.lower()

    if any(tok in name for tok in ["controller", "route", "endpoint", "handler"]):
        return "controller"
    if any(tok in name for tok in ["service", "manager", "usecase"]):
        return "service"
    if any(tok in name for tok in ["helper", "util", "format", "parse"]):
        return "helper"

    # Common wrappers for IO or persistence orchestration.
    if any(tok in source for tok in ["with open(", "pickle.", "json.", "faiss", "networkx"]):
        return "utility"

    if fn.class_name and fn.name in {"__init__", "save", "load", "stats"}:
        return "utility"

    return "unknown"


def _extract_tags(fn: FunctionNode) -> List[str]:
    tags = []
    source = fn.source.lower()
    imports = [imp.lower() for imp in fn.imports]

    if any(imp.startswith(("os", "pathlib", "pickle", "json")) for imp in imports) or any(
        hint in source for hint in ["open(", "read", "write", "pickle", "json", "path"]
    ):
        tags.append("file_io")

    if any(imp.startswith(("requests", "http", "urllib", "socket", "aiohttp")) for imp in imports):
        tags.append("network")

    if any(imp.startswith(("sql", "sqlite", "psycopg", "mongo", "redis", "orm", "sqlalchemy")) for imp in imports):
        tags.append("database")

    if any(imp.startswith(("networkx", "igraph")) for imp in imports):
        tags.append("graph")

    if any(imp.startswith(("faiss", "sentence_transformers", "sklearn")) for imp in imports):
        tags.append("embedding")

    if "auth" in source or "token" in source or "jwt" in source:
        tags.append("authentication")

    if fn.calls:
        tags.append("function_calls")

    if fn.class_name:
        tags.append("class_method")

    return list(dict.fromkeys(tags))


def _extract_side_effects(fn: FunctionNode) -> List[str]:
    effects = []
    source = fn.source.lower()
    imports = [imp.lower() for imp in fn.imports]
    calls = [c.lower() for c in fn.calls]

    if "print(" in source or "logging." in source:
        effects.append("stdout_logging")

    if any(h in source for h in ["open(", "write", "dump(", "save("]) or any(c in FILE_IO_HINTS for c in calls):
        effects.append("writes_file")

    if any(h in source for h in ["open(", "read", "load("]) or "pickle.load" in source:
        effects.append("reads_file")

    if any(imp.startswith(("requests", "http", "urllib", "socket", "aiohttp")) for imp in imports) or any(
        c in NETWORK_HINTS for c in calls
    ):
        effects.append("network_call")

    if any(imp.startswith(("sql", "sqlite", "psycopg", "mongo", "redis", "orm", "sqlalchemy")) for imp in imports) or any(
        c in DB_HINTS for c in calls
    ):
        effects.append("db_write")

    if any(tok in source for tok in ["self.", "append(", "update(", "add(", "setdefault("]):
        effects.append("mutates_internal_state")

    return list(dict.fromkeys(effects))


def _summarize_function(fn: FunctionNode, function_type: str, tags: List[str]) -> str:
    if fn.docstring:
        text = " ".join(fn.docstring.split())
        return text[:220]

    role = function_type if function_type != "unknown" else "function"
    scope = f" in class {fn.class_name}" if fn.class_name else ""
    calls_text = f"; invokes {', '.join(fn.calls[:3])}" if fn.calls else ""
    tags_text = f"; concerns: {', '.join(tags[:3])}" if tags else ""
    return f"{fn.name} is a {role}{scope}{calls_text}{tags_text}."


def build_function_enrichment(fn: FunctionNode) -> Dict:
    """
    Build strict enrichment schema expected by downstream code graph indexing.
    """
    function_type = _classify_function_type(fn)
    tags = _extract_tags(fn)

    return {
        "calls": list(dict.fromkeys(fn.calls)),
        "external_dependencies": list(dict.fromkeys(fn.imports)),
        "function_type": function_type,
        "tags": tags,
        "summary": _summarize_function(fn, function_type, tags),
        "side_effects": _extract_side_effects(fn),
    }

def _build_chunk_text(fn: FunctionNode, callers: List[str]) -> str:
    """
    Build an enriched text representation of a function for embedding.
    Order matters — put the most semantically dense content first.
    """
    lines = []

    # 1. Location context
    lines.append(f"File: {fn.file_path}")

    # 2. Class context (FIX 2)
    if fn.class_name:
        lines.append(f"Class: {fn.class_name}")
        if fn.class_docstring:
            lines.append(f"Class description: {fn.class_docstring}")
        if fn.class_attributes:
            lines.append(f"Class attributes: {', '.join(fn.class_attributes[:8])}")

    # 3. Function identity
    lines.append(f"Function: {fn.name}")

    # 4. Type hints (FIX 3)
    if fn.type_hints:
        hints_str = ", ".join(
            f"{k}: {v}" for k, v in fn.type_hints.items()
        )
        lines.append(f"Signature types: {hints_str}")

    # 5. Docstring first — semantic intent (FIX 1)
    if fn.docstring:
        lines.append(f"Description: {fn.docstring}")

    # 6. Caller context — why is this function called? (FIX 4)
    if callers:
        lines.append(f"Called by: {', '.join(callers[:5])}")

    # 7. What it calls
    if fn.calls:
        lines.append(f"Calls: {', '.join(fn.calls[:10])}")

    # 8. Actual source last (mechanics after intent)
    lines.append("")
    lines.append(fn.source)

    return "\n".join(lines)


def _is_markdown_file(path: str) -> bool:
    return path.lower().endswith(".md")


def _split_markdown_sections(source: str) -> List[Dict]:
    lines = source.splitlines()
    if not lines:
        return []

    heading_idxs = [idx for idx, line in enumerate(lines) if line.lstrip().startswith("#")]
    sections: List[Dict] = []

    if not heading_idxs:
        text = source.strip()
        if text:
            sections.append({
                "title": "Document",
                "start_line": 1,
                "end_line": len(lines),
                "content": text,
            })
        return sections

    for i, start_idx in enumerate(heading_idxs):
        end_idx = heading_idxs[i + 1] - 1 if i + 1 < len(heading_idxs) else len(lines) - 1
        heading = lines[start_idx].lstrip("#").strip() or "Section"
        body = "\n".join(lines[start_idx:end_idx + 1]).strip()
        if not body:
            continue
        sections.append({
            "title": heading,
            "start_line": start_idx + 1,
            "end_line": end_idx + 1,
            "content": body,
        })

    return sections


def _build_doc_chunks(fi: FileInfo) -> List[Dict]:
    source = (fi.raw_source or "").strip()
    if not source:
        return []

    sections = _split_markdown_sections(source)
    if not sections:
        return []

    module_name = derive_module_name(fi.file_path)
    chunks: List[Dict] = []
    for section in sections:
        title = section["title"]
        start_line = int(section["start_line"])
        end_line = int(section["end_line"])
        content = section["content"]

        chunk_text = (
            f"File: {fi.file_path}\n"
            f"Section: {title}\n\n"
            f"{content}"
        )

        chunk_id = make_chunk_id(
            fi.file_path,
            start_line,
            end_line,
            content,
            function_name=f"doc.{title.lower().replace(' ', '_')}",
            class_name=None,
        )

        chunks.append({
            "id": chunk_id,
            "chunk_id": chunk_id,
            "node_id": chunk_id,
            "text": chunk_text,
            "file_path": fi.file_path,
            "function_name": title,
            "func_name": title,
            "start_line": start_line,
            "end_line": end_line,
            "class_name": None,
            "module_name": module_name,
            "chunk_type": "doc",
            "calls": [],
            "callers": [],
            "docstring": "",
            "type_hints": {},
            "external_dependencies": [],
            "function_type": "doc",
            "tags": ["documentation", "markdown"],
            "summary": f"Documentation section '{title}' in {fi.file_path}.",
            "side_effects": [],
            "content_role": "documentation",
            "enrichment": {
                "calls": [],
                "external_dependencies": [],
                "function_type": "doc",
                "tags": ["documentation", "markdown"],
                "summary": f"Documentation section '{title}' in {fi.file_path}.",
                "side_effects": [],
            },
            "node_type": "doc",
        })

    return chunks


def chunk_functions(file_infos: List[FileInfo]) -> List[Dict]:
    """
    Build caller index first (needs full pass),
    then construct enriched chunks for every function.
    """
    # Build caller index: func_name -> [caller_names]
    # This gives each function the "who calls me" context (FIX 4)
    caller_index: Dict[str, List[str]] = {}
    for fi in file_infos:
        for fn in fi.functions:
            for callee in fn.calls:
                caller_index.setdefault(callee, []).append(fn.name)

    chunks = []
    for fi in file_infos:
        if _is_markdown_file(fi.file_path):
            chunks.extend(_build_doc_chunks(fi))
            continue

        for fn in fi.functions:
            callers = caller_index.get(fn.name, [])
            # Deduplicate callers
            callers = list(dict.fromkeys(callers))

            text = _build_chunk_text(fn, callers)
            enrichment = build_function_enrichment(fn)

            chunk_id = make_chunk_id(
                fn.file_path,
                fn.start_line,
                fn.end_line,
                fn.source,
                function_name=fn.name,
                class_name=fn.class_name,
            )
            module_name = derive_module_name(fn.file_path)
            chunk_type = derive_chunk_type(fn.name, fn.class_name)

            chunks.append({
                "id":          chunk_id,
                "chunk_id":    chunk_id,
                "node_id":     chunk_id,
                "text":        text,
                "file_path":   fn.file_path,
                "function_name": fn.name,
                "func_name":   fn.name,
                "start_line":  fn.start_line,
                "end_line":    fn.end_line,
                "class_name":  fn.class_name,
                "module_name": module_name,
                "chunk_type":  chunk_type,
                "calls":       fn.calls,
                "callers":     callers,
                "docstring":   fn.docstring,
                "type_hints":  fn.type_hints,
                "external_dependencies": enrichment["external_dependencies"],
                "function_type": enrichment["function_type"],
                "tags": enrichment["tags"],
                "summary": enrichment["summary"],
                "side_effects": enrichment["side_effects"],
                "content_role": "code",
                "enrichment": enrichment,
            })

    print(f"[chunker] Created {len(chunks)} enriched chunks")
    return chunks
