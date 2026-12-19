#!/usr/bin/env python3
"""Triage déterministe de logs volumineux, JSONL, pytest et adb logcat (100 % stdlib).

Extrait un résumé compact, déduplique les stacktraces par signature et isole la
fenêtre exacte autour de la première erreur sans charger des mégaoctets en contexte.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

LEVEL_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("CRITICAL", re.compile(r"\b(CRITICAL|FATAL|PANIC)\b|\sF/")),
    ("ERROR", re.compile(r"\b(ERROR|ERR|EXCEPTION|FAILED)\b|\sE/")),
    ("WARNING", re.compile(r"\b(WARNING|WARN)\b|\sW/")),
    ("INFO", re.compile(r"\bINFO\b|\sI/")),
    ("DEBUG", re.compile(r"\b(DEBUG|TRACE)\b|\s[DV]/")),
]

TS_RE = re.compile(
    r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:[.,]\d+)?(?:Z|[+-]\d{2}:?\d{2})?\b"
    r"|\b\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}\.\d{3}\b"
)
UUID_RE = re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")
HEX_RE = re.compile(r"\b0x[0-9a-fA-F]+\b")
NUM_RE = re.compile(r"\b\d{3,}\b")

PY_EXC_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.]*(?:Error|Exception|Warning|Exit|Interrupt)\b.*")
RUST_PANIC_RE = re.compile(r"thread '.*' panicked at .+")
DART_FRAME_RE = re.compile(r"^#\d+\s+.+\(.+:\d+(?::\d+)?\)$")
JS_FRAME_RE = re.compile(r"^\s+at\s+.+\(.+:\d+:\d+\)$")


@dataclass
class TraceGroup:
    signature: str
    count: int
    first_line: int
    last_line: int
    sample: list[str]


def read_lines(source: str) -> tuple[list[str], int]:
    if source == "-":
        raw = sys.stdin.read()
        return raw.splitlines(), len(raw.encode("utf-8", errors="replace"))
    path = Path(source)
    if not path.is_file():
        raise FileNotFoundError(f"Fichier introuvable : {source}")
    raw_bytes = path.read_bytes()
    text = raw_bytes.decode("utf-8", errors="replace")
    return text.splitlines(), len(raw_bytes)


def detect_format(lines: list[str]) -> str:
    sample = [ln for ln in lines[:40] if ln.strip()]
    if not sample:
        return "empty"
    json_hits = 0
    logcat_hits = 0
    pytest_hits = 0
    for ln in sample:
        s = ln.lstrip()
        if s.startswith("{") and s.endswith("}"):
            try:
                json.loads(s)
                json_hits += 1
            except json.JSONDecodeError:
                pass
        if re.match(r"^\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}\.\d{3}\s+\d+\s+\d+\s+[VDIWEF]\s+", ln):
            logcat_hits += 1
        if "=== test session starts ===" in ln or ln.startswith("FAILED ") or ln.startswith("ERROR "):
            pytest_hits += 1
    if json_hits >= max(1, len(sample) // 2):
        return "jsonl"
    if logcat_hits >= max(1, len(sample) // 3):
        return "logcat"
    if pytest_hits > 0:
        return "pytest"
    return "text"


def extract_level(line: str, is_jsonl: bool) -> str | None:
    if is_jsonl:
        s = line.lstrip()
        if s.startswith("{"):
            try:
                obj = json.loads(s)
                lvl = str(obj.get("level") or obj.get("levelname") or obj.get("severity") or "").upper()
                if lvl in {"CRITICAL", "FATAL"}:
                    return "CRITICAL"
                if lvl in {"ERROR", "ERR"}:
                    return "ERROR"
                if lvl in {"WARNING", "WARN"}:
                    return "WARNING"
                if lvl == "INFO":
                    return "INFO"
                if lvl in {"DEBUG", "TRACE"}:
                    return "DEBUG"
            except json.JSONDecodeError:
                pass
    for level, pat in LEVEL_PATTERNS:
        if pat.search(line):
            return level
    return None


def normalize_message(line: str) -> str:
    msg = line.strip()
    if msg.startswith("{") and msg.endswith("}"):
        try:
            obj = json.loads(msg)
            parts = [
                str(obj.get("level") or obj.get("levelname") or ""),
                str(obj.get("logger") or obj.get("module") or ""),
                str(obj.get("message") or obj.get("msg") or obj.get("event") or obj.get("error") or ""),
            ]
            joined = " ".join(p for p in parts if p).strip()
            if joined:
                msg = joined
        except json.JSONDecodeError:
            pass
    msg = TS_RE.sub("<TS>", msg)
    msg = UUID_RE.sub("<UUID>", msg)
    msg = HEX_RE.sub("<HEX>", msg)
    msg = NUM_RE.sub("<N>", msg)
    msg = re.sub(r"\s+", " ", msg).strip()
    return msg[:160]


def cmd_summary(lines: list[str], byte_size: int, top: int) -> dict:
    fmt = detect_format(lines)
    is_jsonl = fmt == "jsonl"
    levels: Counter[str] = Counter()
    error_msgs: Counter[str] = Counter()
    first_error: dict | None = None
    last_error: dict | None = None

    for idx, line in enumerate(lines, start=1):
        lvl = extract_level(line, is_jsonl)
        if lvl:
            levels[lvl] += 1
        if lvl in {"CRITICAL", "ERROR"} or PY_EXC_RE.match(line.strip()) or RUST_PANIC_RE.search(line):
            norm = normalize_message(line)
            error_msgs[norm] += 1
            entry = {"line": idx, "text": line.strip()[:180]}
            if first_error is None:
                first_error = entry
            last_error = entry

    return {
        "format": fmt,
        "lines": len(lines),
        "bytes": byte_size,
        "levels": dict(levels),
        "first_error": first_error,
        "last_error": last_error,
        "top_errors": [{"message": m, "count": c} for m, c in error_msgs.most_common(top)],
    }


def extract_trace_blocks(lines: list[str]) -> list[tuple[int, str, list[str]]]:
    """Retourne une liste de (line_no, signature, sample_lines)."""
    blocks: list[tuple[int, str, list[str]]] = []
    i = 0
    n = len(lines)
    is_jsonl = detect_format(lines) == "jsonl"

    while i < n:
        line = lines[i]
        stripped = line.strip()

        # Python traceback
        if stripped.startswith("Traceback (most recent call last):"):
            start = i + 1
            buf = [stripped]
            last_file_frame = ""
            i += 1
            while i < n:
                cur = lines[i]
                cur_s = cur.strip()
                if cur.startswith("  ") or cur_s == "":
                    if cur_s.startswith("File "):
                        last_file_frame = cur_s
                    if cur_s:
                        buf.append(cur_s)
                    i += 1
                    continue
                buf.append(cur_s)
                exc_line = normalize_message(cur_s)
                sig = f"{exc_line} @ {normalize_message(last_file_frame)}" if last_file_frame else exc_line
                blocks.append((start, sig, buf[-6:]))
                i += 1
                break
            else:
                blocks.append((start, normalize_message(buf[-1]), buf[-6:]))
            continue

        # Rust panic
        if RUST_PANIC_RE.search(stripped):
            start = i + 1
            buf = [stripped]
            i += 1
            while i < n and (lines[i].startswith("  ") or lines[i].strip().startswith("note:")):
                buf.append(lines[i].strip())
                i += 1
            blocks.append((start, normalize_message(stripped), buf[:6]))
            continue

        # JS / Dart stack trace starting from an error line followed by frames
        if i + 1 < n and (JS_FRAME_RE.match(lines[i + 1]) or DART_FRAME_RE.match(lines[i + 1].strip())):
            start = i + 1
            buf = [stripped]
            first_frame = lines[i + 1].strip()
            i += 1
            while i < n and (JS_FRAME_RE.match(lines[i]) or DART_FRAME_RE.match(lines[i].strip())):
                buf.append(lines[i].strip())
                i += 1
            sig = f"{normalize_message(stripped)} @ {normalize_message(first_frame)}"
            blocks.append((start, sig, buf[:6]))
            continue

        # Standalone error / critical line
        lvl = extract_level(line, is_jsonl)
        if lvl in {"CRITICAL", "ERROR"}:
            blocks.append((i + 1, normalize_message(line), [stripped[:180]]))
        i += 1

    return blocks


def cmd_dedupe(lines: list[str], top: int) -> list[TraceGroup]:
    grouped: dict[str, TraceGroup] = {}
    for line_no, sig, sample in extract_trace_blocks(lines):
        if sig not in grouped:
            grouped[sig] = TraceGroup(
                signature=sig,
                count=1,
                first_line=line_no,
                last_line=line_no,
                sample=sample,
            )
        else:
            grp = grouped[sig]
            grp.count += 1
            grp.last_line = line_no
    ranked = sorted(grouped.values(), key=lambda g: (-g.count, g.first_line))
    return ranked[:top]


def cmd_window(
    lines: list[str],
    *,
    line_num: int | None,
    pattern: str | None,
    before: int,
    after: int,
) -> dict:
    is_jsonl = detect_format(lines) == "jsonl"
    anchor: int | None = None
    reason = ""

    if line_num is not None:
        anchor = max(1, min(len(lines), line_num))
        reason = f"ligne {anchor}"
    elif pattern is not None:
        regex = re.compile(pattern)
        for idx, ln in enumerate(lines, start=1):
            if regex.search(ln):
                anchor = idx
                reason = f"motif /{pattern}/ (ligne {idx})"
                break
    else:
        for idx, ln in enumerate(lines, start=1):
            lvl = extract_level(ln, is_jsonl)
            if lvl in {"CRITICAL", "ERROR"} or ln.strip().startswith("Traceback (most recent call last):"):
                anchor = idx
                reason = f"première erreur (ligne {idx})"
                break

    if anchor is None:
        return {"found": False, "reason": "Aucune correspondance trouvée.", "slice": []}

    start = max(1, anchor - before)
    end = min(len(lines), anchor + after)
    excerpt = [{"line": i, "text": lines[i - 1]} for i in range(start, end + 1)]
    return {
        "found": True,
        "anchor_line": anchor,
        "reason": reason,
        "start_line": start,
        "end_line": end,
        "slice": excerpt,
    }


def _out(msg: str) -> None:
    sys.stdout.write(f"{msg}\n")


def _err(msg: str) -> None:
    sys.stderr.write(f"{msg}\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Triage compact et déduplication de logs/stacktraces (lecture seule).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_sum = sub.add_parser("summary", help="Résumé volume, niveaux, 1re/dernière erreur et top erreurs.")
    p_sum.add_argument("source", help="Chemin du fichier log ou '-' pour stdin.")
    p_sum.add_argument("--top", type=int, default=10, help="Nombre d'erreurs récurrentes à afficher.")
    p_sum.add_argument("--json", action="store_true")

    p_ded = sub.add_parser("dedupe", help="Déduplique stacktraces et erreurs par signature.")
    p_ded.add_argument("source", help="Chemin du fichier log ou '-' pour stdin.")
    p_ded.add_argument("--top", type=int, default=15, help="Nombre maximal de groupes.")
    p_ded.add_argument("--json", action="store_true")

    p_win = sub.add_parser(
        "window", help="Extrait une fenêtre bornée autour de la 1re erreur, d'une ligne ou d'un motif."
    )
    p_win.add_argument("source", help="Chemin du fichier log ou '-' pour stdin.")
    target = p_win.add_mutually_exclusive_group()
    target.add_argument("--line", type=int, help="Numéro de ligne cible (1-indexé).")
    target.add_argument("--pattern", help="Expression régulière à localiser.")
    p_win.add_argument("--before", type=int, default=15, help="Lignes avant le point d'ancrage.")
    p_win.add_argument("--after", type=int, default=25, help="Lignes après le point d'ancrage.")
    p_win.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)
    try:
        lines, byte_size = read_lines(args.source)
    except OSError as exc:
        _err(f"Erreur : {exc}")
        return 1

    if args.command == "summary":
        data = cmd_summary(lines, byte_size, args.top)
        if args.json:
            _out(json.dumps(data, indent=2, ensure_ascii=False))
        else:
            _out(f"Log ({data['format']}) : {data['lines']} lignes, {data['bytes']} octets")
            _out(f"Niveaux : {data['levels']}")
            if data["first_error"]:
                _out(f"1re erreur (L{data['first_error']['line']}) : {data['first_error']['text']}")
            if data["last_error"]:
                _out(f"Dernière erreur (L{data['last_error']['line']}) : {data['last_error']['text']}")
            if data["top_errors"]:
                _out("Top erreurs normalisées :")
                for item in data["top_errors"]:
                    _out(f"  [{item['count']}x] {item['message']}")
        return 0

    if args.command == "dedupe":
        groups = cmd_dedupe(lines, args.top)
        if args.json:
            _out(json.dumps([asdict(g) for g in groups], indent=2, ensure_ascii=False))
        else:
            if not groups:
                _out("Aucune erreur ou stacktrace détectée.")
            for idx, grp in enumerate(groups, start=1):
                _out(f"#{idx} [{grp.count}x] L{grp.first_line}..L{grp.last_line} — {grp.signature}")
                for sl in grp.sample:
                    _out(f"    {sl}")
        return 0

    data = cmd_window(
        lines,
        line_num=args.line,
        pattern=args.pattern,
        before=args.before,
        after=args.after,
    )
    if args.json:
        _out(json.dumps(data, indent=2, ensure_ascii=False))
    else:
        if not data["found"]:
            _out(data["reason"])
            return 2
        _out(f"Fenêtre L{data['start_line']}..L{data['end_line']} ({data['reason']}) :")
        for item in data["slice"]:
            marker = ">>" if item["line"] == data["anchor_line"] else "  "
            _out(f"{marker} {item['line']:>6}: {item['text']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
