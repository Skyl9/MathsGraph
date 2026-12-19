#!/usr/bin/env python3
"""Analyseur AST 100 % offline du graphe de migrations Alembic (stdlib uniquement).

Vérifie l'unicité de la tête (head), les parents manquants, les cycles,
les downgrades vides et les opérations destructrices (DROP, NOT NULL sans default)
sans avoir besoin d'une base PostgreSQL active.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

DESTRUCTIVE_OP_CALLS = {
    "drop_table": "Suppression de table (perte de données irréversible)",
    "drop_column": "Suppression de colonne (perte de données)",
    "drop_constraint": "Suppression de contrainte",
    "drop_index": "Suppression d'index",
}
DESTRUCTIVE_SQL_RE = re.compile(r"\b(DROP\s+TABLE|DROP\s+COLUMN|TRUNCATE\b|DELETE\s+FROM)\b", re.IGNORECASE)


@dataclass
class MigrationInfo:
    file: str
    revision: str
    down_revisions: list[str]
    has_downgrade_body: bool
    risks: list[str] = field(default_factory=list)


def _const_str(node: ast.AST | None) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _parse_down_revision(node: ast.AST | None) -> list[str]:
    if node is None:
        return []
    if isinstance(node, ast.Constant):
        if node.value is None:
            return []
        if isinstance(node.value, str):
            return [node.value]
    if isinstance(node, (ast.Tuple, ast.List)):
        out: list[str] = []
        for elt in node.elts:
            val = _const_str(elt)
            if val:
                out.append(val)
        return out
    return []


def _is_empty_body(stmts: list[ast.stmt]) -> bool:
    meaningful = []
    for st in stmts:
        if isinstance(st, ast.Pass):
            continue
        if (
            isinstance(st, ast.Expr)
            and isinstance(st.value, ast.Constant)
            and (isinstance(st.value.value, str) or st.value.value is Ellipsis)
        ):
            continue
        meaningful.append(st)
    return len(meaningful) == 0


def _call_name(node: ast.Call) -> str:
    if isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
        return f"{node.func.value.id}.{node.func.attr}"
    return ""


def _column_has_nullable_false_without_default(call: ast.Call) -> bool:
    """Détecte op.add_column(..., sa.Column(..., nullable=False)) sans server_default."""
    for arg in call.args:
        if isinstance(arg, ast.Call):
            fname = _call_name(arg)
            if fname.endswith(".Column") or (isinstance(arg.func, ast.Name) and arg.func.id == "Column"):
                kw = {k.arg: k.value for k in arg.keywords if k.arg}
                nullable_node = kw.get("nullable")
                if isinstance(nullable_node, ast.Constant) and nullable_node.value is False:
                    if "server_default" not in kw:
                        return True
    return False


def parse_migration_file(path: Path) -> MigrationInfo | None:
    source = path.read_text(encoding="utf-8", errors="replace")
    tree = ast.parse(source, filename=str(path))

    revision: str | None = None
    down_revisions: list[str] = []
    has_downgrade_body = False
    risks: list[str] = []

    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    if target.id == "revision":
                        revision = _const_str(node.value)
                    elif target.id == "down_revision":
                        down_revisions = _parse_down_revision(node.value)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            if node.target.id == "revision":
                revision = _const_str(node.value)
            elif node.target.id == "down_revision":
                down_revisions = _parse_down_revision(node.value)
        elif isinstance(node, ast.FunctionDef) and node.name == "downgrade":
            has_downgrade_body = not _is_empty_body(node.body)
        elif isinstance(node, ast.FunctionDef) and node.name == "upgrade":
            for sub in ast.walk(node):
                if not isinstance(sub, ast.Call):
                    continue
                cname = _call_name(sub)
                if cname.startswith("op."):
                    op_name = cname.split(".", 1)[1]
                    if op_name in DESTRUCTIVE_OP_CALLS:
                        risks.append(f"L{sub.lineno}: {cname} — {DESTRUCTIVE_OP_CALLS[op_name]}")
                    elif op_name == "add_column" and _column_has_nullable_false_without_default(sub):
                        risks.append(
                            f"L{sub.lineno}: op.add_column avec nullable=False sans server_default (risque sur table non vide)"
                        )
                    elif op_name == "execute":
                        for arg in sub.args:
                            for inner in ast.walk(arg):
                                if isinstance(inner, ast.Constant) and isinstance(inner.value, str):
                                    if DESTRUCTIVE_SQL_RE.search(inner.value):
                                        risks.append(f"L{sub.lineno}: op.execute contient du SQL destructif")
                                        break

    if revision is None:
        return None
    return MigrationInfo(
        file=path.name,
        revision=revision,
        down_revisions=down_revisions,
        has_downgrade_body=has_downgrade_body,
        risks=risks,
    )


def analyze_versions_dir(versions_dir: Path) -> dict:
    files = sorted(p for p in versions_dir.glob("*.py") if p.name != "__init__.py")
    migrations: list[MigrationInfo] = []
    errors: list[str] = []
    warnings: list[str] = []

    by_rev: dict[str, MigrationInfo] = {}
    for f in files:
        try:
            info = parse_migration_file(f)
        except SyntaxError as exc:
            errors.append(f"SyntaxError dans {f.name}: {exc}")
            continue
        if info is None:
            warnings.append(f"Fichier ignoré (pas de revision) : {f.name}")
            continue
        if info.revision in by_rev:
            errors.append(f"Révision dupliquée '{info.revision}' : {by_rev[info.revision].file} et {info.file}")
        by_rev[info.revision] = info
        migrations.append(info)

    children: dict[str, list[str]] = {rev: [] for rev in by_rev}
    roots: list[str] = []

    for info in migrations:
        if not info.down_revisions:
            roots.append(info.revision)
        for parent in info.down_revisions:
            if parent not in by_rev:
                errors.append(f"Parent manquant : {info.revision} ({info.file}) référence '{parent}' introuvable")
            else:
                children[parent].append(info.revision)
        if not info.has_downgrade_body:
            warnings.append(f"downgrade() vide ou absent : {info.revision} ({info.file})")

    heads = sorted(rev for rev, kids in children.items() if not kids)
    if len(heads) > 1:
        errors.append(f"Plusieurs têtes (multiple heads) détectées : {', '.join(heads)} — merge requis")
    if len(roots) > 1:
        warnings.append(f"Plusieurs racines (down_revision=None) : {', '.join(sorted(roots))}")

    # Détection de cycles (tri topologique de Kahn)
    in_degree = {rev: sum(1 for p in info.down_revisions if p in by_rev) for rev, info in by_rev.items()}
    queue = sorted(rev for rev, deg in in_degree.items() if deg == 0)
    topo_order: list[str] = []
    while queue:
        cur = queue.pop(0)
        topo_order.append(cur)
        for nxt in sorted(children.get(cur, [])):
            in_degree[nxt] -= 1
            if in_degree[nxt] == 0:
                queue.append(nxt)
        queue.sort()

    if len(topo_order) != len(by_rev):
        cyclic = sorted(set(by_rev) - set(topo_order))
        errors.append(f"Cycle détecté dans le graphe de migrations : {', '.join(cyclic)}")

    risky = [{"revision": m.revision, "file": m.file, "risks": m.risks} for m in migrations if m.risks]

    return {
        "versions_dir": str(versions_dir),
        "total_migrations": len(migrations),
        "roots": sorted(roots),
        "heads": heads,
        "order": [
            {
                "revision": rev,
                "file": by_rev[rev].file,
                "down_revisions": by_rev[rev].down_revisions,
                "has_downgrade_body": by_rev[rev].has_downgrade_body,
            }
            for rev in topo_order
        ],
        "errors": errors,
        "warnings": warnings,
        "risky_migrations": risky,
        "ok": len(errors) == 0,
    }


def detect_default_versions_dir(base: Path) -> Path:
    for candidate in (base / "migrations" / "versions", base / "alembic" / "versions"):
        if candidate.is_dir():
            return candidate
    return base / "migrations" / "versions"


def _out(msg: str) -> None:
    sys.stdout.write(f"{msg}\n")


def _err(msg: str) -> None:
    sys.stderr.write(f"{msg}\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Audit AST offline du graphe Alembic (heads, chaîne, cycles, risques).",
    )
    parser.add_argument(
        "versions_dir",
        nargs="?",
        type=Path,
        default=None,
        help="Dossier versions/ Alembic (auto-détecte migrations/versions ou alembic/versions).",
    )
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    vdir = args.versions_dir if args.versions_dir is not None else detect_default_versions_dir(Path.cwd())
    if not vdir.is_dir():
        _err(f"Erreur : dossier introuvable : {vdir}")
        return 1

    report = analyze_versions_dir(vdir.resolve())
    if args.json:
        _out(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        status = "OK" if report["ok"] else "ERREURS"
        _out(
            f"Alembic Graph ({status}) : {report['total_migrations']} migration(s) — roots={report['roots']} heads={report['heads']}"
        )
        if report["errors"]:
            _out("Erreurs bloquantes :")
            for e in report["errors"]:
                _out(f"  - [ERROR] {e}")
        if report["warnings"]:
            _out(f"Avertissements ({len(report['warnings'])}) :")
            for w in report["warnings"]:
                _out(f"  - [WARN] {w}")
        if report["risky_migrations"]:
            _out(f"Migrations à opérations sensibles ({len(report['risky_migrations'])}) :")
            for rm in report["risky_migrations"]:
                _out(f"  - {rm['revision']} ({rm['file']}) : {len(rm['risks'])} point(s)")
                for rk in rm["risks"]:
                    _out(f"      * {rk}")
        if report["order"]:
            _out("Chaîne topologique (récentes en bas) :")
            for item in report["order"]:
                parents = ",".join(item["down_revisions"]) or "ROOT"
                _out(f"  {parents} -> {item['revision']} ({item['file']})")

    return 0 if report["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
