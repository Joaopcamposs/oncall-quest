"""Prova por execução: aplica cada patch numa cópia da missão, sobe, verifica e confere o veredito.

CONTÉM SPOILER. Uso, na pasta desta missão: `python3 gabarito/provar.py [--casos a,1] [--repetir 3]`.
Cada execução começa do zero, num projeto do Compose próprio, e apaga tudo ao terminar.
A imagem leva a tag `:provas`, para não trocar a de quem está jogando na mesma máquina.
"""

import argparse
import fcntl
import json
import logging
import os
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger("provar")
HERE = Path(__file__).resolve().parent
EXPECTED_EXIT = {"aprovado": 0, "reprovado": 1}


@dataclass(frozen=True, slots=True)
class Case:
    """Um estado da missão e o veredito que ele precisa ter."""

    id: str
    expect: str
    patch: str | None = None
    # Segundos de uso normal antes de verificar.
    wait: int = 0
    # Serviços reiniciados logo antes de verificar.
    restart: tuple[str, ...] = ()
    # Comandos do Compose rodados antes de verificar (mexidas feitas à mão).
    before: tuple[tuple[str, ...], ...] = ()


@dataclass(frozen=True, slots=True)
class Result:
    """O que saiu de uma execução."""

    case: str
    expect: str
    exit_code: int
    seconds: float
    lines: list[str]

    @property
    def ok(self) -> bool:
        """O veredito foi o esperado."""
        return self.exit_code == EXPECTED_EXIT[self.expect]


class Runner:
    """Sobe cópias da missão e roda o verificador nelas."""

    def __init__(self, project: str, env: dict[str, str]) -> None:
        """`project` isola estas execuções do ambiente de quem está jogando."""
        self.project = project
        self.env = {**os.environ, **env}

    def compose(self, folder: Path, args: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
        """Um comando do Compose na cópia."""
        result = subprocess.run(
            ["docker", "compose", "-p", self.project, *args],
            cwd=folder, env=self.env, capture_output=True, text=True, timeout=600,
        )
        if check and result.returncode != 0:
            raise RuntimeError(f"compose {' '.join(args)}: {result.stderr[-2000:]}")
        return result

    @staticmethod
    def isolate_image(folder: Path) -> None:
        """Troca a tag da imagem na cópia; a tag `:1` é a do ambiente de quem joga."""
        compose = folder / "docker-compose.yml"
        text = compose.read_text()
        renamed = text.replace(":1\n  pull_policy: never", ":provas\n  pull_policy: never")
        if renamed == text:
            raise RuntimeError("não achei a imagem da missão no docker-compose.yml")
        compose.write_text(renamed)

    def run(self, case: Case) -> Result:
        """Cópia limpa, patch, subida, verificação e limpeza."""
        start = time.monotonic()
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary) / "missao"
            shutil.copytree(HERE.parent / "missao", folder, ignore=shutil.ignore_patterns("__pycache__", ".env"))
            if case.patch:
                subprocess.run(["git", "apply", str(HERE / case.patch)], cwd=folder, check=True)
            self.isolate_image(folder)
            try:
                self.compose(folder, ["down", "-v", "--remove-orphans"])
                self.compose(folder, ["up", "--build", "-d", "--wait", "--wait-timeout", "180"])
                time.sleep(case.wait)
                if case.restart:
                    self.compose(folder, ["restart", *case.restart])
                for command in case.before:
                    self.compose(folder, list(command))
                verified = self.compose(folder, ["run", "--rm", "verificador"], check=False)
            finally:
                self.compose(folder, ["down", "-v", "--remove-orphans"], check=False)
        lines = [line.strip() for line in verified.stdout.splitlines() if line.strip()]
        return Result(case.id, case.expect, verified.returncode, time.monotonic() - start, lines)


def main() -> int:
    """Roda os casos pedidos e devolve 1 se algum veredito divergir."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--casos", help="ids separados por vírgula (padrão: todos)")
    parser.add_argument("--repetir", type=int, default=1, help="execuções seguidas de cada caso")
    parser.add_argument("--json", type=Path, help="grava os resultados neste arquivo")
    args = parser.parse_args()

    config = json.loads((HERE / "casos.json").read_text())
    cases = [
        Case(
            c["id"], c["expect"], c.get("patch"), c.get("wait", 0), tuple(c.get("restart", [])),
            tuple(tuple(command) for command in c.get("before", [])),
        )
        for c in config["cases"]
    ]
    if args.casos:
        cases = [c for c in cases if c.id in args.casos.split(",")]
    # Duas provas ao mesmo tempo dividiriam o projeto do Compose e uma apagaria a outra.
    lock = Path(tempfile.gettempdir(), f"{config['project']}.lock").open("w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        logger.error("Já há uma prova desta missão rodando.")
        return 2
    runner = Runner(config["project"], config["env"])
    results: list[Result] = []
    for case in cases:
        for attempt in range(1, args.repetir + 1):
            result = runner.run(case)
            results.append(result)
            failed = [line for line in result.lines if line.startswith("[FALHOU]")]
            logger.info(
                "%s %-22s execução %s: saída %s (esperado %s) em %.0f s",
                "ok  " if result.ok else "ERRO", case.id, attempt, result.exit_code, case.expect, result.seconds,
            )
            for line in failed or ([] if result.ok else result.lines[-12:]):
                logger.info("       %s", line)
            if args.json:
                args.json.write_text(json.dumps(
                    [{"case": r.case, "expect": r.expect, "exit": r.exit_code, "lines": r.lines} for r in results],
                    ensure_ascii=False, indent=1,
                ))
    wrong = sum(1 for r in results if not r.ok)
    logger.info("%s execuções, %s com veredito diferente do esperado", len(results), wrong)
    return 1 if wrong else 0


if __name__ == "__main__":
    raise SystemExit(main())
