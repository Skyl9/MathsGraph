#!/usr/bin/env python3
"""Sonde HTTP/REST & OpenAPI lecture seule par défaut (100 % stdlib).

Protège le contexte (troncature bornée, JSON formaté, synthèse OpenAPI) et
masque automatiquement les headers sensibles (Authorization, Cookie, X-API-Key).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

READ_ONLY_METHODS = {"GET", "HEAD", "OPTIONS"}
SENSITIVE_HEADERS = {
    "authorization",
    "proxy-authorization",
    "cookie",
    "set-cookie",
    "x-api-key",
    "x-auth-token",
}
INTERESTING_RESP_HEADERS = {
    "content-type",
    "content-length",
    "cache-control",
    "location",
    "access-control-allow-origin",
    "access-control-allow-credentials",
    "x-request-id",
}
HTTP_METHODS = ("get", "post", "put", "patch", "delete", "head", "options")


def redact_headers(headers: dict[str, str]) -> dict[str, str]:
    cleaned: dict[str, str] = {}
    for k, v in headers.items():
        if k.lower() in SENSITIVE_HEADERS:
            cleaned[k] = "<REDACTED>"
        else:
            cleaned[k] = v
    return cleaned


def parse_header_args(raw_headers: list[str]) -> dict[str, str]:
    parsed: dict[str, str] = {}
    for item in raw_headers:
        if ":" not in item:
            raise ValueError(f"Header invalide (attendu 'Cle: Valeur') : {item}")
        key, val = item.split(":", 1)
        parsed[key.strip()] = val.strip()
    return parsed


def validate_http_url(url: str) -> None:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError(f"URL HTTP/HTTPS invalide : {url}")


def do_request(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    data: str | None = None,
    timeout: float = 10.0,
    max_bytes: int = 4096,
    allow_write: bool = False,
) -> dict[str, Any]:
    method_up = method.upper()
    if method_up not in READ_ONLY_METHODS and not allow_write:
        raise PermissionError(
            f"Méthode {method_up} bloquée en mode lecture seule par défaut. "
            "Relancer avec --allow-write uniquement après vérification."
        )
    validate_http_url(url)

    req_headers = dict(headers or {})
    body_bytes: bytes | None = None
    if data is not None:
        body_bytes = data.encode("utf-8")
        if not any(k.lower() == "content-type" for k in req_headers):
            req_headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=body_bytes, headers=req_headers, method=method_up)
    t0 = time.perf_counter()
    status = 0
    resp_headers: dict[str, str] = {}
    raw_body = b""
    error_reason: str | None = None

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = int(resp.status)
            resp_headers = dict(resp.headers.items())
            raw_body = resp.read(max_bytes + 1)
    except urllib.error.HTTPError as exc:
        status = int(exc.code)
        resp_headers = dict(exc.headers.items()) if exc.headers else {}
        raw_body = exc.read(max_bytes + 1)
        error_reason = str(exc.reason)
    except urllib.error.URLError as exc:
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return {
            "ok": False,
            "url": url,
            "method": method_up,
            "status": None,
            "elapsed_ms": elapsed_ms,
            "error": str(exc.reason),
            "request_headers": redact_headers(req_headers),
        }

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    truncated = len(raw_body) > max_bytes
    if truncated:
        raw_body = raw_body[:max_bytes]

    text = raw_body.decode("utf-8", errors="replace")
    parsed_json: Any = None
    ctype = next((v for k, v in resp_headers.items() if k.lower() == "content-type"), "")
    if not truncated and ("json" in ctype.lower() or text.lstrip().startswith(("{", "["))):
        try:
            parsed_json = json.loads(text)
            text = json.dumps(parsed_json, indent=2, ensure_ascii=False)
            if len(text) > max_bytes:
                text = text[:max_bytes]
                truncated = True
        except json.JSONDecodeError:
            pass

    filtered_resp_headers = redact_headers(
        {
            k: v
            for k, v in resp_headers.items()
            if k.lower() in INTERESTING_RESP_HEADERS or k.lower() in SENSITIVE_HEADERS
        }
    )

    return {
        "ok": 200 <= status < 400,
        "url": url,
        "method": method_up,
        "status": status,
        "reason": error_reason,
        "elapsed_ms": elapsed_ms,
        "request_headers": redact_headers(req_headers),
        "response_headers": filtered_resp_headers,
        "truncated": truncated,
        "body": text,
    }


def load_openapi_source(source: str, timeout: float = 10.0) -> dict[str, Any]:
    if source.startswith(("http://", "https://")):
        validate_http_url(source)
        req = urllib.request.Request(source, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    path = Path(source)
    if not path.is_file():
        raise FileNotFoundError(f"Schéma OpenAPI introuvable : {source}")
    return json.loads(path.read_text(encoding="utf-8"))


def resolve_ref(spec: dict[str, Any], node: Any, depth: int = 0) -> Any:
    if depth > 2 or not isinstance(node, dict):
        return node
    if "$ref" in node and isinstance(node["$ref"], str) and node["$ref"].startswith("#/"):
        parts = node["$ref"][2:].split("/")
        cur: Any = spec
        for p in parts:
            if isinstance(cur, dict) and p in cur:
                cur = cur[p]
            else:
                return node
        return resolve_ref(spec, cur, depth + 1)
    return node


def summarize_openapi(spec: dict[str, Any], *, keyword: str | None = None) -> list[dict[str, Any]]:
    routes: list[dict[str, Any]] = []
    paths = spec.get("paths", {})
    if not isinstance(paths, dict):
        return routes
    kw = keyword.lower() if keyword else None
    for path, item in sorted(paths.items()):
        if not isinstance(item, dict):
            continue
        for method in HTTP_METHODS:
            op = item.get(method)
            if not isinstance(op, dict):
                continue
            summary = str(op.get("summary") or op.get("operationId") or "").strip()
            tags = [str(t) for t in op.get("tags", [])] if isinstance(op.get("tags"), list) else []
            haystack = f"{method} {path} {summary} {' '.join(tags)}".lower()
            if kw and kw not in haystack:
                continue
            params = [
                f"{p.get('name')}:{p.get('in')}"
                for p in (item.get("parameters", []) + op.get("parameters", []))
                if isinstance(p, dict) and p.get("name")
            ]
            responses = (
                sorted(str(k) for k in op.get("responses", {}).keys()) if isinstance(op.get("responses"), dict) else []
            )
            routes.append(
                {
                    "method": method.upper(),
                    "path": path,
                    "summary": summary,
                    "tags": tags,
                    "params": params,
                    "responses": responses,
                }
            )
    return routes


def inspect_openapi_route(spec: dict[str, Any], target_route: str) -> list[dict[str, Any]]:
    paths = spec.get("paths", {})
    results: list[dict[str, Any]] = []
    if not isinstance(paths, dict):
        return results
    for path, item in sorted(paths.items()):
        if path != target_route and target_route not in path:
            continue
        if not isinstance(item, dict):
            continue
        for method in HTTP_METHODS:
            op = item.get(method)
            if not isinstance(op, dict):
                continue
            params = [resolve_ref(spec, p) for p in (item.get("parameters", []) + op.get("parameters", []))]
            req_body = None
            if isinstance(op.get("requestBody"), dict):
                content = op["requestBody"].get("content", {})
                if isinstance(content, dict) and "application/json" in content:
                    schema = content["application/json"].get("schema")
                    req_body = resolve_ref(spec, schema)
            resp_schemas: dict[str, Any] = {}
            for code, rdef in (op.get("responses") or {}).items():
                if not isinstance(rdef, dict):
                    continue
                content = rdef.get("content", {})
                if isinstance(content, dict) and "application/json" in content:
                    resp_schemas[str(code)] = resolve_ref(spec, content["application/json"].get("schema"))
                else:
                    resp_schemas[str(code)] = rdef.get("description", "")
            results.append(
                {
                    "method": method.upper(),
                    "path": path,
                    "summary": op.get("summary") or op.get("operationId") or "",
                    "parameters": params,
                    "request_json_schema": req_body,
                    "responses": resp_schemas,
                }
            )
    return results


def diff_openapi(spec_a: dict[str, Any], spec_b: dict[str, Any]) -> dict[str, Any]:
    map_a = {(r["method"], r["path"]): r for r in summarize_openapi(spec_a)}
    map_b = {(r["method"], r["path"]): r for r in summarize_openapi(spec_b)}
    keys_a, keys_b = set(map_a), set(map_b)
    added = [f"{m} {p}" for m, p in sorted(keys_b - keys_a)]
    removed = [f"{m} {p}" for m, p in sorted(keys_a - keys_b)]
    changed: list[dict[str, Any]] = []
    for key in sorted(keys_a & keys_b):
        ra, rb = map_a[key], map_b[key]
        if ra["params"] != rb["params"] or ra["responses"] != rb["responses"]:
            changed.append(
                {
                    "endpoint": f"{key[0]} {key[1]}",
                    "params_before": ra["params"],
                    "params_after": rb["params"],
                    "responses_before": ra["responses"],
                    "responses_after": rb["responses"],
                }
            )
    return {"added": added, "removed": removed, "changed": changed}


def _out(msg: str) -> None:
    sys.stdout.write(f"{msg}\n")


def _err(msg: str) -> None:
    sys.stderr.write(f"{msg}\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Sonde HTTP/REST & OpenAPI (lecture seule par défaut, headers sensibles masqués).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_req = sub.add_parser("request", help="Exécute une requête HTTP avec latence, masquage et troncature.")
    p_req.add_argument("url", help="URL cible (http:// ou https://).")
    p_req.add_argument("--method", default="GET", help="Méthode HTTP (GET/HEAD/OPTIONS par défaut).")
    p_req.add_argument("-H", "--header", action="append", default=[], help="Header 'Cle: Valeur' (répétable).")
    p_req.add_argument("--data", help="Corps de requête UTF-8 (ex. JSON).")
    p_req.add_argument("--timeout", type=float, default=10.0)
    p_req.add_argument("--max-bytes", type=int, default=4096)
    p_req.add_argument("--allow-write", action="store_true", help="Autorise POST/PUT/PATCH/DELETE.")
    p_req.add_argument("--json", action="store_true")

    p_oa = sub.add_parser("openapi", help="Synthèse, inspection d'une route ou diff de schéma OpenAPI JSON.")
    p_oa.add_argument("source", help="URL (/openapi.json) ou chemin de fichier local.")
    p_oa.add_argument("--filter", help="Filtre mot-clé sur chemin/méthode/tag/résumé.")
    p_oa.add_argument("--route", help="Détail complet (paramètres + schémas) d'une route.")
    p_oa.add_argument("--diff", help="Deuxième source OpenAPI (URL ou fichier) à comparer.")
    p_oa.add_argument("--timeout", type=float, default=10.0)
    p_oa.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)

    if args.command == "request":
        try:
            hdrs = parse_header_args(args.header)
            res = do_request(
                args.url,
                method=args.method,
                headers=hdrs,
                data=args.data,
                timeout=args.timeout,
                max_bytes=args.max_bytes,
                allow_write=args.allow_write,
            )
        except PermissionError as exc:
            _err(f"Bloqué : {exc}")
            return 2
        except ValueError as exc:
            _err(f"Erreur : {exc}")
            return 1

        if args.json:
            _out(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            if res.get("status") is None:
                _out(f"ERREUR {res['method']} {res['url']} ({res['elapsed_ms']} ms) : {res.get('error')}")
            else:
                _out(f"{res['method']} {res['url']} -> HTTP {res['status']} ({res['elapsed_ms']} ms)")
                if res["response_headers"]:
                    _out("Headers : " + json.dumps(res["response_headers"], ensure_ascii=False))
                if res["body"]:
                    _out(res["body"])
                if res["truncated"]:
                    _out(f"... [tronqué à {args.max_bytes} octets]")
        return 0 if res.get("ok") else 1

    try:
        spec_a = load_openapi_source(args.source, timeout=args.timeout)
    except Exception as exc:
        _err(f"Erreur chargement OpenAPI : {exc}")
        return 1

    if args.diff:
        try:
            spec_b = load_openapi_source(args.diff, timeout=args.timeout)
        except Exception as exc:
            _err(f"Erreur chargement OpenAPI --diff : {exc}")
            return 1
        delta = diff_openapi(spec_a, spec_b)
        if args.json:
            _out(json.dumps(delta, indent=2, ensure_ascii=False))
        else:
            _out(
                f"OpenAPI diff : +{len(delta['added'])} ajout(s), -{len(delta['removed'])} suppression(s), ~{len(delta['changed'])} modification(s)"
            )
            for item in delta["added"]:
                _out(f"  + {item}")
            for item in delta["removed"]:
                _out(f"  - {item}")
            for item in delta["changed"]:
                _out(
                    f"  ~ {item['endpoint']} params:{item['params_before']}->{item['params_after']} resp:{item['responses_before']}->{item['responses_after']}"
                )
        return 0

    if args.route:
        details = inspect_openapi_route(spec_a, args.route)
        if args.json:
            _out(json.dumps(details, indent=2, ensure_ascii=False))
        else:
            if not details:
                _out(f"Aucune route correspondant à '{args.route}'.")
                return 2
            for d in details:
                _out(f"=== {d['method']} {d['path']} — {d['summary']} ===")
                _out("Params : " + json.dumps(d["parameters"], ensure_ascii=False))
                if d["request_json_schema"] is not None:
                    _out("Request JSON : " + json.dumps(d["request_json_schema"], indent=2, ensure_ascii=False))
                _out("Responses : " + json.dumps(d["responses"], indent=2, ensure_ascii=False))
        return 0

    routes = summarize_openapi(spec_a, keyword=args.filter)
    if args.json:
        _out(json.dumps(routes, indent=2, ensure_ascii=False))
    else:
        info = spec_a.get("info", {})
        _out(f"OpenAPI : {info.get('title', 'API')} v{info.get('version', '?')} — {len(routes)} route(s)")
        for r in routes:
            p_str = f" params=[{', '.join(r['params'])}]" if r["params"] else ""
            r_str = f" -> {','.join(r['responses'])}" if r["responses"] else ""
            s_str = f" — {r['summary']}" if r["summary"] else ""
            _out(f"  {r['method']:<7} {r['path']}{s_str}{p_str}{r_str}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
