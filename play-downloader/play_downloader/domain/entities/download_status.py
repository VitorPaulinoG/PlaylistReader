"""Enum `DownloadStatus` - resultado final do processamento de uma `Track`.

Substitui os 3 booleanos independentes (`success`/`skipped`/`unresolved`) do
`TrackDownloadResult` legado (`playlist_downloader/models/track_download_result.py`)
por um único `Enum` exaustivo, eliminando a possibilidade de estados
combinados inválidos (ex: `skipped=True` e `unresolved=True` simultâneos).
Ver DA-02 em `agents/plan.md` e `docs/specs.md` Seção 2 (`DownloadResult.status`).
"""

from __future__ import annotations

from enum import Enum


class DownloadStatus(Enum):
    """Resultado final do processamento de uma `Track` por `AutomatedDownloadUseCase`.

    - `DOWNLOADED`: a faixa foi baixada com sucesso.
    - `SKIPPED`: a faixa foi explicitamente pulada (ex: usuário escolheu
      `OverwriteDecision.SKIP` ou `ReviewAction.SKIP`), sem baixar.
    - `UNRESOLVED`: não foi possível encontrar um candidato aceitável para a
      faixa (ex: score abaixo do mínimo no modo smart search sem revisão).
    - `FAILED`: ocorreu um erro durante o processamento da faixa (ex:
      `DownloadError` levantado pelo `TrackDownloader`).
    """

    DOWNLOADED = "downloaded"
    SKIPPED = "skipped"
    UNRESOLVED = "unresolved"
    FAILED = "failed"
