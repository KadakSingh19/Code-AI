"""
Export a readable report from TraceMind GraphStore output.

Examples:
    python scripts/reports/export_graph_report.py
    python scripts/reports/export_graph_report.py --cache ./cache --out ./cache/graph_report
    python scripts/reports/export_graph_report.py --graph-path ./cache/graph/graph.pkl --limit 300

Outputs:
- <out>.txt  : plain-text report
- <out>.html : HTML report (easy to open in browser and print to PDF)
"""

from __future__ import annotations

import argparse
import html
import pickle
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any


def load_graph(graph_path: Path):
    if not graph_path.exists():
        raise FileNotFoundError(f"Graph file not found: {graph_path}")

    with graph_path.open("rb") as f:
        graph = pickle.load(f)

    if not hasattr(graph, "nodes") or not hasattr(graph, "edges"):
        raise TypeError("Loaded object is not a NetworkX-like graph")

    return graph


def format_dict(d: dict[str, Any]) -> str:
    if not d:
        return "{}"
    items = [f"{k}={repr(v)}" for k, v in sorted(d.items(), key=lambda x: str(x[0]))]
    return "{" + ", ".join(items) + "}"


def build_report_lines(graph, graph_path: Path, limit: int) -> list[str]:
    lines: list[str] = []

    nodes = list(graph.nodes(data=True))
    edges = list(graph.edges(data=True))

    node_type_counts = Counter(attrs.get("node_type", "unknown") for _, attrs in nodes)
    edge_type_counts = Counter(attrs.get("edge_type", "unknown") for _, _, attrs in edges)

    lines.append("TraceMind Graph Report")
    lines.append("=" * 80)
    lines.append(f"Generated at : {datetime.now().isoformat(timespec='seconds')}")
    lines.append(f"Graph source : {graph_path}")
    lines.append(f"Total nodes  : {graph.number_of_nodes()}")
    lines.append(f"Total edges  : {graph.number_of_edges()}")
    lines.append("")

    lines.append("Node Types")
    lines.append("-" * 80)
    for name, count in sorted(node_type_counts.items(), key=lambda x: (-x[1], str(x[0]))):
        lines.append(f"{name}: {count}")
    lines.append("")

    lines.append("Edge Types")
    lines.append("-" * 80)
    for name, count in sorted(edge_type_counts.items(), key=lambda x: (-x[1], str(x[0]))):
        lines.append(f"{name}: {count}")
    lines.append("")

    lines.append(f"Nodes (showing up to {limit})")
    lines.append("-" * 80)
    for i, (node_id, attrs) in enumerate(nodes[:limit], start=1):
        lines.append(f"{i}. {node_id}  {format_dict(attrs)}")
    if len(nodes) > limit:
        lines.append(f"... truncated {len(nodes) - limit} more nodes")
    lines.append("")

    lines.append(f"Edges (showing up to {limit})")
    lines.append("-" * 80)
    for i, (src, dst, attrs) in enumerate(edges[:limit], start=1):
        lines.append(f"{i}. {src} -> {dst}  {format_dict(attrs)}")
    if len(edges) > limit:
        lines.append(f"... truncated {len(edges) - limit} more edges")

    return lines


def write_html_report(text_report: str, html_path: Path) -> None:
    escaped = html.escape(text_report)
    html_content = f"""<!doctype html>
<html lang=\"en\">
<head>
  <meta charset=\"utf-8\" />
  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\" />
  <title>TraceMind Graph Report</title>
  <style>
    body {{
      margin: 0;
      padding: 24px;
      background: #f8fafc;
      color: #0f172a;
      font-family: Consolas, 'Courier New', monospace;
    }}
    .card {{
      max-width: 1200px;
      margin: 0 auto;
      background: #ffffff;
      border: 1px solid #e2e8f0;
      border-radius: 12px;
      padding: 20px;
      box-shadow: 0 6px 20px rgba(15, 23, 42, 0.08);
    }}
    h1 {{
      font-size: 20px;
      margin: 0 0 16px 0;
    }}
    pre {{
      white-space: pre-wrap;
      word-wrap: break-word;
      line-height: 1.45;
      font-size: 13px;
      margin: 0;
    }}
    .hint {{
      margin-top: 12px;
      font-size: 12px;
      color: #334155;
    }}
  </style>
</head>
<body>
  <div class=\"card\">
    <h1>TraceMind Graph Report</h1>
    <pre>{escaped}</pre>
    <div class=\"hint\">Open in browser and use Print (Ctrl+P) to save as PDF.</div>
  </div>
</body>
</html>
"""
    html_path.write_text(html_content, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Export readable report from TraceMind graph.pkl")
    parser.add_argument("--cache", default="./cache", help="Cache directory used by main.py")
    parser.add_argument(
        "--graph-path",
        default=None,
        help="Direct path to graph.pkl (overrides --cache)",
    )
    parser.add_argument(
        "--out",
        default="./cache/graph/graph_report",
        help="Output path prefix without extension",
    )
    parser.add_argument("--limit", type=int, default=200, help="Max nodes/edges listed in report")
    args = parser.parse_args()

    graph_path = Path(args.graph_path) if args.graph_path else Path(args.cache) / "graph" / "graph.pkl"
    out_prefix = Path(args.out)

    graph = load_graph(graph_path)
    lines = build_report_lines(graph, graph_path, max(1, args.limit))
    report_text = "\n".join(lines) + "\n"

    out_prefix.parent.mkdir(parents=True, exist_ok=True)
    txt_path = out_prefix.with_suffix(".txt")
    html_path = out_prefix.with_suffix(".html")

    txt_path.write_text(report_text, encoding="utf-8")
    write_html_report(report_text, html_path)

    print("[export_graph_report] Report generated")
    print(f"  TXT : {txt_path}")
    print(f"  HTML: {html_path}")
    print("  Tip : Open HTML in browser, press Ctrl+P, Save as PDF")


if __name__ == "__main__":
    main()
