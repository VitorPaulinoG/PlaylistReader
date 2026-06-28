"""Port `TrackDownloader` - contrato para download efetivo do áudio de uma `Track`.

Réplica, com a assinatura adaptada às Entities desta reescrita, do
comportamento de `playlist_downloader/services/downloaders/ytdlp_track_downloader.py`
(legado). A implementação concreta (`YtDlpTrackDownloader`, em
`infrastructure/downloaders/`) é responsável por toda a integração externa
(subprocess `yt-dlp`) - este Port descreve apenas o contrato abstrato.

Ver DA-05, DA-09, DA-10 e a Seção 5 ("Contratos dos Ports do Domínio") em
`agents/plan.md`.

Sobre `DownloadArtifact`: é um DTO interno de `infrastructure/`
(`infrastructure/downloaders/download_artifact.py`), deliberadamente **não**
uma Entity de `domain/` (carrega apenas o caminho do arquivo recém-baixado e
a URL de origem, irrelevante fora do adapter de download - ver Seção 5 do
plano). Este Port o referencia apenas como type hint de retorno, sob
`typing.TYPE_CHECKING`, para descrever o contrato que toda implementação
concreta de `TrackDownloader` deve cumprir - isso não viola a regra de
dependência de `docs/architecture.md` Seção 3 ("Domain nunca importa de
Infrastructure em tempo de execução"), pois o import só existe para análise
estática de tipos, nunca em runtime; nenhuma lógica de domínio instancia
`DownloadArtifact`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

from play_downloader.domain.entities.candidate import Candidate
from play_downloader.domain.entities.track import Track

if TYPE_CHECKING:
    from pathlib import Path

    from play_downloader.infrastructure.downloaders.download_artifact import (
        DownloadArtifact,
    )


class TrackDownloader(Protocol):
    """Baixa o áudio de uma `Track`, em uma das 4 formas suportadas.

    Implementações concretas levantam `DownloadError` (de `domain/errors/`)
    quando a operação de download falhar, convertendo qualquer exceção de
    biblioteca externa (ex: `subprocess.CalledProcessError`) antes de
    propagar (ver `docs/details/code-patterns.md`).
    """

    def resolve_target_path(self, track: Track, output_dir: Path) -> Path:
        """Calcula o caminho de destino final do arquivo de `track`.

        Operação **pura**, sem I/O de rede nem de disco (não checa
        `Path.exists`, não cria diretórios) - usada por
        `AutomatedDownloadUseCase` para detectar conflito de arquivo
        existente antes de decidir se chama `reporter.confirm_overwrite`
        (DA-09/DA-10).
        """
        ...

    def download(
        self,
        track: Track,
        output_dir: Path,
        overwrite: bool = False,
    ) -> DownloadArtifact:
        """Baixa `track` via busca simples (equivalente a `ytsearch1:`).

        Caminho usado quando nenhuma heurística de busca (`smart_search`)
        está ativa.
        """
        ...

    def download_from_url(
        self,
        track: Track,
        url: str,
        output_dir: Path,
        overwrite: bool = False,
    ) -> DownloadArtifact:
        """Baixa `track` a partir de uma `url` já conhecida.

        Não utilizado pelo fluxo de Download Automatizado desta sprint, mas
        faz parte do contrato compartilhado do Port - será o caminho
        principal do futuro Download Manual.
        """
        ...

    def download_candidate(
        self,
        track: Track,
        candidate: Candidate,
        output_dir: Path,
        overwrite: bool = False,
    ) -> DownloadArtifact:
        """Baixa `track` a partir de um `Candidate` já selecionado/confirmado.

        Usado após a heurística de busca (`smart_search=True`) ter
        escolhido (ou o usuário ter confirmado, no fluxo de revisão) o
        candidato a baixar.
        """
        ...
