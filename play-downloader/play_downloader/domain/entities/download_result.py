"""Entity `DownloadResult` - resultado do processamento de uma `Track`.

Ver `docs/specs.md` Seção 2 (Entidade: DownloadResult) e DA-02 em
`agents/plan.md` (uso de `DownloadStatus` como Enum único em vez de múltiplos
booleanos do `TrackDownloadResult` legado).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from play_downloader.domain.entities.download_status import DownloadStatus
from play_downloader.domain.entities.track import Track


@dataclass(frozen=True, slots=True)
class DownloadResult:
    """Resultado final do processamento de uma `Track` por `AutomatedDownloadUseCase`.

    `output_path` é populado apenas quando `status == DownloadStatus.DOWNLOADED`
    e `error` apenas quando `status == DownloadStatus.FAILED` - esta invariante
    não é validada em `__post_init__` nesta Entity (é responsabilidade de quem
    constrói `DownloadResult`, tipicamente `AutomatedDownloadUseCase`, manter
    essa relação coerente).
    """

    track: Track
    status: DownloadStatus
    output_path: Path | None = None
    error: str | None = None
