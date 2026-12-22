"""A small, intentionally conservative static scanner. No project code is run."""
from __future__ import annotations

import ast
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path
import os
import re

KEY = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
ASSIGNMENT = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=")
SKIP = {".git", "node_modules", "vendor", ".venv", "venv", "dist", "build",
        ".next", ".nuxt", ".cache", "__pycache__", ".tox", ".mypy_cache",
        ".pytest_cache", "coverage", ".gitlab", ".idea", ".turbo"}
JS = {".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts"}
MAX_BYTES = 2_000_000

@dataclass(frozen=True, order=True)
class Use:
    name: str
    path: str
    line: int

def key_of(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str) and KEY.fullmatch(node.value):
        return node.value
    return None

def dotted(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return dotted(node.value) + "." + node.attr
    return ""

def python_uses(source: str, path: str) -> list[Use]:
    tree = ast.parse(source)
    aliases = {"os": "os"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "os":
                    aliases[alias.asname or alias.name] = "os"
        elif isinstance(node, ast.ImportFrom) and node.module == "os" and node.level == 0:
            for alias in node.names:
                if alias.name in {"environ", "getenv"}:
                    aliases[alias.asname or alias.name] = "os." + alias.name
    def resolve(node):
        value = dotted(node)
        head, sep, tail = value.partition(".")
        return aliases.get(head, head) + sep + tail
    result = []
    for node in ast.walk(tree):
        key = None
        if isinstance(node, ast.Call) and resolve(node.func) in {"os.getenv", "os.environ.get", "os.environ.setdefault"}:
            arg = node.args[0] if node.args else next((x.value for x in node.keywords if x.arg == "key"), None)
            key = key_of(arg)
        elif isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Load) and resolve(node.value) == "os.environ":
            key = key_of(node.slice)
        if key:
            result.append(Use(key, path, node.lineno))
    return sorted(set(result))

# Match strings/comments as single tokens, so ordinary comments or strings
# that happen to mention process.env do not become findings.
TOKEN = re.compile(
    r"(?P<comment>//[^\n]*|/\*[\s\S]*?\*/)|"
    r"(?P<string>'(?:\\[\s\S]|[^'\\])*'|\"(?:\\[\s\S]|[^\"\\])*\")|"
    r"(?P<template>`(?:\\[\s\S]|[^`\\])*`)|"
    r"(?P<space>\s+)|(?P<id>[A-Za-z_$][A-Za-z0-9_$]*)|(?P<punct>.)"
)
def js_uses(source: str, path: str) -> list[Use]:
    tokens = []
    line = 1
    for m in TOKEN.finditer(source):
        if m.lastgroup not in {"comment", "space"}:
            tokens.append((m.group(), m.lastgroup, line))
        line += m.group().count("\n")
    result = []
    values = [t[0] for t in tokens]
    for i, (value, kind, loc) in enumerate(tokens):
        if i and values[i-1] == ".":
            continue
        if values[i:i+3] == ["process", ".", "env"]:
            j = i + 3
        elif values[i:i+5] == ["import", ".", "meta", ".", "env"]:
            j = i + 5
        elif values[i:i+3] == ["Deno", ".", "env"] and values[i+3:i+6] == [".", "get", "("]:
            j = i + 6
            if j+1 < len(tokens) and tokens[j][1] == "string" and values[j+1] == ")":
                key = values[j][1:-1]
                if KEY.fullmatch(key):
                    result.append(Use(key, path, loc))
            continue
        else:
            continue
        key = ""
        if j+1 < len(tokens) and values[j] == "." and tokens[j+1][1] == "id":
            key = values[j+1]
        elif j+2 < len(tokens) and values[j] == "[" and tokens[j+1][1] == "string" and values[j+2] == "]":
            key = values[j+1][1:-1]
        if KEY.fullmatch(key):
            result.append(Use(key, path, loc))
    return sorted(set(result))

COMPOSE = re.compile(r"(?<!\$)\$\{([A-Za-z_][A-Za-z0-9_]*)(?:[:?+\-][^}\n]*)?\}")
def compose_uses(source: str, path: str) -> list[Use]:
    result = []
    for line, text in enumerate(source.splitlines(), 1):
        # Whole-line YAML comments only; interpolation inside inline comments
        # may be reported, as may single-quoted values.
        if not text.lstrip().startswith("#"):
            result += [Use(m.group(1), path, line) for m in COMPOSE.finditer(text)]
    return sorted(set(result))

def read_text(path: Path) -> str:
    if path.is_symlink() or not path.is_file():
        raise OSError("not a regular file")
    if path.stat().st_size > MAX_BYTES:
        raise OSError("file exceeds 2 MB")
    return path.read_text(encoding="utf-8-sig")

def source_files(root: Path, exclude: list[str]):
    for directory, dirs, files in os.walk(root, followlinks=False):
        parent = Path(directory)
        dirs[:] = sorted(d for d in dirs if d not in SKIP and not (parent/d).is_symlink()
                        and not any(fnmatchcase((parent/d).relative_to(root).as_posix()+"/", p) or
                                    fnmatchcase((parent/d).relative_to(root).as_posix(), p) for p in exclude))
        for name in sorted(files):
            path = parent / name
            rel = path.relative_to(root).as_posix()
            if path.is_symlink() or any(fnmatchcase(rel, p) for p in exclude):
                continue
            if path.suffix in JS | {".py"} or name in {"compose.yml", "compose.yaml", "docker-compose.yml", "docker-compose.yaml"}:
                yield path, rel

def scan(root: Path, exclude: list[str]):
    uses, warnings = [], []
    for path, rel in source_files(root, exclude):
        try:
            source = read_text(path)
            scanner = python_uses if path.suffix == ".py" else js_uses if path.suffix in JS else compose_uses
            uses.extend(scanner(source, rel))
        except SyntaxError as e:
            warnings.append(f"{rel}:{e.lineno or 1}: Python syntax error; skipped")
        except (OSError, UnicodeError):
            warnings.append(f"{rel}: unreadable or oversized file; skipped")
    return sorted(set(uses)), warnings

def documented_keys(path: Path):
    # Only assignment names leave this function. Never output values.
    keys, duplicates = set(), set()
    for text in read_text(path).splitlines():
        match = ASSIGNMENT.match(text)
        if match:
            key = match.group(1)
            if key in keys:
                duplicates.add(key)
            keys.add(key)
    return keys, sorted(duplicates)
