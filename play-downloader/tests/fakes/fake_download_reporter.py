"""`FakeDownloadReporter` - implementação de teste do Port `DownloadReporter`.

Implementa estruturalmente (duck typing) o Port
`play_downloader.domain.ports.download_reporter.DownloadReporter`, registrando
todas as chamadas recebidas (notificações fire-and-forget e callbacks
bloqueantes) em listas/atributos públicos, e respondendo de forma
deterministica e configurável aos 2 callbacks bloqueantes
(`review_candidate`/`confirm_overwrite`) - simula o usuário clicando
Confirmar/Próximo/Pular/Substituir/Não-substituir/Sempre-substituir sem
nenhum mecanismo de `threading.Event`/UI real (essa parte é exclusivamente
responsabilidade de `WebviewDownloadReporter`, fora deste escopo - ver
docstring de `domain/ports/download_reporter.py`).

Diferente de `unittest.mock.Mock` genérico, este fake é determinístico e
explícito: cada resposta configurada em `review_responses`/
`overwrite_responses` é consumida em ordem, uma por chamada, e os testes
podem inspecionar exatamente o que foi pedido em cada chamada (track,
candidate_index, candidate, existing_path etc.) através das listas
`*_calls`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from play_downloader.domain.entities.candidate import Candidate
from play_downloader.domain.entities.overwrite_decision import OverwriteDecision
from play_downloader.domain.entities.review_action import ReviewAction
from play_downloader.domain.entities.track import Track

if TYPE_CHECKING:
    from play_downloader.application.automated_download.download_summary import (
        DownloadSummary,
    )
    from play_downloader.domain.entities.download_result import DownloadResult


@dataclass(slots=True)
class FakeDownloadReporter:
    """Reporter fake configurável: registra chamadas, responde de forma determinística.

    `review_responses`/`overwrite_responses` são consumidas em ordem (a
    N-ésima chamada a `review_candidate`/`confirm_overwrite` recebe o
    N-ésimo item da lista correspondente) - configurar uma lista mais curta
    que o número de chamadas esperadas levanta `IndexError`, sinalizando
    claramente um cenário de teste mal configurado.
    """

    review_responses: list[ReviewAction] = field(default_factory=list)
    overwrite_responses: list[OverwriteDecision] = field(default_factory=list)

    collection_started_calls: list[tuple[str, int]] = field(default_factory=list)
    track_started_calls: list[tuple[int, int, Track]] = field(default_factory=list)
    track_skipped_calls: list["DownloadResult"] = field(default_factory=list)
    track_downloaded_calls: list["DownloadResult"] = field(default_factory=list)
    track_failed_calls: list["DownloadResult"] = field(default_factory=list)
    track_unresolved_calls: list["DownloadResult"] = field(default_factory=list)
    collection_finished_calls: list["DownloadSummary"] = field(default_factory=list)
    review_candidate_calls: list[tuple[Track, int, int, Candidate]] = field(
        default_factory=list
    )
    confirm_overwrite_calls: list[tuple[Track, Path]] = field(default_factory=list)

    # --- 7 notificações fire-and-forget ---

    def on_collection_started(self, label: str, total_tracks: int) -> None:
        self.collection_started_calls.append((label, total_tracks))

    def on_track_started(self, index: int, total_tracks: int, track: Track) -> None:
        self.track_started_calls.append((index, total_tracks, track))

    def on_track_skipped(
        self, index: int, total_tracks: int, result: "DownloadResult"
    ) -> None:
        self.track_skipped_calls.append(result)

    def on_track_downloaded(
        self, index: int, total_tracks: int, result: "DownloadResult"
    ) -> None:
        self.track_downloaded_calls.append(result)

    def on_track_failed(
        self, index: int, total_tracks: int, result: "DownloadResult"
    ) -> None:
        self.track_failed_calls.append(result)

    def on_track_unresolved(
        self, index: int, total_tracks: int, result: "DownloadResult"
    ) -> None:
        self.track_unresolved_calls.append(result)

    def on_collection_finished(self, summary: "DownloadSummary") -> None:
        self.collection_finished_calls.append(summary)

    # --- 2 callbacks bloqueantes (aqui, síncronos e determinísticos) ---

    def review_candidate(
        self,
        track: Track,
        candidate_index: int,
        total_candidates: int,
        candidate: Candidate,
    ) -> ReviewAction:
        self.review_candidate_calls.append(
            (track, candidate_index, total_candidates, candidate)
        )
        index = len(self.review_candidate_calls) - 1
        return self.review_responses[index]

    def confirm_overwrite(self, track: Track, existing_path: Path) -> OverwriteDecision:
        self.confirm_overwrite_calls.append((track, existing_path))
        index = len(self.confirm_overwrite_calls) - 1
        return self.overwrite_responses[index]
