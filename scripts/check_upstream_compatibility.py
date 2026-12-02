#!/usr/bin/env python3
"""Compare the deployed POMP NET app against the live Technamooz upstream API surface.

This is a source-compatibility guard only; it does not prove network/VPN operation.
"""
from __future__ import annotations

import ast
import sys
import urllib.request

UPSTREAM = {
    "main.py": "https://raw.githubusercontent.com/technamooz/Panel_Technamooz_VPN/main/main.py",
}
TARGET_MAIN = "main.py"


def read_source(url: str) -> str:
    request = urllib.request.Request(
        url, headers={"User-Agent": "POMP-NET-upstream-compatibility-check"}
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8")


def surface(source: str) -> tuple[set[str], set[str]]:
    tree = ast.parse(source)
    callables = {
        node.name for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    routes: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in node.decorator_list:
            if not isinstance(decorator, ast.Call):
                continue
            func = decorator.func
            if not isinstance(func, ast.Attribute):
                continue
            if not isinstance(func.value, ast.Name) or func.value.id != "app":
                continue
            if func.attr not in {"get", "post", "put", "patch", "delete", "websocket"}:
                continue
            if decorator.args and isinstance(decorator.args[0], ast.Constant):
                value = decorator.args[0].value
                if isinstance(value, str):
                    routes.add(value)
    return callables, routes


def main() -> int:
    with open(TARGET_MAIN, encoding="utf-8") as file:
        target_callables, target_routes = surface(file.read())

    upstream_source = read_source(UPSTREAM["main.py"])
    upstream_callables, upstream_routes = surface(upstream_source)
    missing_callables = sorted(upstream_callables - target_callables)
    missing_routes = sorted(upstream_routes - target_routes)

    print(f"Upstream callable count: {len(upstream_callables)}")
    print(f"Target callable count:   {len(target_callables)}")
    print(f"Upstream route count:    {len(upstream_routes)}")
    print(f"Target route count:      {len(target_routes)}")
    if missing_callables or missing_routes:
        if missing_callables:
            print("Missing upstream callables:")
            print("\\n".join(f"  - {item}" for item in missing_callables))
        if missing_routes:
            print("Missing upstream routes:")
            print("\\n".join(f"  - {item}" for item in missing_routes))
        return 1
    print("PASS: all live upstream main.py callables and routes are present.")
    print("NOTE: source compatibility is not an end-to-end VPN connectivity test.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
