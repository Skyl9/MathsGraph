#!/usr/bin/env python3
"""Cartographe AST Python 100 % stdlib (symboles, imports, cycles et hotspots).

Commandes :
    py_graph.py symbols <cible>
    py_graph.py imports <dossier>
    py_graph.py hotspots <dossier> [--min-lines 60] [--top 20]
"""

from __future__ import annotations

import argparse
import ast
import sys
from collections import defaultdict
from pathlib import Path

IGNORED_DIRS = {".git", ".venv", "venv", "__pycache__", "node_modules", "target", "build", "dist", ".pytest_cache"}


def iter_py_files(target: Path) -> list[Path]:
    if target.is_file() and target.suffix == ".py":
        return [target]
    files: list[Path] = []
    for p in sorted(target.rglob("*.py")):
        if any(part in IGNORED_DIRS for part in p.parts):
            continue
        files.append(p)
    return files


def module_name_for(root: Path, file_path: Path) -> str:
    rel = file_path.relative_to(root).with_suffix("")
    parts = list(rel.parts)
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts) or file_path.stem


def cmd_symbols(target: Path) -> str:
    root = target if target.is_dir() else target.parent
    out: list[str] = []
    for path in iter_py_files(target):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except (SyntaxError, UnicodeDecodeError, OSError) as exc:
            out.append(f"⚠️ {path.relative_to(root)} : erreur parse ({exc})")
            continue
        rel = path.relative_to(root)
        items: list[str] = []
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
                methods = [
                    n.name
                    for n in node.body
                    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and not n.name.startswith("_")
                ]
                span = (node.end_lineno or node.lineno) - node.lineno + 1
                m_str = f" ({', '.join(methods[:8])}{'…' if len(methods) > 8 else ''})" if methods else ""
                items.append(f"  class {node.name} [L{node.lineno}, {span}L]{m_str}")
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_"):
                span = (node.end_lineno or node.lineno) - node.lineno + 1
                prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
                items.append(f"  {prefix} {node.name} [L{node.lineno}, {span}L]")
        if items:
            out.append(f"{rel}:")
            out.extend(items)
    return "\n".join(out) or "Aucun symbole public trouvé."


def find_import_cycles(graph: dict[str, set[str]]) -> list[list[str]]:
    visited: set[str] = set()
    in_stack: set[str] = set()
    stack: list[str] = []
    cycles: list[list[str]] = []
    seen_canonical: set[tuple[str, ...]] = set()

    def dfs(node: str) -> None:
        visited.add(node)
        in_stack.add(node)
        stack.append(node)
        for nxt in sorted(graph.get(node, set())):
            if nxt not in graph:
                continue
            if nxt in in_stack:
                idx = stack.index(nxt)
                cyc = stack[idx:] + [nxt]
                key = tuple(sorted(set(cyc)))
                if key not in seen_canonical:
                    seen_canonical.add(key)
                    cycles.append(cyc)
            elif nxt not in visited:
                dfs(nxt)
        stack.pop()
        in_stack.remove(node)

    for n in sorted(graph.keys()):
        if n not in visited:
            dfs(n)
    return cycles


def build_internal_import_graph(root: Path) -> dict[str, set[str]]:
    files = iter_py_files(root)
    mod_map = {module_name_for(root, p): p for p in files}
    short_map: dict[str, str] = {}
    for mod in mod_map:
        short_map[mod.split(".")[-1]] = mod
    graph: dict[str, set[str]] = {mod: set() for mod in mod_map}

    for mod, path in mod_map.items():
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except (SyntaxError, UnicodeDecodeError, OSError):
            continue
        pkg_parts = mod.split(".")[:-1]
        for node in ast.walk(tree):
            candidates: list[str] = []
            if isinstance(node, ast.Import):
                candidates.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                if node.level > 0:
                    base = pkg_parts[: max(0, len(pkg_parts) - (node.level - 1))]
                    if node.module:
                        candidates.append(".".join(base + [node.module]))
                    else:
                        for alias in node.names:
                            candidates.append(".".join(base + [alias.name]))
                elif node.module:
                    candidates.append(node.module)
            for cand in candidates:
                if cand in mod_map and cand != mod:
                    graph[mod].add(cand)
                else:
                    # Match prefix or direct sibling module name
                    parts = cand.split(".")
                    for i in range(len(parts), 0, -1):
                        sub = ".".join(parts[:i])
                        if sub in mod_map and sub != mod:
                            graph[mod].add(sub)
                            break
    return graph


def cmd_imports(root: Path) -> tuple[bool, str]:
    graph = build_internal_import_graph(root)
    cycles = find_import_cycles(graph)
    in_degree: dict[str, int] = defaultdict(int)
    for src, targets in graph.items():
        for t in targets:
            in_degree[t] += 1

    lines = [f"=== Graphe d'imports internes ({len(graph)} modules) ==="]
    top_imported = sorted(in_degree.items(), key=lambda kv: (-kv[1], kv[0]))[:10]
    if top_imported:
        lines.append("Modules les plus importés :")
        for mod, deg in top_imported:
            lines.append(f"  - {mod} ({deg} importeur(s))")
    if cycles:
        lines.append(f"⚠️ Cycles d'imports détectés ({len(cycles)}) :")
        for cyc in cycles:
            lines.append("  - " + " -> ".join(cyc))
    else:
        lines.append("✅ Aucun cycle d'import détecté.")
    return (len(cycles) == 0), "\n".join(lines)


def cmd_hotspots(root: Path, min_lines: int = 60, top: int = 20) -> str:
    entries: list[tuple[int, str, str, int]] = []
    for path in iter_py_files(root):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except (SyntaxError, UnicodeDecodeError, OSError):
            continue
        rel = str(path.relative_to(root))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                span = (node.end_lineno or node.lineno) - node.lineno + 1
                if span >= min_lines:
                    entries.append((span, rel, node.name, node.lineno))
    entries.sort(key=lambda x: (-x[0], x[1], x[3]))
    if not entries:
        return f"✅ Aucune fonction >= {min_lines} lignes dans {root}."
    lines = [f"=== Hotspots (>= {min_lines} lignes, top {min(top, len(entries))}/{len(entries)}) ==="]
    for span, rel, name, lineno in entries[:top]:
        lines.append(f"  {span:4d}L | {rel}:L{lineno} | {name}()")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cartographe AST Python (stdlib pur).")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_sym = sub.add_parser("symbols", help="Liste les classes et fonctions publiques.")
    p_sym.add_argument("target", type=Path)

    p_imp = sub.add_parser("imports", help="Graphe d'imports internes et détection de cycles.")
    p_imp.add_argument("root", type=Path)

    p_hot = sub.add_parser("hotspots", help="Fonctions les plus longues.")
    p_hot.add_argument("root", type=Path)
    p_hot.add_argument("--min-lines", type=int, default=60)
    p_hot.add_argument("--top", type=int, default=20)

    args = parser.parse_args(argv)
    if args.cmd == "symbols":
        sys.stdout.write(cmd_symbols(args.target) + "\n")
        return 0
    if args.cmd == "imports":
        ok, out = cmd_imports(args.root)
        sys.stdout.write(out + "\n")
        return 0 if ok else 1
    if args.cmd == "hotspots":
        sys.stdout.write(cmd_hotspots(args.root, min_lines=args.min_lines, top=args.top) + "\n")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
