#!/usr/bin/env python3
"""Guard the complete runtime source contract of the live Technamooz upstream.

Checks that the customized distribution retains upstream runtime modules,
Python dependencies, and every callable/route in upstream main.py.
This is a source-compatibility check, never a network/VPN E2E test.
"""
from __future__ import annotations

import ast
import sys
import urllib.request

RAW = "https://raw.githubusercontent.com/technamooz/Panel_Technamooz_VPN/main/"
API = "https://api.github.com/repos/technamooz/Panel_Technamooz_VPN/contents/"
RUNTIME_FILES = (
    "main.py",
    "pages.py",
    "relay_vless.py",
    "speed_limit.py",
    "telegram_bot.py",
    "xhttp_siz10.py",
    "requirements.txt",
    "Procfile",
    "railway.json",
    "LICENSE",
)


def fetch(url: str) -> str:
    request = urllib.request.Request(
        url, headers={"User-Agent": "POMP-NET-upstream-contract-check"}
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


def requirements(text: str) -> set[str]:
    result = set()
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith(("-", "--")):
            continue
        result.add(line.lower())
    return result


def main() -> int:
    missing_files = [name for name in RUNTIME_FILES if not __import__("pathlib").Path(name).is_file()]
    if missing_files:
        print("Missing upstream runtime files: " + ", ".join(missing_files))
        return 1

    upstream_requirements = requirements(fetch(RAW + "requirements.txt"))
    target_requirements = requirements(open("requirements.txt", encoding="utf-8").read())
    missing_dependencies = sorted(upstream_requirements - target_requirements)
    if missing_dependencies:
        print("Missing upstream Python dependencies:")
        for item in missing_dependencies:
            print("  - " + item)
        return 1

    target_callables, target_routes = surface(open("main.py", encoding="utf-8").read())
    upstream_callables, upstream_routes = surface(fetch(RAW + "main.py"))
    missing_callables = sorted(upstream_callables - target_callables)
    missing_routes = sorted(upstream_routes - target_routes)

    print(f"Required upstream runtime files: {len(RUNTIME_FILES)} present")
    print(f"Upstream Python dependencies: {len(upstream_requirements)}; all retained")
    print(f"Upstream callable count: {len(upstream_callables)}; target: {len(target_callables)}")
    print(f"Upstream route count: {len(upstream_routes)}; target: {len(target_routes)}")
    if missing_callables or missing_routes:
        if missing_callables:
            print("Missing upstream callables:")
            for item in missing_callables:
                print("  - " + item)
        if missing_routes:
            print("Missing upstream routes:")
            for item in missing_routes:
                print("  - " + item)
        return 1
    print("PASS: upstream runtime files, dependencies, callables and routes are retained.")
    print("NOTE: source compatibility is not proof of TLS, public ports, or VPN client connectivity.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
