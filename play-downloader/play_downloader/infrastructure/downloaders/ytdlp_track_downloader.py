"""Implementação concreta do Port `TrackDownloader` via subprocess `yt-dlp`.

Réplica, com a assinatura adaptada às Entities desta reescrita, do
comportamento de
`playlist_downloader/services/downloaders/ytdlp_track_downloader.py`
(legado) — apenas a parte de DOWNLOAD (`download`, `download_from_url`,
`download_candidate`, `sanitize_filename`, `_move_to_track_name`). A parte de
BUSCA (`search_candidates`) é responsabilidade de `YtDlpSearchProvider`
(`infrastructure/search/ytdlp_search_provider.py`, task-014).

Ver DA-10 em `agents/plan.md` e a Seção 5 ("Contratos dos Ports do
Domínio"). `resolve_target_path` é deliberadamente uma função PURA — sem
nenhum I/O (nem `Path.exists`, nem `mkdir`) — usada por
`AutomatedDownloadUseCase` para detectar conflito de arquivo existente
*antes* de decidir se chama `reporter.confirm_overwrite(...)` (DA-09).

Como otimização replicada do legado, `download_from_url`/`download_candidate`
checam `target_path.exists()` e, quando `overwrite=False`, retornam
`DownloadArtifact(filepath=target_path, skipped=True)` imediatamente, sem
executar nenhum subprocess — essa checagem é apenas uma guarda de segurança
adicional (defesa em profundidade); a decisão interativa de sobrescrever ou
não já deveria ter sido tomada por `AutomatedDownloadUseCase` via
`reporter.confirm_overwrite(...)` antes de chegar aqui.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from play_downloader.domain.entities.candidate import Candidate
from play_downloader.domain.entities.track import Track
from play_downloader.domain.errors.download_error import DownloadError
from play_downloader.infrastructure.downloaders.download_artifact import (
    DownloadArtifact,
)


def build_search_query(track: Track) -> str:
    """Monta a query de busca simples (`ytsearch1:`) para `track`.

    Réplica de `build_search_query` do legado: o título é envolvido em
    aspas para favorecer correspondência exata no provedor de busca, os
    demais termos (`Track.search_terms()`) são concatenados com `" - "`.
    """
    search_terms = track.search_terms()
    search_terms[0] = '"{}"'.format(search_terms[0])
    return " - ".join(search_terms)


def sanitize_filename(name: str) -> str:
    """Remove caracteres inválidos em nomes de arquivo nos SOs suportados.

    Réplica idêntica de `sanitize_filename` do legado.
    """
    for char in '<>:"/\\|?*':
        name = name.replace(char, "")
    return name.strip()


@dataclass(slots=True)
class YtDlpTrackDownloader:
    """Baixa o áudio de uma `Track` via subprocess `python -m yt_dlp`.

    Campos de configuração idênticos a `YtDlpSearchProvider` (task-014) —
    `js_runtime`/`cookies_from_browser` afetam tanto busca quanto download,
    pois ambos exigem o mesmo runtime JS/cookies do navegador para evitar
    falhas do `yt-dlp` (runtime JS ausente, vídeos com restrição de idade).
    """

    python_executable: str = sys.executable
    js_runtime: str | None = None
    cookies_from_browser: str | None = None

    def resolve_target_path(self, track: Track, output_dir: Path) -> Path:
        """Calcula o caminho de destino final do arquivo de `track`.

        Operação **pura**: nenhum I/O de rede ou de disco (não checa
        `Path.exists`, não cria diretórios) — usada por
        `AutomatedDownloadUseCase` para detectar conflito de arquivo
        existente antes de chamar `reporter.confirm_overwrite` (DA-10).
        """
        return output_dir / f"{sanitize_filename(track.display_title)}.mp3"

    def download(
        self,
        track: Track,
        output_dir: Path,
        overwrite: bool = False,
    ) -> DownloadArtifact:
        """Baixa `track` via busca simples (equivalente a `ytsearch1:`)."""
        return self.download_from_url(
            track=track,
            url=f"ytsearch1:{build_search_query(track)}",
            output_dir=output_dir,
            overwrite=overwrite,
        )

    def download_from_url(
        self,
        track: Track,
        url: str,
        output_dir: Path,
        overwrite: bool = False,
    ) -> DownloadArtifact:
        """Baixa `track` a partir de uma `url` já conhecida."""
        output_dir.mkdir(parents=True, exist_ok=True)
        target_path = self.resolve_target_path(track, output_dir)

        if target_path.exists() and not overwrite:
            return DownloadArtifact(filepath=target_path, skipped=True)

        result = subprocess.run(
            self._build_download_url_command(output_dir, url),
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            stderr = result.stderr.strip()
            raise DownloadError(
                f"yt-dlp failed for '{track.display_title}': {stderr}"
            )

        artifact = self._extract_download_artifact(result.stdout, track)
        final_path = self._move_to_track_name(
            artifact.filepath, output_dir, track, overwrite
        )
        return DownloadArtifact(
            filepath=final_path, source_url=artifact.source_url or url
        )

    def download_candidate(
        self,
        track: Track,
        candidate: Candidate,
        output_dir: Path,
        overwrite: bool = False,
    ) -> DownloadArtifact:
        """Baixa `track` a partir de um `Candidate` já selecionado/confirmado."""
        return self.download_from_url(
            track=track,
            url=candidate.url,
            output_dir=output_dir,
            overwrite=overwrite,
        )

    def _build_download_url_command(self, output_dir: Path, url: str) -> list[str]:
        return [
            self.python_executable,
            "-m",
            "yt_dlp",
            *self._build_runtime_args(),
            *self._build_cookie_args(),
            "--extract-audio",
            "--audio-format",
            "mp3",
            "--audio-quality",
            "0",
            "-o",
            str(output_dir / "%(id)s.%(ext)s"),
            "--no-playlist",
            "--print",
            "webpage_url",
            "--print",
            "after_move:filepath",
            url,
        ]

    def _build_runtime_args(self) -> list[str]:
        runtime = self.js_runtime or os.getenv("YTDLP_JS_RUNTIME") or self._detect_js_runtime()
        if not runtime:
            return []
        return ["--js-runtimes", runtime]

    def _build_cookie_args(self) -> list[str]:
        browser = self.cookies_from_browser or os.getenv("YTDLP_COOKIES_FROM_BROWSER")
        if not browser:
            return []
        return ["--cookies-from-browser", browser]

    @staticmethod
    def _detect_js_runtime() -> str | None:
        for runtime in ("node", "bun", "deno"):
            if shutil.which(runtime):
                return runtime
        return None

    @staticmethod
    def _extract_download_artifact(stdout: str, track: Track) -> DownloadArtifact:
        source_url: str | None = None
        filepath: Path | None = None

        for line in (line.strip() for line in stdout.splitlines() if line.strip()):
            if line.startswith(("http://", "https://")):
                source_url = line
                continue

            candidate_path = Path(line)
            if candidate_path.is_file():
                filepath = candidate_path

        if filepath is None:
            raise DownloadError(
                f"Unexpected yt-dlp output for '{track.display_title}': {stdout}"
            )
        return DownloadArtifact(filepath=filepath, source_url=source_url)

    @staticmethod
    def _move_to_track_name(
        source_path: Path,
        output_dir: Path,
        track: Track,
        overwrite: bool,
    ) -> Path:
        desired_name = sanitize_filename(track.display_title)
        destination = output_dir / f"{desired_name}.mp3"
        if source_path == destination:
            return source_path

        if overwrite:
            if destination.exists():
                destination.unlink()
            source_path.replace(destination)
            return destination

        counter = 2
        while destination.exists():
            destination = output_dir / f"{desired_name} ({counter}).mp3"
            counter += 1

        source_path.rename(destination)
        return destination
