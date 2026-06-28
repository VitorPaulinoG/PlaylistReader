"""Enum `OverwriteDecision` - decisão do usuário ao confirmar sobrescrita de arquivo.

Resposta do callback bloqueante `DownloadReporter.confirm_overwrite` (ver
DA-09 em `agents/plan.md`), acionado quando `TrackDownloader.resolve_target_path`
aponta para um arquivo já existente e `AutomatedDownloadOptions.overwrite` é
`False`.
"""

from __future__ import annotations

from enum import Enum


class OverwriteDecision(Enum):
    """Decisão do usuário diante de um conflito de arquivo já existente.

    - `REPLACE`: sobrescreve o arquivo existente apenas para esta faixa.
    - `SKIP`: mantém o arquivo existente e marca a faixa como
      `DownloadStatus.SKIPPED`, sem baixar.
    - `REPLACE_ALWAYS`: sobrescreve esta e todas as próximas ocorrências de
      conflito na mesma execução de `AutomatedDownloadUseCase.execute(...)`,
      sem novo round-trip ao `DownloadReporter` (replica AC-04).
    """

    REPLACE = "replace"
    SKIP = "skip"
    REPLACE_ALWAYS = "replace_always"
