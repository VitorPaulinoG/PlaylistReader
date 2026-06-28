"""Caso de uso `AutomatedDownloadUseCase` - orquestra o Download Automatizado.

Reproduz fielmente a lógica já validada em
`playlist_downloader/services/playlist_download_service.py`
(`PlaylistDownloadService.run_playlist` + `_select_tracks` + `_process_track`
+ `_resolve_and_download` + `_download_after_manual_review`), adaptada ao
novo modelo de `AutomatedDownloadOptions`/Entities/Enums desta reescrita. Ver
DA-07, DA-08, DA-09, DA-10 em `agents/plan.md`, e a Fase 2 da Seção 6.

Este módulo nunca instancia nenhuma classe de `infrastructure/` (regra de
dependência de `docs/architecture.md` Seção 3) - todas as dependências
chegam via construtor (Ports de `domain/ports/`), incluindo os 3 writers de
relatório opcionais, cujos tipos concretos (`SkippedTracksWriter`,
`UnresolvedTracksWriter`, `FailedTracksWriter`, de `infrastructure/writers/`)
são referenciados apenas sob `typing.TYPE_CHECKING` para não criar um import
de Infrastructure em tempo de execução - a única coisa exigida deles aqui é
o método `write(output_dir, playlist_name, results) -> Path | None`
(duck typing, sem necessidade de um Protocol dedicado nesta sprint).

O DTO `DownloadArtifact` (`infrastructure/downloaders/download_artifact.py`)
só chega até este módulo como **valor de retorno** dos métodos do Port
`TrackDownloader` (`download`/`download_from_url`/`download_candidate`) -
nunca é instanciado aqui. Quando este caso de uso precisa representar
internamente "nenhum candidato aceitável foi encontrado" (sem nunca ter
chegado a chamar o `TrackDownloader`), usa o tipo interno `_Unresolved`
(definido neste módulo) em vez de construir um `DownloadArtifact` à mão.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Union

from play_downloader.application.automated_download.automated_download_options import (
    AutomatedDownloadOptions,
)
from play_downloader.application.automated_download.download_summary import (
    DownloadSummary,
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
from play_downloader.domain.ports.playlist_parser import PlaylistParser
from play_downloader.domain.ports.search_provider import SearchProvider
from play_downloader.domain.ports.track_downloader import TrackDownloader

if TYPE_CHECKING:
    from play_downloader.infrastructure.downloaders.download_artifact import (
        DownloadArtifact,
    )
    from play_downloader.infrastructure.writers.failed_tracks_writer import (
        FailedTracksWriter,
    )
    from play_downloader.infrastructure.writers.skipped_tracks_writer import (
        SkippedTracksWriter,
    )
    from play_downloader.infrastructure.writers.unresolved_tracks_writer import (
        UnresolvedTracksWriter,
    )

#: Score mínimo para um candidato ranqueado ser considerado "bom o
#: suficiente" no caminho `smart_search=True`/`review_search=False`.
#: Constante local desta camada de Application, replicando deliberadamente
#: `minimum_score=40` do legado (`choose_best_candidate`) sem importar a
#: constante equivalente de `infrastructure/search/heuristic_scorer.py`
#: (Application nunca instancia/importa Infrastructure - ver
#: `docs/details/forbidden-patterns.md`).
MINIMUM_SCORE = 40


@dataclass(frozen=True, slots=True)
class _Unresolved:
    """Representa "nenhum candidato aceitável foi encontrado" para uma faixa.

    Usado internamente por `_resolve_and_download`/`_download_after_manual_review`
    em vez de instanciar `DownloadArtifact` (DTO de `infrastructure/`) - este
    caso de uso nunca constrói esse tipo, apenas o recebe como retorno do
    Port `TrackDownloader` quando um download de fato ocorre.
    """

    message: str


@dataclass(frozen=True, slots=True)
class _UserSkipped:
    """Representa a escolha explícita do usuário de pular a faixa atual.

    Distinto de `_Unresolved`: aqui o usuário ativamente escolheu
    `ReviewAction.SKIP` no painel de Revisão (não é uma falha da heurística
    em encontrar um candidato). `domain/entities/download_status.py`
    documenta explicitamente que `ReviewAction.SKIP` deve resultar em
    `DownloadStatus.SKIPPED`, nunca `UNRESOLVED` - ver `_process_track`.
    """

    message: str


#: Resultado interno de uma tentativa de resolução: um `DownloadArtifact`
#: vindo de uma chamada real ao `TrackDownloader`, `_Unresolved` quando
#: nenhum candidato aceitável foi encontrado antes de chegar a chamar o
#: downloader, ou `_UserSkipped` quando o usuário escolheu pular via
#: `ReviewAction.SKIP`.
_ResolutionOutcome = Union["DownloadArtifact", _Unresolved, _UserSkipped]


@dataclass(slots=True)
class AutomatedDownloadUseCase:
    """Baixa uma playlist inteira a partir de um YAML (Download Automatizado).

    Recebe todas as dependências via construtor (Ports de `domain/ports/`),
    nunca instanciando nenhuma implementação concreta de `infrastructure/`.
    Os 3 writers de relatório são opcionais - quando omitidos, nenhum
    manifesto é escrito (réplica do comportamento de
    `PlaylistDownloadService`, DA-07).
    """

    parser: PlaylistParser
    downloader: TrackDownloader
    metadata_writer: MetadataWriter
    search_provider: SearchProvider
    reporter: DownloadReporter
    skipped_writer: "SkippedTracksWriter | None" = None
    unresolved_writer: "UnresolvedTracksWriter | None" = None
    failed_writer: "FailedTracksWriter | None" = None

    def execute(
        self,
        yaml_path: Path,
        output_dir: Path,
        options: AutomatedDownloadOptions,
    ) -> DownloadSummary:
        """Baixa as faixas selecionadas (paginação) do YAML em `yaml_path`.

        Réplica de `PlaylistDownloadService.run_playlist`: lê a playlist
        completa via `self.parser`, seleciona a página de faixas (DA-08) e
        delega o processamento sequencial a `_run_collection`.
        """
        playlist = self.parser.parse(yaml_path)
        selected_tracks = self._select_tracks(playlist.tracks, options)
        return self._run_collection(
            label=playlist.name,
            tracks=selected_tracks,
            output_dir=output_dir,
            options=options,
        )

    @staticmethod
    def _select_tracks(
        tracks: list[Track], options: AutomatedDownloadOptions
    ) -> list[Track]:
        """Aplica `page_offset`/`page_size` por fatiamento de lista (DA-08).

        Paginação nunca ocorre no parser - é responsabilidade exclusiva
        deste caso de uso, replicando `_select_tracks` do legado.
        """
        selected = tracks[options.page_offset :]
        if options.page_size is not None:
            selected = selected[: options.page_size]
        return selected

    def _run_collection(
        self,
        label: str,
        tracks: list[Track],
        output_dir: Path,
        options: AutomatedDownloadOptions,
    ) -> DownloadSummary:
        total_tracks = len(tracks)
        self.reporter.on_collection_started(label, total_tracks)

        results: list[DownloadResult] = []
        always_replace = False

        for index, track in enumerate(tracks, start=1):
            try:
                self.reporter.on_track_started(index, total_tracks, track)
                result, always_replace = self._process_track(
                    track=track,
                    output_dir=output_dir,
                    options=options,
                    always_replace=always_replace,
                )
            except KeyboardInterrupt:
                break
            results.append(result)
            self._notify_result(index, total_tracks, result)

        summary = self._build_summary(label, total_tracks, results, output_dir)
        self.reporter.on_collection_finished(summary)
        return summary

    def _notify_result(
        self, index: int, total_tracks: int, result: DownloadResult
    ) -> None:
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

        skipped_manifest_path = (
            self.skipped_writer.write(output_dir, label, results)
            if self.skipped_writer is not None and skipped_count > 0
            else None
        )
        unresolved_manifest_path = (
            self.unresolved_writer.write(output_dir, label, results)
            if self.unresolved_writer is not None and unresolved_count > 0
            else None
        )
        failed_manifest_path = (
            self.failed_writer.write(output_dir, label, results)
            if self.failed_writer is not None and failed_count > 0
            else None
        )

        return DownloadSummary(
            label=label,
            total_tracks=total_tracks,
            downloaded_count=downloaded_count,
            skipped_count=skipped_count,
            unresolved_count=unresolved_count,
            failed_count=failed_count,
            results=results,
            skipped_manifest_path=skipped_manifest_path,
            unresolved_manifest_path=unresolved_manifest_path,
            failed_manifest_path=failed_manifest_path,
        )

    def _process_track(
        self,
        track: Track,
        output_dir: Path,
        options: AutomatedDownloadOptions,
        always_replace: bool,
    ) -> tuple[DownloadResult, bool]:
        """Processa uma única `track`, capturando erros pontualmente.

        Réplica de `_process_download` do legado: `DownloadError`/
        `SearchResolutionError` levantados durante o processamento desta
        faixa resultam em `DownloadStatus.FAILED` apenas para ela, sem
        interromper as faixas seguintes (try/except por faixa). Já
        `KeyboardInterrupt` (abort cooperativo) propaga para o nível do
        loop principal, que decide encerrar a coleção preservando o estado
        parcial (AC-05).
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
        options: AutomatedDownloadOptions,
        always_replace: bool,
    ) -> tuple[bool | None, bool]:
        """Decide se o download desta faixa deve sobrescrever um arquivo existente.

        Retorna `(overwrite, always_replace)`. `overwrite is None` sinaliza
        que o usuário escolheu `OverwriteDecision.SKIP` - a faixa deve ser
        marcada como `DownloadStatus.SKIPPED` sem nenhuma tentativa de
        download (DA-09/AC-04).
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
        options: AutomatedDownloadOptions,
        overwrite: bool,
    ) -> _ResolutionOutcome:
        """Escolhe o caminho de resolução (sem heurística / smart / smart+review).

        Réplica de `_resolve_and_download` do legado, adaptada a
        `AutomatedDownloadOptions`.
        """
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

        Réplica de `_download_after_manual_review` do legado:
        `ReviewAction.DOWNLOAD` baixa o candidato atual e encerra a
        iteração; `NEXT` avança para o próximo candidato ranqueado sem
        baixar; `SKIP` encerra a iteração marcando a faixa como sem
        download; `ABORT` levanta `KeyboardInterrupt`, tratado no nível do
        loop principal de faixas (AC-05).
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
