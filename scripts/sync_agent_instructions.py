#!/usr/bin/env python3
"""Synchronise et vérifie l'intégrité des adaptateurs d'instructions agents.

Projette de manière déterministe les fragments canoniques (`.agents/instructions/*.md`)
vers `AGENTS.md`, `CLAUDE.md` et `GEMINI.md` via les balises :
    <!-- CANONICAL:START:<nom_bloc> -->
    ...
    <!-- CANONICAL:END:<nom_bloc> -->

Utilisation :
    uv run python scripts/sync_agent_instructions.py --check
    uv run python scripts/sync_agent_instructions.py
"""

from __future__ import annotations

import argparse
import difflib
import re
import sys
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CANONICAL_DIR = REPO_ROOT / ".agents" / "instructions"
BLOCK_HEADER_TEMPLATE = (
    "<!-- ⚠️ BLOC AUTO-GÉNÉRÉ DEPUIS .agents/instructions/{block_name}.md - NE PAS MODIFIER MANUELLEMENT -->"
)


@dataclass(frozen=True)
class TargetAdapter:
    path: str
    title: str
    intro: str
    expected_blocks: tuple[str, ...]


TARGET_ADAPTERS: tuple[TargetAdapter, ...] = (
    TargetAdapter(
        path="AGENTS.md",
        title="# AGENTS.md — MathGraph Backend (FastAPI)",
        intro="Référence multi-agents et guide opérationnel canonique pour le dépôt `mathgraph_backend`.",
        expected_blocks=("commandes", "regles_ingenierie", "architecture_points_cles", "catalogue_skills"),
    ),
    TargetAdapter(
        path="CLAUDE.md",
        title="# CLAUDE.md — MathGraph Backend (FastAPI)",
        intro="Instructions canoniques pour Anthropic Claude Code sur le dépôt `mathgraph_backend`.",
        expected_blocks=("commandes", "regles_ingenierie", "architecture_points_cles", "catalogue_skills"),
    ),
    TargetAdapter(
        path="GEMINI.md",
        title="# GEMINI.md — MathGraph Backend (FastAPI)",
        intro="Contexte et règles canoniques pour Gemini / Antigravity sur le dépôt `mathgraph_backend`.",
        expected_blocks=("commandes", "regles_ingenierie", "architecture_points_cles", "catalogue_skills"),
    ),
)


def _out(msg: str = "") -> None:
    sys.stdout.write(f"{msg}\n")


def load_canonical_blocks(instructions_dir: Path) -> dict[str, str]:
    blocks: dict[str, str] = {}
    if not instructions_dir.is_dir():
        return blocks
    for file_path in sorted(instructions_dir.glob("*.md")):
        blocks[file_path.stem] = file_path.read_text(encoding="utf-8").strip()
    return blocks


def build_template(adapter: TargetAdapter) -> str:
    stubs = "\n\n".join(
        f"<!-- CANONICAL:START:{block} -->\n<!-- CANONICAL:END:{block} -->" for block in adapter.expected_blocks
    )
    return f"{adapter.title}\n\n{adapter.intro}\n\n{stubs}\n"


def render_adapter(existing: str, adapter: TargetAdapter, blocks: dict[str, str]) -> tuple[str, list[str]]:
    content = existing
    issues: list[str] = []

    for block_name in adapter.expected_blocks:
        if block_name not in blocks:
            issues.append(f"Fragment canonique manquant : .agents/instructions/{block_name}.md")
            continue

        pattern = re.compile(
            rf"(<!--\s*CANONICAL:START:{re.escape(block_name)}\s*-->)(.*?)(<!--\s*CANONICAL:END:{re.escape(block_name)}\s*-->)",
            re.DOTALL,
        )
        if not pattern.search(content):
            issues.append(f"Balises CANONICAL absentes pour '{block_name}' dans {adapter.path}")
            continue

        header = BLOCK_HEADER_TEMPLATE.format(block_name=block_name)
        content = pattern.sub(
            lambda m: f"{m.group(1)}\n{header}\n\n{blocks[block_name]}\n{m.group(3)}", content, count=1
        )

    return content, issues


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Synchronise les instructions agents backend.")
    parser.add_argument("--check", action="store_true", help="Vérifie l'absence de dérive sans modifier les fichiers.")
    args = parser.parse_args(argv)

    blocks = load_canonical_blocks(CANONICAL_DIR)
    if not blocks:
        _out(f"[ERREUR] Aucun fragment trouvé dans {CANONICAL_DIR}")
        return 1

    has_drift = False
    for adapter in TARGET_ADAPTERS:
        target_path = REPO_ROOT / adapter.path
        existing = target_path.read_text(encoding="utf-8") if target_path.exists() else build_template(adapter)

        # Si le fichier existant ne possède pas encore de balises CANONICAL (ex. ancien GEMINI.md), on repart du gabarit.
        if "CANONICAL:START:" not in existing:
            existing = build_template(adapter)

        rendered, issues = render_adapter(existing, adapter, blocks)
        if issues:
            for issue in issues:
                _out(f"[ERREUR] {issue}")
            has_drift = True
            continue

        current_on_disk = target_path.read_text(encoding="utf-8") if target_path.exists() else ""
        if rendered != current_on_disk:
            if args.check:
                has_drift = True
                _out(f"[DRIFT] {adapter.path} n'est pas synchronisé avec .agents/instructions/")
                diff = difflib.unified_diff(
                    current_on_disk.splitlines(),
                    rendered.splitlines(),
                    fromfile=f"a/{adapter.path}",
                    tofile=f"b/{adapter.path}",
                    lineterm="",
                )
                for line in list(diff)[:40]:
                    _out(f"  {line}")
            else:
                target_path.write_text(rendered, encoding="utf-8")
                _out(f"[SYNC] {adapter.path} mis à jour.")
        else:
            _out(f"[OK] {adapter.path} est synchronisé.")

    if args.check and has_drift:
        _out("\nExécuter `uv run python scripts/sync_agent_instructions.py` pour corriger la dérive.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
