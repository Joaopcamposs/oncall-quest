"""Nenhum módulo importa outro, nem a shell; no front, só `brand/tokens.css` vem de fora."""

import ast
import re
from pathlib import Path

import pytest

from app.tests.repo import Repo

ROOT = Repo.ROOT
TOKENS = ROOT / "brand" / "tokens.css"
# `from "x"`, `import "x"`, `import("x")`, `@import "x"`, `new URL("x", ...)` e `url(x)`.
FRONT_IMPORT = re.compile(
    r"""(?:from|import|URL\(|require\()\s*\(?\s*["']([^"']+)["']|url\(\s*["']?([^"')]+)"""
)
FRONT_SUFFIXES = {".ts", ".tsx", ".js", ".jsx", ".css", ".html"}


class Imports:
    """Extração do que cada arquivo importa."""

    @staticmethod
    def python_roots(source: str) -> set[str]:
        """Pacotes de primeiro nível citados em imports ou em `import_module("...")`."""
        roots: set[str] = set()
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Import):
                roots |= {alias.name.split(".")[0] for alias in node.names}
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                roots.add(node.module.split(".")[0])
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                # Import dinâmico: o nome do pacote aparece como texto.
                if re.fullmatch(r"oncall_\w+(\.\w+)*", node.value):
                    roots.add(node.value.split(".")[0])
        return roots

    @staticmethod
    def front_escapes(front: Path, file: Path, source: str) -> list[str]:
        """Imports relativos que saem da pasta do front, fora os tokens da marca."""
        escapes: list[str] = []
        for match in FRONT_IMPORT.finditer(source):
            target = (match.group(1) or match.group(2)).split("?")[0]
            if not target.startswith("."):
                continue
            resolved = (file.parent / target).resolve()
            if resolved != TOKENS and not resolved.is_relative_to(front):
                escapes.append(target)
        return escapes


@pytest.mark.parametrize("module", Repo.modules())
def test_python_module_imports_only_itself(module):
    forbidden = ({"app"} | set(Repo.modules())) - {module}
    files = [
        *(ROOT / module).glob("*.py"),
        *(ROOT / module / "backend").rglob("*.py"),
        *(ROOT / module / "tests").rglob("*.py"),
    ]
    assert files
    found = {
        str(file.relative_to(ROOT)): sorted(hit)
        for file in files
        if (hit := Imports.python_roots(file.read_text()) & forbidden)
    }
    assert not found, f"import entre módulos: {found}"


@pytest.mark.parametrize("module", Repo.modules())
def test_front_imports_stay_inside_the_module(module):
    front = ROOT / module / "frontend"
    files = [
        *(file for file in front.glob("*") if file.suffix in FRONT_SUFFIXES),
        *(file for file in (front / "src").rglob("*") if file.suffix in FRONT_SUFFIXES),
    ]
    assert files
    found = {
        str(file.relative_to(ROOT)): hit
        for file in files
        if (hit := Imports.front_escapes(front, file, file.read_text()))
    }
    assert not found, f"import do front fora do módulo: {found}"


def test_shell_knows_modules_only_by_the_registry():
    for file in (ROOT / "app").glob("*.py"):
        named = Imports.python_roots(file.read_text()) & set(Repo.modules())
        assert file.name == "registry.py" or not named, f"{file.name} cita {named}"


def test_checker_catches_violations(tmp_path):
    """O verificador precisa falhar quando há violação, senão passaria por não ver nada."""
    assert "oncall_x" in Imports.python_roots("from oncall_x.backend import main")
    assert "oncall_x" in Imports.python_roots("import_module('oncall_x.backend')")
    file = tmp_path / "src" / "a.ts"
    for line in (
        'import { a } from "../../outro/a";',
        'import "../../outro/a.css";',
        'const p = import("../../outro/a");',
        "@import '../../outro/a.css';",
        "a { background: url(../../outro/a.svg); }",
    ):
        assert Imports.front_escapes(tmp_path, file, line), line
    assert not Imports.front_escapes(tmp_path, file, 'import { b } from "./b";')
