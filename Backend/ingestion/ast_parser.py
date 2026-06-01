import ast
import os
import re
from dataclasses import dataclass, field
from typing import List, Optional, Set, Tuple

try:
    from tree_sitter_languages import get_parser as ts_get_parser
except Exception:
    ts_get_parser = None

@dataclass
class FunctionNode:
    name: str
    file_path: str
    start_line: int
    end_line: int
    source: str
    docstring: str                                       # FIX 1: explicit docstring
    calls: List[str] = field(default_factory=list)
    imports: List[str] = field(default_factory=list)
    class_name: Optional[str] = None
    class_docstring: Optional[str] = None               # FIX 2: class context
    class_attributes: List[str] = field(default_factory=list)
    type_hints: dict = field(default_factory=dict)      # FIX 3: type annotations

@dataclass
class FileInfo:
    file_path: str
    imports: List[str] = field(default_factory=list)
    functions: List[FunctionNode] = field(default_factory=list)
    is_test_file: bool = False                          # FIX 4: test file flag
    raw_source: str = ""
    file_kind: str = "source"


LANGUAGE_BY_EXTENSION = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "tsx",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".java": "java",
    ".go": "go",
    ".rs": "rust",
    ".php": "php",
    ".rb": "ruby",
    ".c": "c",
    ".h": "c",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".cxx": "cpp",
    ".hpp": "cpp",
    ".hh": "cpp",
    ".hxx": "cpp",
    ".cs": "csharp",
    ".kt": "kotlin",
    ".kts": "kotlin",
    ".swift": "swift",
    ".scala": "scala",
}

TREE_SITTER_LANGUAGE_ALIASES = {
    "javascript": ["javascript"],
    "tsx": ["tsx", "typescript", "javascript"],
    "typescript": ["typescript", "tsx"],
    "java": ["java"],
    "go": ["go"],
    "rust": ["rust"],
    "php": ["php"],
    "ruby": ["ruby"],
    "c": ["c"],
    "cpp": ["cpp"],
    "csharp": ["c_sharp", "csharp"],
    "kotlin": ["kotlin"],
    "swift": ["swift"],
    "scala": ["scala"],
}

GENERIC_CALL_BLACKLIST = {
    "if", "for", "while", "switch", "catch", "return", "sizeof", "new",
    "typeof", "await", "throw", "case", "else", "super", "this",
}

GENERIC_FUNCTION_PATTERNS = [
    re.compile(r"^\s*(?:export\s+)?(?:async\s+)?function\s+(?P<name>[A-Za-z_][A-Za-z0-9_]*)\s*\("),
    re.compile(r"^\s*(?:const|let|var)\s+(?P<name>[A-Za-z_][A-Za-z0-9_]*)\s*=\s*(?:async\s*)?\([^)]*\)\s*=>"),
    re.compile(r"^\s*func\s+(?:\([^)]*\)\s*)?(?P<name>[A-Za-z_][A-Za-z0-9_]*)\s*\("),
    re.compile(r"^\s*fn\s+(?P<name>[A-Za-z_][A-Za-z0-9_]*)\s*\("),
    re.compile(r"^\s*def\s+(?P<name>[A-Za-z_][A-Za-z0-9_!?=]*)\b"),
    re.compile(r"^\s*(?:public|private|protected|internal|static|final|virtual|inline|extern|unsafe|async|override|sealed|partial|abstract|synchronized|native|open|suspend|constexpr|friend|mut|pub|virtual\s+)*\s*[A-Za-z_][A-Za-z0-9_<>,:\[\]\*&\s]*\s+(?P<name>[A-Za-z_][A-Za-z0-9_]*)\s*\([^;]*\)\s*(?:\{|$)"),
]

GENERIC_CLASS_PATTERNS = [
    re.compile(r"^\s*(?:export\s+)?class\s+(?P<name>[A-Za-z_][A-Za-z0-9_]*)\b"),
    re.compile(r"^\s*(?:public|private|protected|internal|abstract|final|sealed\s+)*\s*class\s+(?P<name>[A-Za-z_][A-Za-z0-9_]*)\b"),
    re.compile(r"^\s*struct\s+(?P<name>[A-Za-z_][A-Za-z0-9_]*)\b"),
]

GENERIC_IMPORT_PATTERNS = [
    re.compile(r"^\s*import\s+([A-Za-z0-9_./@-]+)"),
    re.compile(r"^\s*from\s+([A-Za-z0-9_./@-]+)\s+import\b"),
    re.compile(r"^\s*#?include\s+[<\"]([^>\"]+)[>\"]"),
    re.compile(r"^\s*using\s+([A-Za-z0-9_.:]+)\s*;"),
    re.compile(r"\brequire\s*\(\s*[\"']([^\"']+)[\"']\s*\)"),
]

TREE_SITTER_FUNCTION_TYPES = {
    "function_definition",
    "function_declaration",
    "function_item",
    "method_definition",
    "method_declaration",
    "constructor_declaration",
    "function_expression",
    "arrow_function",
    "generator_function_declaration",
    "local_function_statement",
    "anonymous_function_creation_expression",
}

TREE_SITTER_CLASS_TYPES = {
    "class_declaration",
    "class_definition",
    "class_specifier",
    "struct_specifier",
    "struct_item",
    "interface_declaration",
    "trait_item",
}

TREE_SITTER_IMPORT_TYPE_HINTS = {
    "import_statement",
    "import_declaration",
    "import_from_statement",
    "using_declaration",
    "use_declaration",
    "include_directive",
    "preproc_include",
    "namespace_use_declaration",
}

IDENTIFIER_NODE_TYPES = {
    "identifier",
    "property_identifier",
    "field_identifier",
    "type_identifier",
    "name",
    "constant",
}

_TREE_SITTER_PARSER_CACHE = {}


def _dedupe(values: List[str]) -> List[str]:
    return list(dict.fromkeys(values))


def _get_tree_sitter_parser(language: str):
    if ts_get_parser is None:
        return None

    aliases = TREE_SITTER_LANGUAGE_ALIASES.get(language, [language])
    for alias in aliases:
        parser = _TREE_SITTER_PARSER_CACHE.get(alias)
        if parser is not None:
            return parser
        try:
            parser = ts_get_parser(alias)
            _TREE_SITTER_PARSER_CACHE[alias] = parser
            return parser
        except Exception:
            continue
    return None

def _is_test_file(file_path: str) -> bool:
    parts = file_path.replace("\\", "/").split("/")
    fname = parts[-1]
    return (
        fname.startswith("test_")
        or fname.endswith("_test.py")
        or fname.endswith(".test.js")
        or fname.endswith(".test.ts")
        or fname.endswith(".spec.js")
        or fname.endswith(".spec.ts")
        or "tests" in parts
        or "__tests__" in parts
        or "spec" in parts
        or "test" in parts
    )

def _extract_calls(node: ast.AST) -> List[str]:
    return _extract_calls_with_context(node, class_name=None, self_attr_types=None)


def _attribute_chain(expr: ast.AST) -> Optional[str]:
    if isinstance(expr, ast.Name):
        return expr.id
    if isinstance(expr, ast.Attribute):
        left = _attribute_chain(expr.value)
        if not left:
            return None
        return f"{left}.{expr.attr}"
    return None


def _infer_constructor_name(expr: ast.AST) -> Optional[str]:
    if not isinstance(expr, ast.Call):
        return None

    if isinstance(expr.func, ast.Name):
        return expr.func.id

    if isinstance(expr.func, ast.Attribute):
        chain = _attribute_chain(expr.func)
        if not chain:
            return None
        return chain.split(".")[-1]

    return None


def _extract_local_var_types(node: ast.AST) -> dict:
    """Best-effort map of local variable -> instantiated class name."""
    local_types = {}

    for child in ast.walk(node):
        if isinstance(child, ast.Assign):
            ctor = _infer_constructor_name(child.value)
            if not ctor:
                continue
            for target in child.targets:
                if isinstance(target, ast.Name):
                    local_types[target.id] = ctor
        elif isinstance(child, ast.AnnAssign):
            ctor = _infer_constructor_name(child.value) if child.value is not None else None
            if ctor and isinstance(child.target, ast.Name):
                local_types[child.target.id] = ctor

    return local_types


def _extract_calls_with_context(
    node: ast.AST,
    class_name: Optional[str],
    self_attr_types: Optional[dict],
) -> List[str]:
    calls: List[str] = []
    local_var_types = _extract_local_var_types(node)
    self_attr_types = self_attr_types or {}

    for child in ast.walk(node):
        if not isinstance(child, ast.Call):
            continue

        if isinstance(child.func, ast.Name):
            calls.append(child.func.id)
            continue

        if not isinstance(child.func, ast.Attribute):
            continue

        chain = _attribute_chain(child.func)
        if not chain:
            calls.append(child.func.attr)
            continue

        calls.append(chain)
        parts = chain.split(".")
        if len(parts) < 2:
            continue

        root = parts[0]
        method = parts[-1]

        if root in ("self", "cls") and len(parts) == 2 and class_name:
            calls.append(f"{class_name}.{method}")

        if root == "self" and len(parts) >= 3:
            attr_name = parts[1]
            attr_type = self_attr_types.get(attr_name)
            if attr_type:
                calls.append(f"{attr_type}.{method}")

        if root in local_var_types:
            calls.append(f"{local_var_types[root]}.{method}")

    return _dedupe(calls)

def _extract_imports(tree: ast.Module) -> List[str]:
    imports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imports.append(node.module)
    return _dedupe(imports)

def _extract_type_hints(node: ast.FunctionDef) -> dict:
    """Extract argument types and return type from function signature."""
    hints = {}
    for arg in node.args.args:
        if arg.annotation:
            try:
                hints[arg.arg] = ast.unparse(arg.annotation)
            except Exception:
                pass
    if node.returns:
        try:
            hints["return"] = ast.unparse(node.returns)
        except Exception:
            pass
    return hints

def _extract_class_info(tree: ast.Module):
    """
    Build a map of: function_lineno -> (class_name, class_docstring, class_attributes)
    so we can annotate each method with its class context.
    """
    class_map = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            cls_doc = ast.get_docstring(node) or ""
            # Extract class-level attribute names from __init__ assignments
            attrs = []
            attr_types = {}
            for item in ast.walk(node):
                if isinstance(item, ast.Assign):
                    for t in item.targets:
                        if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id == "self":
                            attrs.append(t.attr)
                            ctor = _infer_constructor_name(item.value)
                            if ctor:
                                attr_types[t.attr] = ctor
            for child in ast.walk(node):
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    class_map[child.lineno] = (node.name, cls_doc, _dedupe(attrs), dict(attr_types))
    return class_map


def _extract_generic_imports(source: str) -> List[str]:
    imports: List[str] = []
    for line in source.splitlines():
        s = line.strip()
        if not s:
            continue
        for pattern in GENERIC_IMPORT_PATTERNS:
            match = pattern.search(s)
            if match:
                imports.append(match.group(1))
                break
    return _dedupe(imports)


def _extract_modules_from_import_text(import_text: str) -> List[str]:
    imports: List[str] = []
    for line in import_text.splitlines():
        s = line.strip()
        if not s:
            continue
        for pattern in GENERIC_IMPORT_PATTERNS:
            match = pattern.search(s)
            if match:
                imports.append(match.group(1))
                break
    return imports


def _extract_leading_comment(lines: List[str], start_line: int) -> str:
    idx = start_line - 2
    if idx < 0:
        return ""

    comments: List[str] = []
    in_block = False
    while idx >= 0:
        raw = lines[idx]
        stripped = raw.strip()

        if not stripped and not comments:
            idx -= 1
            continue

        if stripped.startswith("//") or stripped.startswith("#"):
            comments.append(stripped.lstrip("/# "))
            idx -= 1
            continue

        if stripped.endswith("*/") or in_block:
            in_block = True
            block_line = stripped.replace("*/", "").replace("/*", "").lstrip("*").strip()
            if block_line:
                comments.append(block_line)
            if "/*" in stripped:
                in_block = False
                idx -= 1
                break
            idx -= 1
            continue

        break

    comments.reverse()
    return "\n".join(comments).strip()


def _extract_triple_quote_block(lines: List[str], start_line: int) -> str:
    idx = start_line - 2
    if idx < 0:
        return ""

    while idx >= 0 and not lines[idx].strip():
        idx -= 1
    if idx < 0:
        return ""

    stripped = lines[idx].strip()
    quote = None
    if stripped.endswith('"""'):
        quote = '"""'
    elif stripped.endswith("'''"):
        quote = "'''"
    if quote is None:
        return ""

    block: List[str] = [stripped[:-3].strip()]
    idx -= 1
    while idx >= 0:
        line = lines[idx]
        if quote in line:
            before = line.split(quote, 1)[0].strip()
            if before:
                block.append(before)
            break
        block.append(line.strip())
        idx -= 1

    block.reverse()
    return "\n".join([b for b in block if b]).strip()


def _extract_generic_doc(lines: List[str], start_line: int) -> str:
    comment_doc = _extract_leading_comment(lines, start_line)
    if comment_doc:
        return comment_doc
    return _extract_triple_quote_block(lines, start_line)


def _find_brace_block_end(lines: List[str], start_line: int) -> int:
    brace_depth = 0
    started = False
    max_line = len(lines)

    for i in range(start_line - 1, max_line):
        line = lines[i]
        for ch in line:
            if ch == "{":
                brace_depth += 1
                started = True
            elif ch == "}":
                brace_depth -= 1
                if started and brace_depth <= 0:
                    return i + 1

        if not started and (";" in line or "=>" in line):
            return i + 1

    return min(max_line, start_line)


def _find_ruby_block_end(lines: List[str], start_line: int) -> int:
    depth = 0
    for i in range(start_line - 1, len(lines)):
        s = lines[i].strip()
        if re.match(r"^(def|class|module)\b", s):
            depth += 1
        elif s == "end":
            depth -= 1
            if depth <= 0:
                return i + 1
    return min(len(lines), start_line)


def _extract_generic_calls(func_source: str, function_name: str) -> List[str]:
    # Remove comments and string literals to reduce false positives from prose/JSX text.
    sanitized = re.sub(r"/\*.*?\*/", " ", func_source, flags=re.DOTALL)
    sanitized = re.sub(r"//.*?$", " ", sanitized, flags=re.MULTILINE)
    sanitized = re.sub(r"#.*?$", " ", sanitized, flags=re.MULTILINE)
    sanitized = re.sub(r"\"(?:\\.|[^\"\\])*\"", " ", sanitized)
    sanitized = re.sub(r"'(?:\\.|[^'\\])*'", " ", sanitized)
    sanitized = re.sub(r"`(?:\\.|[^`\\])*`", " ", sanitized)

    calls: List[str] = []
    for name in re.findall(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*\(", sanitized):
        if name == function_name:
            continue
        if name.lower() in GENERIC_CALL_BLACKLIST:
            continue
        calls.append(name)
    return _dedupe(calls)


def _iter_tree_nodes(root):
    stack = [root]
    while stack:
        node = stack.pop()
        yield node
        children = getattr(node, "children", None) or []
        for child in reversed(children):
            stack.append(child)


def _node_text(source_bytes: bytes, node) -> str:
    return source_bytes[node.start_byte:node.end_byte].decode("utf-8", "ignore")


def _node_line_span(node) -> Tuple[int, int]:
    start = node.start_point[0] + 1
    end = node.end_point[0] + 1
    if end < start:
        end = start
    return start, end


def _guess_name_from_header(header: str) -> Optional[str]:
    match = re.search(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*\(", header)
    if match:
        return match.group(1)
    return None


def _tree_sitter_node_name(node, source_bytes: bytes) -> Optional[str]:
    # Anonymous JS/TS lambdas should only be accepted when assigned to a named variable.
    if node.type in {"arrow_function", "function_expression"}:
        parent = getattr(node, "parent", None)
        while parent is not None:
            ptype = getattr(parent, "type", "")
            if ptype == "variable_declarator":
                var_name = parent.child_by_field_name("name")
                if var_name is not None:
                    text = _node_text(source_bytes, var_name).strip()
                    if text:
                        return text
                break
            if ptype in {"pair", "object_property", "property_assignment"}:
                key = parent.child_by_field_name("key")
                if key is not None:
                    text = _node_text(source_bytes, key).strip()
                    if text:
                        return text
                break
            if ptype in {"jsx_attribute", "call_expression", "argument_list", "return_statement"}:
                # In callback expressions we skip anonymous nodes to avoid junk function names.
                return None
            parent = getattr(parent, "parent", None)

    name_node = None
    try:
        name_node = node.child_by_field_name("name")
    except Exception:
        name_node = None

    if name_node is not None:
        text = _node_text(source_bytes, name_node).strip()
        if text:
            return text

    for child in getattr(node, "children", []) or []:
        if child.type in IDENTIFIER_NODE_TYPES:
            text = _node_text(source_bytes, child).strip()
            if text:
                return text

    node_src = _node_text(source_bytes, node)
    header = node_src.splitlines()[0] if node_src else ""
    return _guess_name_from_header(header)


def _parse_tree_sitter_file(
    source: str,
    rel_path: str,
    is_test: bool,
    extension: str,
) -> Optional[FileInfo]:
    language = LANGUAGE_BY_EXTENSION.get(extension)
    if not language:
        return None

    parser = _get_tree_sitter_parser(language)
    if parser is None:
        return None

    source_bytes = source.encode("utf-8", "ignore")
    try:
        tree = parser.parse(source_bytes)
    except Exception:
        return None

    lines = source.splitlines()
    imports: List[str] = []
    classes: List[Tuple[int, int, str, str]] = []

    for node in _iter_tree_nodes(tree.root_node):
        ntype = node.type

        if ntype in TREE_SITTER_CLASS_TYPES:
            class_name = _tree_sitter_node_name(node, source_bytes)
            if class_name:
                c_start, c_end = _node_line_span(node)
                class_doc = _extract_generic_doc(lines, c_start)
                classes.append((c_start, c_end, class_name, class_doc))

        if ntype in TREE_SITTER_IMPORT_TYPE_HINTS or "import" in ntype or "include" in ntype:
            imports.extend(_extract_modules_from_import_text(_node_text(source_bytes, node)))

    imports = _dedupe(imports)
    functions: List[FunctionNode] = []

    for node in _iter_tree_nodes(tree.root_node):
        ntype = node.type
        if ntype not in TREE_SITTER_FUNCTION_TYPES and "function" not in ntype and "method" not in ntype:
            continue

        fn_name = _tree_sitter_node_name(node, source_bytes)
        if not fn_name:
            continue
        if fn_name.lower() in GENERIC_CALL_BLACKLIST:
            continue

        start_line, end_line = _node_line_span(node)
        if start_line <= 0 or end_line < start_line:
            continue

        fn_source = "\n".join(lines[start_line - 1:end_line])
        docstring = _extract_generic_doc(lines, start_line)
        calls = _extract_generic_calls(fn_source, fn_name)
        class_name, class_doc = _find_enclosing_class(classes, start_line)

        functions.append(
            FunctionNode(
                name=fn_name,
                file_path=rel_path,
                start_line=start_line,
                end_line=end_line,
                source=fn_source,
                docstring=docstring,
                calls=calls,
                imports=imports,
                class_name=class_name,
                class_docstring=class_doc,
                class_attributes=[],
                type_hints={},
            )
        )

    if not functions and not imports:
        return None

    return FileInfo(file_path=rel_path, imports=imports, functions=functions, is_test_file=is_test)


def _extract_generic_classes(lines: List[str], language: str) -> List[Tuple[int, int, str, str]]:
    classes: List[Tuple[int, int, str, str]] = []
    for idx, line in enumerate(lines, start=1):
        for pattern in GENERIC_CLASS_PATTERNS:
            match = pattern.match(line)
            if not match:
                continue
            class_name = match.group("name")
            class_doc = _extract_leading_comment(lines, idx)
            if language == "ruby":
                end = _find_ruby_block_end(lines, idx)
            else:
                end = _find_brace_block_end(lines, idx)
            classes.append((idx, end, class_name, class_doc))
            break
    return classes


def _find_enclosing_class(classes: List[Tuple[int, int, str, str]], line_no: int) -> Tuple[Optional[str], Optional[str]]:
    for start, end, class_name, class_doc in classes:
        if start <= line_no <= end:
            return class_name, class_doc
    return None, None


def _parse_python_file(source: str, rel_path: str, is_test: bool, file_path: str) -> Optional[FileInfo]:
    try:
        tree = ast.parse(source, filename=file_path)
    except SyntaxError as e:
        print(f"[ast_parser] Syntax error in {file_path}: {e}")
        return None

    lines = source.splitlines()
    imports = _extract_imports(tree)
    class_map = _extract_class_info(tree)
    functions: List[FunctionNode] = []

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            start = node.lineno
            end = node.end_lineno if hasattr(node, "end_lineno") else start
            func_source = "\n".join(lines[start - 1 : end])

            docstring = ast.get_docstring(node) or ""
            class_name, class_docstring, class_attrs, self_attr_types = class_map.get(start, (None, None, [], {}))
            calls = _extract_calls_with_context(node, class_name=class_name, self_attr_types=self_attr_types)
            type_hints = _extract_type_hints(node)

            functions.append(
                FunctionNode(
                    name=node.name,
                    file_path=rel_path,
                    start_line=start,
                    end_line=end,
                    source=func_source,
                    docstring=docstring,
                    calls=calls,
                    imports=imports,
                    class_name=class_name,
                    class_docstring=class_docstring,
                    class_attributes=class_attrs,
                    type_hints=type_hints,
                )
            )

    return FileInfo(
        file_path=rel_path,
        imports=imports,
        functions=functions,
        is_test_file=is_test,
        raw_source=source,
        file_kind="source",
    )


def _parse_generic_file(source: str, rel_path: str, is_test: bool, extension: str) -> FileInfo:
    lines = source.splitlines()
    language = LANGUAGE_BY_EXTENSION.get(extension, "unknown")
    imports = _extract_generic_imports(source)
    classes = _extract_generic_classes(lines, language)
    functions: List[FunctionNode] = []

    for idx, line in enumerate(lines, start=1):
        fn_name: Optional[str] = None
        for pattern in GENERIC_FUNCTION_PATTERNS:
            match = pattern.match(line)
            if match:
                candidate = match.group("name")
                if candidate.lower() not in GENERIC_CALL_BLACKLIST:
                    fn_name = candidate
                    break
        if not fn_name:
            continue

        if language == "ruby":
            end_line = _find_ruby_block_end(lines, idx)
        else:
            end_line = _find_brace_block_end(lines, idx)

        func_source = "\n".join(lines[idx - 1 : end_line])
        docstring = _extract_leading_comment(lines, idx)
        calls = _extract_generic_calls(func_source, fn_name)
        class_name, class_doc = _find_enclosing_class(classes, idx)

        functions.append(
            FunctionNode(
                name=fn_name,
                file_path=rel_path,
                start_line=idx,
                end_line=end_line,
                source=func_source,
                docstring=docstring,
                calls=calls,
                imports=imports,
                class_name=class_name,
                class_docstring=class_doc,
                class_attributes=[],
                type_hints={},
            )
        )

    return FileInfo(
        file_path=rel_path,
        imports=imports,
        functions=functions,
        is_test_file=is_test,
        raw_source=source,
        file_kind="source",
    )


def _parse_markdown_file(source: str, rel_path: str, is_test: bool) -> FileInfo:
    return FileInfo(
        file_path=rel_path,
        imports=[],
        functions=[],
        is_test_file=is_test,
        raw_source=source,
        file_kind="doc",
    )

def parse_file(file_path: str, repo_root: str) -> Optional[FileInfo]:
    try:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            source = f.read()
    except Exception as e:
        print(f"[ast_parser] Could not read {file_path}: {e}")
        return None

    rel_path = os.path.relpath(file_path, repo_root)
    is_test = _is_test_file(rel_path)

    extension = os.path.splitext(file_path)[1].lower()
    if extension == ".md":
        return _parse_markdown_file(source, rel_path, is_test)

    if extension == ".py":
        parsed = _parse_python_file(source, rel_path, is_test, file_path)
        if parsed:
            return parsed
        # Fall back to generic parser for malformed Python files.

    # Use Tree-sitter for all supported non-Python languages.
    language = LANGUAGE_BY_EXTENSION.get(extension)
    parser_available = bool(language and _get_tree_sitter_parser(language))
    parsed = _parse_tree_sitter_file(source, rel_path, is_test, extension)
    if parsed:
        return parsed

    # Fallback to regex parser when Tree-sitter parser is unavailable.
    if language and not parser_available:
        print(
            f"[ast_parser] Tree-sitter unavailable for {rel_path} ({language}); "
            "using fallback parser"
        )
    return _parse_generic_file(source, rel_path, is_test, extension)


def parse_repo(file_paths: List[str], repo_root: str, include_tests: bool = False) -> List[FileInfo]:
    results = []
    skipped_tests = 0
    for fpath in file_paths:
        info = parse_file(fpath, repo_root)
        if info:
            if info.is_test_file and not include_tests:
                skipped_tests += 1
                continue
            results.append(info)

    total_funcs = sum(len(f.functions) for f in results)
    print(f"[ast_parser] Parsed {len(results)} files -> {total_funcs} functions "
          f"(skipped {skipped_tests} test files)")
    return results
