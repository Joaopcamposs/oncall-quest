"""Localização do repositório e dos módulos, para os testes que olham os arquivos."""

from pathlib import Path


class Repo:
    """Raiz do repositório e módulos achados pelas pastas `oncall_*`."""

    ROOT = Path(__file__).resolve().parents[2]

    @staticmethod
    def modules() -> list[str]:
        """Nome de cada pasta de módulo, sem lista fixa: módulo novo entra sozinho."""
        return sorted(path.parent.name for path in Repo.ROOT.glob("oncall_*/__init__.py"))

    @staticmethod
    def fake_builds(root: Path) -> None:
        """Cria um build mínimo nos fronts sem `dist`: a shell não depende do Node nos testes."""
        # Parte do módulo, não do front: sem build, o pacote do deploy não tem a pasta `frontend/`.
        for package in root.glob("oncall_*/__init__.py"):
            front = package.parent / "frontend"
            assets = front / "dist" / "assets"
            if assets.is_dir():
                continue
            assets.mkdir(parents=True)
            (front / "dist" / "index.html").write_text("<html><body>front</body></html>")
