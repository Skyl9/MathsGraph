#!/usr/bin/env python3
"""Porte de vérification canonique légère pour MathGraph Backend.

Enchaîne séquentiellement :
1. drift       : synchronisation des instructions agents (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`)
2. ruff        : lint Python (`ruff check .`)
3. ruff-format : formatage Python (`ruff format --check .`)
4. mypy        : typage statique (`mypy app/`)
5. unit        : tests unitaires isolés (`pytest -m unit`)
6. integration : tests d'intégration réels (`pytest -m integration`)

Utilisation :
    uv run python scripts/verify.py
    uv run python scripts/verify.py --fix
    uv run python scripts/verify.py --no-tests
    uv run python scripts/verify.py --step unit
    uv run python scripts/verify.py --step integration
    uv run python scripts/verify.py --step ruff
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PYTHON = sys.executable


def _out(msg: str = "") -> None:
    sys.stdout.write(f"{msg}\n")


def run_step(name: str, cmd: list[str]) -> bool:
    _out(f"\n==> [{name}] {' '.join(cmd)}")
    result = subprocess.run(cmd, cwd=REPO_ROOT, check=False)
    if result.returncode != 0:
        _out(f"[ECHEC] Étape '{name}' terminée avec le code {result.returncode}.")
        return False
    _out(f"[OK] Étape '{name}' validée.")
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Porte de vérification légère MathGraph Backend.")
    parser.add_argument(
        "--fix",
        action="store_true",
        help="Resynchronise les instructions et applique ruff check --fix + ruff format.",
    )
    parser.add_argument("--no-tests", action="store_true", help="Ignore l'étape pytest (contrôles statiques seuls).")
    parser.add_argument(
        "--step",
        choices=("drift", "ruff", "ruff-format", "mypy", "unit", "integration", "pytest"),
        help="Exécute uniquement l'étape demandée.",
    )
    args = parser.parse_args(argv)

    if args.fix and args.step in (None, "drift"):
        if not run_step("fix:drift", [PYTHON, "scripts/sync_agent_instructions.py"]):
            return 1

    if args.fix and args.step in (None, "ruff"):
        run_step("fix:ruff", [PYTHON, "-m", "ruff", "check", "--fix", "."])

    if args.fix and args.step in (None, "ruff-format"):
        run_step("fix:ruff-format", [PYTHON, "-m", "ruff", "format", "."])

    steps: list[tuple[str, list[str]]] = [
        ("drift", [PYTHON, "scripts/sync_agent_instructions.py", "--check"]),
        ("ruff", [PYTHON, "-m", "ruff", "check", "."]),
        ("ruff-format", [PYTHON, "-m", "ruff", "format", "--check", "."]),
        ("mypy", [PYTHON, "-m", "mypy", "app/"]),
        ("unit", [PYTHON, "-m", "pytest", "-m", "unit", "--no-cov"]),
        ("integration", [PYTHON, "-m", "pytest", "-m", "integration", "--no-cov"]),
    ]

    if args.step == "pytest":
        steps = [
            ("pytest", [PYTHON, "-m", "pytest", "tests/"]),
        ]
    elif args.step:
        steps = [s for s in steps if s[0] == args.step]
    elif args.no_tests:
        steps = [s for s in steps if s[0] not in ("unit", "integration")]

    for name, cmd in steps:
        if not run_step(name, cmd):
            return 1

    _out("\nToutes les vérifications demandées sont passées au vert.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
