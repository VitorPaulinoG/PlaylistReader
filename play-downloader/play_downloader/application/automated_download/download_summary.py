"""DTO `DownloadSummary` - resultado agregado de uma execução de `AutomatedDownloadUseCase`.

Vive deliberadamente em `application/automated_download/`, **não** em
`domain/entities/` (DA-07 em `agents/plan.md`): é um DTO de agregação
específico deste caso de uso, calculado a partir de `list[DownloadResult]`,
não um conceito de domínio compartilhado entre as 3 features de
`docs/specs.md`.

`domain/ports/download_reporter.py` referencia este tipo apenas sob
`typing.TYPE_CHECKING` (como tipo de retorno de `on_collection_finished`),
nunca em tempo de execução - é o único Port que aponta para um tipo de
`application/`.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from play_downloader.domain.entities.download_result import DownloadResult


@dataclass(frozen=True, slots=True)
class DownloadSummary:
    """Resumo final do processamento de uma coleção de faixas.

    `results` preserva todos os `DownloadResult` já processados até o
    momento em que a execução terminou normalmente ou foi interrompida por
    abort cooperativo (AC-05) - os 4 contadores refletem exatamente o que
    está em `results`, nunca o total original de faixas selecionadas.
    """

    label: str
    total_tracks: int
    downloaded_count: int
    skipped_count: int
    unresolved_count: int
    failed_count: int
    results: list[DownloadResult]
    skipped_manifest_path: Path | None = None
    unresolved_manifest_path: Path | None = None
    failed_manifest_path: Path | None = None
