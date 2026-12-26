"""Cálculo de diff unificado entre `base/` e `head/` e mapeamento de linhas."""

import difflib
import re
from pathlib import Path

from oncall_review.backend.domain.scenario import (
    DiffHunk,
    DiffLine,
    DiffLineKind,
    FileStatus,
    ScenarioFile,
)

HUNK_HEADER = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
LANGUAGE_BY_SUFFIX: dict[str, str] = {
    ".py": "python",
    ".sql": "sql",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".json": "json",
    ".toml": "toml",
    ".md": "markdown",
    ".txt": "text",
}


class DiffBuilder:
    """Gera arquivos estruturados de diff a partir das pastas `base/` e `head/`."""

    @staticmethod
    def language_for(rel_path: str) -> str:
        """Linguagem de realce inferida pela extensão do arquivo."""
        return LANGUAGE_BY_SUFFIX.get(Path(rel_path).suffix.lower(), "text")

    @staticmethod
    def build_file(
        rel_path: str, base_content: str | None, head_content: str | None, context_lines: int = 3
    ) -> ScenarioFile:
        """Constrói o `ScenarioFile` com status, contagens e hunks estruturados."""
        base_text = "" if base_content is None else base_content.replace("\r\n", "\n")
        head_text = "" if head_content is None else head_content.replace("\r\n", "\n")
        language = DiffBuilder.language_for(rel_path)

        if base_content is None and head_content is not None:
            head_lines = head_text.splitlines()
            lines = tuple(
                DiffLine(kind=DiffLineKind.ADDED, old_line=None, new_line=idx, content=text)
                for idx, text in enumerate(head_lines, start=1)
            )
            hunks = (
                (
                    DiffHunk(
                        old_start=0,
                        old_count=0,
                        new_start=1,
                        new_count=len(head_lines),
                        lines=lines,
                    ),
                )
                if head_lines
                else ()
            )
            return ScenarioFile(
                path=rel_path,
                language=language,
                status=FileStatus.ADDED,
                additions=len(head_lines),
                deletions=0,
                hunks=hunks,
                base_content="",
                head_content=head_text,
            )

        if head_content is None and base_content is not None:
            base_lines = base_text.splitlines()
            lines = tuple(
                DiffLine(kind=DiffLineKind.REMOVED, old_line=idx, new_line=None, content=text)
                for idx, text in enumerate(base_lines, start=1)
            )
            hunks = (
                (
                    DiffHunk(
                        old_start=1,
                        old_count=len(base_lines),
                        new_start=0,
                        new_count=0,
                        lines=lines,
                    ),
                )
                if base_lines
                else ()
            )
            return ScenarioFile(
                path=rel_path,
                language=language,
                status=FileStatus.DELETED,
                additions=0,
                deletions=len(base_lines),
                hunks=hunks,
                base_content=base_text,
                head_content="",
            )

        if base_text == head_text:
            return ScenarioFile(
                path=rel_path,
                language=language,
                status=FileStatus.UNCHANGED,
                additions=0,
                deletions=0,
                hunks=(),
                base_content=base_text,
                head_content=head_text,
            )

        hunks = DiffBuilder._parse_unified(
            base_text.splitlines(), head_text.splitlines(), context_lines
        )
        additions = sum(
            1 for hunk in hunks for line in hunk.lines if line.kind == DiffLineKind.ADDED
        )
        deletions = sum(
            1 for hunk in hunks for line in hunk.lines if line.kind == DiffLineKind.REMOVED
        )
        return ScenarioFile(
            path=rel_path,
            language=language,
            status=FileStatus.MODIFIED,
            additions=additions,
            deletions=deletions,
            hunks=hunks,
            base_content=base_text,
            head_content=head_text,
        )

    @staticmethod
    def _parse_unified(
        base_lines: list[str], head_lines: list[str], context_lines: int
    ) -> tuple[DiffHunk, ...]:
        """Converte a saída de `difflib.unified_diff` em hunks com números de linha exatos."""
        raw = list(
            difflib.unified_diff(
                base_lines, head_lines, fromfile="a", tofile="b", n=context_lines, lineterm=""
            )
        )
        hunks: list[DiffHunk] = []
        current_header: tuple[int, int, int, int] | None = None
        current_lines: list[DiffLine] = []
        old_line = 0
        new_line = 0

        for entry in raw:
            if entry.startswith("---") or entry.startswith("+++"):
                continue
            match = HUNK_HEADER.match(entry)
            if match:
                if current_header is not None:
                    hunks.append(
                        DiffHunk(
                            old_start=current_header[0],
                            old_count=current_header[1],
                            new_start=current_header[2],
                            new_count=current_header[3],
                            lines=tuple(current_lines),
                        )
                    )
                old_start = int(match.group(1))
                old_count = int(match.group(2)) if match.group(2) is not None else 1
                new_start = int(match.group(3))
                new_count = int(match.group(4)) if match.group(4) is not None else 1
                current_header = (old_start, old_count, new_start, new_count)
                current_lines = []
                old_line = old_start
                new_line = new_start
                continue
            if current_header is None:
                continue
            if entry.startswith("+"):
                current_lines.append(
                    DiffLine(
                        kind=DiffLineKind.ADDED,
                        old_line=None,
                        new_line=new_line,
                        content=entry[1:],
                    )
                )
                new_line += 1
            elif entry.startswith("-"):
                current_lines.append(
                    DiffLine(
                        kind=DiffLineKind.REMOVED,
                        old_line=old_line,
                        new_line=None,
                        content=entry[1:],
                    )
                )
                old_line += 1
            elif entry.startswith(" "):
                current_lines.append(
                    DiffLine(
                        kind=DiffLineKind.CONTEXT,
                        old_line=old_line,
                        new_line=new_line,
                        content=entry[1:],
                    )
                )
                old_line += 1
                new_line += 1

        if current_header is not None:
            hunks.append(
                DiffHunk(
                    old_start=current_header[0],
                    old_count=current_header[1],
                    new_start=current_header[2],
                    new_count=current_header[3],
                    lines=tuple(current_lines),
                )
            )
        return tuple(hunks)
