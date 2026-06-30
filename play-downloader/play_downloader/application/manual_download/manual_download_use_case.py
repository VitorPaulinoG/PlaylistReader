"""Caso de uso `ManualDownloadUseCase` — orquestra o Download Manual.

Baseado em `AutomatedDownloadUseCase`
(`play_downloader/application/automated_download/automated_download_use_case.py`),
simplificado para processar uma única `Track` construída a partir dos campos
do formulário da UI (sem parsing de YAML), retornando o mesmo `DownloadSummary`
já usado no Download Automatizado.

Diferença semântica crítica em relação ao `AutomatedDownloadUseCase`:
`_resolve_and_download` verifica `track.source_url` antes de qualquer lógica
de busca (BR-020) — se definida, chama `downloader.download_from_url`
imediatamente sem consultar `options.smart_search` nem `search_provider`.

Este módulo nunca instancia nenhuma classe de `infrastructure/` (regra de
dependência de `docs/architecture.md` Seção 3). Não há parser nem writers
de manifesto (sem skipped/unresolved/failed writers) — Download Manual
não produz manifests de relatório.

**Cross-feature import documentado:** `DownloadSummary` é importado de
`play_downloader.application.automated_download.download_summary`. É um
cross-feature import dentro da camada Application — tecnicamente aceitável
(sem violação de `docs/architecture.md`, que não proíbe imports entre módulos
da mesma camada), mas cria acoplamento desnecessário entre features. A
refatoração para `application/download_summary.py` (shared) está planejada
para Sprint 3 — ver `agents/plan.md` Seção 3.

**Não há classe base entre `ManualDownloadUseCase` e
`AutomatedDownloadUseCase`** — duplicação deliberada conforme
`docs/architecture.md` ("um use case por feature"). Métodos privados
duplicados referenciam a origem nesta docstring.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Union

from play_downloader.application.automated_download.download_summary import (
    DownloadSummary,
)
from play_downloader.application.manual_download.manual_download_options import (
    ManualDownloadOptions,
)
from play_downloader.domain.entities.candidate import Candidate
from play_downloader.domain.entities.download_result import DownloadResult
from play_downloader.domain.entities.download_status import DownloadStatus
from play_downloader.domain.entities.overwrite_decision import OverwriteDecision
from play_downloader.domain.entities.review_action import ReviewAction
from play_downloader.domain.entities.track import Track
from play_downloader.domain.errors.download_error import DownloadError
from play_downloader.domain.errors.search_resolution_error import SearchResolutionError
from play_downloader.domain.ports.download_reporter import DownloadReporter
from play_downloader.domain.ports.metadata_writer import MetadataWriter
from play_downloader.domain.ports.search_provider import SearchProvider
from play_downloader.domain.ports.track_downloader import TrackDownloader

if TYPE_CHECKING:
    from play_downloader.infrastructure.downloaders.download_artifact import (
        DownloadArtifact,
    )

#: Score mínimo para um candidato ranqueado ser considerado "bom o
#: suficiente" no caminho `smart_search=True`/`review_search=False`.
#: Replicado de `AutomatedDownloadUseCase` deliberadamente — Application
#: nunca importa de Infrastructure (ver `docs/details/forbidden-patterns.md`).
MINIMUM_SCORE = 40


@dataclass(frozen=True, slots=True)
class _Unresolved:
    """Representa "nenhum candidato aceitável foi encontrado" para a faixa.

    Réplica de `_Unresolved` em `AutomatedDownloadUseCase` — duplicado
    deliberadamente (sem classe base) conforme `docs/architecture.md`.
    """

    message: str


@dataclass(frozen=True, slots=True)
class _UserSkipped:
    """Representa a escolha explícita do usuário de pular a faixa atual.

    Distinto de `_Unresolved`: aqui o usuário ativamente escolheu
    `ReviewAction.SKIP` no painel de Revisão (AC-10 — resulta em
    `DownloadStatus.SKIPPED`, nunca `UNRESOLVED`). Réplica de
    `_UserSkipped` em `AutomatedDownloadUseCase`.
    """

    message: str


#: Resultado interno de uma tentativa de resolução: `DownloadArtifact`
#: de uma chamada real ao `TrackDownloader`, `_Unresolved` quando nenhum
#: candidato aceitável foi encontrado antes de chamar o downloader, ou
#: `_UserSkipped` quando o usuário escolheu pular via `ReviewAction.SKIP`.
_ResolutionOutcome = Union["DownloadArtifact", _Unresolved, _UserSkipped]


@dataclass(slots=True)
class ManualDownloadUseCase:
    """Baixa uma única `Track` construída a partir do formulário da UI (Download Manual).

    Recebe todas as dependências via construtor (Ports de `domain/ports/`),
    nunca instanciando nenhuma implementação concreta de `infrastructure/`.
    Não há parser (sem YAML) nem writers de manifesto (sem relatórios de
    skipped/unresolved/failed).

    Diferença crítica em relação a `AutomatedDownloadUseCase`: quando
    `track.source_url` está definida, `_resolve_and_download` baixa
    imediatamente via `downloader.download_from_url`, sem consultar
    `options.smart_search` nem `search_provider` (BR-020).
    """

    downloader: TrackDownloader
    metadata_writer: MetadataWriter
    search_provider: SearchProvider
    reporter: DownloadReporter

    def execute(
        self,
        track: Track,
        output_dir: Path,
        options: ManualDownloadOptions,
    ) -> DownloadSummary:
        """Baixa a faixa `track` para `output_dir` com as `options` fornecidas.

        Fluxo: notifica início da coleção (total=1), tenta processar a
        faixa única, trata abort cooperativo via `KeyboardInterrupt` (passa
        silenciosamente para retornar `results=[]`), notifica fim e retorna
        `DownloadSummary`.
        """
        self.reporter.on_collection_started(track.display_title, 1)

        results: list[DownloadResult] = []

        try:
            self.reporter.on_track_started(1, 1, track)
            result, _ = self._process_track(
                track=track,
                output_dir=output_dir,
                options=options,
                always_replace=False,
            )
        except KeyboardInterrupt:
            pass
        else:
            results.append(result)
            self._notify_result(1, 1, result)

        summary = self._build_summary(track.display_title, 1, results, output_dir)
        self.reporter.on_collection_finished(summary)
        return summary

    def _notify_result(
        self, index: int, total_tracks: int, result: DownloadResult
    ) -> None:
        """Réplica de `AutomatedDownloadUseCase._notify_result`."""
        if result.status is DownloadStatus.DOWNLOADED:
            self.reporter.on_track_downloaded(index, total_tracks, result)
        elif result.status is DownloadStatus.SKIPPED:
            self.reporter.on_track_skipped(index, total_tracks, result)
        elif result.status is DownloadStatus.UNRESOLVED:
            self.reporter.on_track_unresolved(index, total_tracks, result)
        else:
            self.reporter.on_track_failed(index, total_tracks, result)

    def _build_summary(
        self,
        label: str,
        total_tracks: int,
        results: list[DownloadResult],
        output_dir: Path,
    ) -> DownloadSummary:
        """Réplica de `AutomatedDownloadUseCase._build_summary`, sem writers.

        Os campos `skipped_manifest_path`, `unresolved_manifest_path` e
        `failed_manifest_path` são sempre `None` — Download Manual não
        produz manifests de relatório.
        """
        downloaded_count = sum(
            1 for result in results if result.status is DownloadStatus.DOWNLOADED
        )
        skipped_count = sum(
            1 for result in results if result.status is DownloadStatus.SKIPPED
        )
        unresolved_count = sum(
            1 for result in results if result.status is DownloadStatus.UNRESOLVED
        )
        failed_count = sum(
            1 for result in results if result.status is DownloadStatus.FAILED
        )

        return DownloadSummary(
            label=label,
            total_tracks=total_tracks,
            downloaded_count=downloaded_count,
            skipped_count=skipped_count,
            unresolved_count=unresolved_count,
            failed_count=failed_count,
            results=results,
        )

    def _process_track(
        self,
        track: Track,
        output_dir: Path,
        options: ManualDownloadOptions,
        always_replace: bool,
    ) -> tuple[DownloadResult, bool]:
        """Processa a faixa única, capturando erros pontualmente.

        Réplica de `AutomatedDownloadUseCase._process_track` adaptada para
        `ManualDownloadOptions`. `DownloadError`/`SearchResolutionError`
        resultam em `DownloadStatus.FAILED` apenas para esta faixa;
        `KeyboardInterrupt` (abort cooperativo) propaga para `execute()`.
        """
        try:
            overwrite, always_replace = self._resolve_overwrite(
                track=track,
                output_dir=output_dir,
                options=options,
                always_replace=always_replace,
            )
            if overwrite is None:
                return (
                    DownloadResult(track=track, status=DownloadStatus.SKIPPED),
                    always_replace,
                )

            outcome = self._resolve_and_download(track, output_dir, options, overwrite)

            if isinstance(outcome, _UserSkipped):
                return (
                    DownloadResult(
                        track=track,
                        status=DownloadStatus.SKIPPED,
                        error=outcome.message,
                    ),
                    always_replace,
                )

            if isinstance(outcome, _Unresolved):
                return (
                    DownloadResult(
                        track=track,
                        status=DownloadStatus.UNRESOLVED,
                        error=outcome.message,
                    ),
                    always_replace,
                )

            artifact = outcome
            if artifact.skipped:
                return (
                    DownloadResult(
                        track=track,
                        status=DownloadStatus.SKIPPED,
                        output_path=artifact.filepath,
                    ),
                    always_replace,
                )

            if artifact.filepath is None:
                message = artifact.source_url or "No suitable video was found."
                return (
                    DownloadResult(
                        track=track, status=DownloadStatus.UNRESOLVED, error=message
                    ),
                    always_replace,
                )

            self.metadata_writer.write(artifact.filepath, track)
        except (DownloadError, SearchResolutionError) as error:
            return (
                DownloadResult(
                    track=track, status=DownloadStatus.FAILED, error=str(error)
                ),
                always_replace,
            )

        return (
            DownloadResult(
                track=track,
                status=DownloadStatus.DOWNLOADED,
                output_path=artifact.filepath,
            ),
            always_replace,
        )

    def _resolve_overwrite(
        self,
        track: Track,
        output_dir: Path,
        options: ManualDownloadOptions,
        always_replace: bool,
    ) -> tuple[bool | None, bool]:
        """Decide se o download desta faixa deve sobrescrever um arquivo existente.

        Réplica de `AutomatedDownloadUseCase._resolve_overwrite` adaptada para
        `ManualDownloadOptions`. Retorna `(overwrite, always_replace)`.
        `overwrite is None` sinaliza `OverwriteDecision.SKIP` — a faixa
        deve ser marcada como `DownloadStatus.SKIPPED` sem tentativa de
        download.
        """
        if options.overwrite or always_replace:
            return True, always_replace

        target_path = self.downloader.resolve_target_path(track, output_dir)
        if not target_path.exists():
            return False, always_replace

        decision = self.reporter.confirm_overwrite(track, target_path)
        if decision is OverwriteDecision.REPLACE_ALWAYS:
            return True, True
        if decision is OverwriteDecision.SKIP:
            return None, always_replace
        return True, always_replace

    def _resolve_and_download(
        self,
        track: Track,
        output_dir: Path,
        options: ManualDownloadOptions,
        overwrite: bool,
    ) -> _ResolutionOutcome:
        """Escolhe o caminho de resolução para a faixa.

        Réplica de `AutomatedDownloadUseCase._resolve_and_download`, com uma
        diferença crítica: se `track.source_url` está definida, chama
        `downloader.download_from_url` imediatamente sem consultar
        `options.smart_search` nem `search_provider` (BR-020).
        """
        # BR-020: URL direta → download imediato, sem busca.
        if track.source_url:
            return self.downloader.download_from_url(
                track, track.source_url, output_dir, overwrite=overwrite
            )

        # Sem URL: lógica idêntica à de AutomatedDownloadUseCase.
        if not options.smart_search:
            return self.downloader.download(track, output_dir, overwrite=overwrite)

        candidates = self.search_provider.search_candidates(
            track, options.candidate_count
        )
        if not candidates:
            return _Unresolved("No candidates were returned by the search API.")

        ranked_candidates = self.search_provider.rank_candidates(track, candidates)

        if options.review_search:
            return self._download_after_manual_review(
                track, ranked_candidates, output_dir, overwrite
            )

        return self._download_best_candidate(
            track, ranked_candidates, output_dir, overwrite, options.candidate_count
        )

    def _download_best_candidate(
        self,
        track: Track,
        ranked_candidates: list[Candidate],
        output_dir: Path,
        overwrite: bool,
        candidate_count: int,
    ) -> _ResolutionOutcome:
        """Réplica de `AutomatedDownloadUseCase._download_best_candidate`."""
        best_candidate = ranked_candidates[0]
        if best_candidate.score < MINIMUM_SCORE:
            return _Unresolved(
                f"No suitable video was found among the top {candidate_count} candidates."
            )
        return self.downloader.download_candidate(
            track=track,
            candidate=best_candidate,
            output_dir=output_dir,
            overwrite=overwrite,
        )

    def _download_after_manual_review(
        self,
        track: Track,
        ranked_candidates: list[Candidate],
        output_dir: Path,
        overwrite: bool,
    ) -> _ResolutionOutcome:
        """Itera os candidatos ranqueados, bloqueando em `reporter.review_candidate`.

        Réplica de `AutomatedDownloadUseCase._download_after_manual_review`:
        `ReviewAction.DOWNLOAD` baixa o candidato atual e encerra;
        `NEXT` avança para o próximo candidato ranqueado sem baixar;
        `SKIP` encerra marcando a faixa como pulada (AC-10: resulta em
        `DownloadStatus.SKIPPED`, nunca `UNRESOLVED`); `ABORT` levanta
        `KeyboardInterrupt`, tratado em `execute()`.
        """
        total_candidates = len(ranked_candidates)
        for candidate_index, candidate in enumerate(ranked_candidates, start=1):
            action = self.reporter.review_candidate(
                track=track,
                candidate_index=candidate_index,
                total_candidates=total_candidates,
                candidate=candidate,
            )
            if action is ReviewAction.DOWNLOAD:
                return self.downloader.download_candidate(
                    track=track,
                    candidate=candidate,
                    output_dir=output_dir,
                    overwrite=overwrite,
                )
            if action is ReviewAction.SKIP:
                return _UserSkipped(
                    f"Track skipped by user after reviewing {candidate_index} candidate(s)."
                )
            if action is ReviewAction.ABORT:
                raise KeyboardInterrupt()
            # ReviewAction.NEXT: continua para o próximo candidato ranqueado.

        return _Unresolved(
            f"No suitable video was confirmed among the top {total_candidates} candidates."
        )
