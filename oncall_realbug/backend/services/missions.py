"""Missões: carga e validação do conteúdo, pacote para baixar e liberação da explicação."""

import gzip
import io
import tarfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import yaml
from pydantic import BaseModel, ValidationError

from oncall_realbug.backend.domain.mission import Debrief, Mission

# Data fixa dos arquivos no pacote: o mesmo conteúdo gera sempre os mesmos bytes.
_ARCHIVE_MTIME = 1_735_689_600


class ContentError(Exception):
    """Conteúdo de missão inválido; a mensagem diz o arquivo e o que corrigir."""


class MissionNotFound(Exception):
    """Não há missão com esse id."""


class InvalidCode(Exception):
    """O código de encerramento não é o da missão."""


@dataclass(frozen=True, slots=True)
class LoadedMission:
    """Missão pronta para servir: conteúdo, explicação e pacote já montado."""

    mission: Mission
    debrief: Debrief
    archive: bytes


class ArchiveBuilder:
    """Monta o `.tar.gz` que o jogador baixa, só com os arquivos da lista de permitidos."""

    @staticmethod
    def check(files: list[str], root: Path) -> list[str]:
        """Problemas da lista: fora de `missao/`, `.env*`, repetido ou inexistente."""
        errors: list[str] = []
        base = root.resolve()
        for name in files:
            parts = PurePosixPath(name).parts
            if PurePosixPath(name).is_absolute() or ".." in parts or "gabarito" in parts:
                errors.append(f"caminho não permitido em files: {name}")
            # A CLI de deploy nunca envia `.env*`: exigir um deles derrubaria a subida em produção.
            elif any(part.startswith(".env") for part in parts):
                errors.append(f"nome começando com .env não vai no deploy, renomeie: {name}")
            elif not (root / name).is_file():
                errors.append(f"arquivo de files não existe em missao/: {name}")
            # Um link simbólico poderia apontar para o gabarito.
            elif (root / name).resolve() != base.joinpath(*parts):
                errors.append(f"link simbólico não é permitido: {name}")
        if len(files) != len(set(files)):
            errors.append("arquivo repetido em files")
        return errors

    @staticmethod
    def build(folder_name: str, files: list[str], root: Path) -> bytes:
        """Pacote com tudo dentro de `folder_name/`, preservando a permissão de execução."""
        buffer = io.BytesIO()
        with gzip.GzipFile(fileobj=buffer, mode="wb", mtime=0) as compressed:
            with tarfile.open(fileobj=compressed, mode="w", format=tarfile.PAX_FORMAT) as archive:
                for name in sorted(files):
                    path = root / name
                    data = path.read_bytes()
                    info = tarfile.TarInfo(f"{folder_name}/{name}")
                    info.size = len(data)
                    info.mtime = _ARCHIVE_MTIME
                    info.mode = 0o755 if path.stat().st_mode & 0o100 else 0o644
                    archive.addfile(info, io.BytesIO(data))
        return buffer.getvalue()


class MissionLoader:
    """Lê `scenarios/<id>/`; qualquer problema impede a aplicação de subir."""

    @staticmethod
    def _read[Model: BaseModel](path: Path, model: type[Model]) -> Model:
        """YAML validado contra o modelo."""
        try:
            return model.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
        except (OSError, yaml.YAMLError, ValidationError) as error:
            raise ContentError(f"{path}: {error}") from error

    @staticmethod
    def load_one(folder: Path) -> LoadedMission:
        """Uma missão, com o pacote montado."""
        mission = MissionLoader._read(folder / "mission.yaml", Mission)
        debrief = MissionLoader._read(folder / "gabarito" / "gabarito.yaml", Debrief)
        root = folder / "missao"
        errors = ArchiveBuilder.check(mission.files, root)
        if mission.id != folder.name:
            errors.append(f"id '{mission.id}' diferente da pasta")
        for required in ("docker-compose.yml", "README.md"):
            if required not in mission.files:
                errors.append(f"files precisa incluir {required}")
        if errors:
            raise ContentError(f"{folder}: " + "; ".join(errors))
        archive = ArchiveBuilder.build(f"oncall-{mission.id}", mission.files, root)
        return LoadedMission(mission=mission, debrief=debrief, archive=archive)


class MissionCatalog:
    """Missões carregadas, na ordem em que aparecem."""

    def __init__(self, scenarios_dir: Path) -> None:
        """Carrega todas as pastas de `scenarios_dir`; nenhuma missão também é erro."""
        folders = sorted(path.parent for path in scenarios_dir.glob("*/mission.yaml"))
        if not folders:
            raise ContentError(f"nenhuma missão em {scenarios_dir}")
        loaded = sorted(
            (MissionLoader.load_one(folder) for folder in folders), key=lambda m: m.mission.order
        )
        self._missions = {item.mission.id: item for item in loaded}

    def all(self) -> list[LoadedMission]:
        """Todas, na ordem."""
        return list(self._missions.values())

    def get(self, mission_id: str) -> LoadedMission:
        """Uma missão; `MissionNotFound` se não existir."""
        try:
            return self._missions[mission_id]
        except KeyError:
            raise MissionNotFound(mission_id) from None

    def debrief(self, mission_id: str, code: str | None) -> Debrief:
        """A explicação. `code=None` é a desistência, já confirmada por quem chama."""
        loaded = self.get(mission_id)
        if code is not None and code.strip().upper() != loaded.debrief.code:
            raise InvalidCode(mission_id)
        return loaded.debrief
