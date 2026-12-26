"""Configuração do módulo. Caminhos relativos ao diretório de execução, nunca a `__file__`."""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Settings:
    """Valores de configuração do módulo."""

    scenarios_dir: Path = Path("oncall_review/scenarios")
    frontend_dir: Path = Path("oncall_review/frontend/dist")
