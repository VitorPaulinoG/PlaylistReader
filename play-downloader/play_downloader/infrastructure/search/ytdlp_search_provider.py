"""Adapter `YtDlpSearchProvider` - implementação concreta do Port `SearchProvider`.

Réplica, com a assinatura adaptada às Entities desta reescrita
(`Track`/`Candidate`), da parte de BUSCA de
`playlist_downloader/services/downloaders/ytdlp_track_downloader.py`
(legado): `search_candidates`, `build_search_query`, `_build_search_command`,
`_extract_search_candidates`, `_build_error_message`,
`_build_runtime_args`/`_build_cookie_args`/`_detect_js_runtime`.

A parte de DOWNLOAD (`download`, `download_from_url`, `download_candidate`,
`resolve_target_path`) é responsabilidade de `YtDlpTrackDownloader`
(`infrastructure/downloaders/ytdlp_track_downloader.py`, task-015) — módulo
disjunto, implementado em paralelo a este. Os helpers de configuração de
runtime JS/cookies (`_build_runtime_args`, `_build_cookie_args`,
`_detect_js_runtime`) são deliberadamente duplicados como métodos privados
deste módulo, em vez de extraídos para um pacote `utils/` compartilhado fora
do padrão de diretórios de `docs/architecture.md` (YAGNI - cada adapter é
pequeno e autocontido).

`rank_candidates` é um pass-through fino para
`infrastructure/search/heuristic_scorer.rank_candidates` (task-013) - este
módulo não reimplementa nenhuma lógica de score.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass

from play_downloader.domain.entities.candidate import Candidate
from play_downloader.domain.entities.track import Track
from play_downloader.domain.errors.search_resolution_error import SearchResolutionError
from play_downloader.infrastructure.search import heuristic_scorer


def build_search_query(track: Track) -> str:
    """Monta a query de busca a partir de `track.search_terms()`.

    Réplica de `build_search_query` do legado: o primeiro termo (título) é
    envolvido em aspas duplas para favorecer correspondência exata na busca
    do `yt-dlp`/YouTube, e os termos são unidos por `" - "`.
    """
    search_terms = track.search_terms()
    quoted_terms = [f'"{search_terms[0]}"', *search_terms[1:]]
    return " - ".join(quoted_terms)


@dataclass(slots=True)
class YtDlpSearchProvider:
    """Implementação do Port `SearchProvider` via subprocess `yt-dlp`.

    `python_executable`/`js_runtime`/`cookies_from_browser` replicam as
    opções de configuração de `YtDlpTrackDownloader` (legado e task-015) -
    permitem apontar para um interpretador Python específico, forçar um
    runtime JS (`node`/`bun`/`deno`) ou usar cookies de um navegador
    instalado, sem depender apenas de variáveis de ambiente.
    """

    python_executable: str = sys.executable
    js_runtime: str | None = None
    cookies_from_browser: str | None = None

    def search_candidates(self, track: Track, candidate_count: int) -> list[Candidate]:
        """Busca até `candidate_count` candidatos externos para `track`.

        Executa `python -m yt_dlp --dump-json --no-playlist
        ytsearch{N}:{query}` via `subprocess.run` e converte cada linha JSON
        do stdout em um `Candidate` sem score calculado (`score=0.0`,
        `reasons=[]`). Levanta `SearchResolutionError` quando o comando
        falha OU quando retorna com sucesso mas sem nenhum candidato válido.
        """
        result = subprocess.run(
            self._build_search_command(track, candidate_count),
            capture_output=True,
            text=True,
        )
        candidates = self._extract_search_candidates(result.stdout)
        if candidates:
            return candidates
        if result.returncode != 0:
            stderr = self._build_error_message(result.stderr)
            raise SearchResolutionError(
                f"yt-dlp search failed for '{track.display_title}': {stderr}"
            )
        raise SearchResolutionError(
            f"yt-dlp search failed for '{track.display_title}': "
            "no valid candidates were returned."
        )

    def rank_candidates(self, track: Track, candidates: list[Candidate]) -> list[Candidate]:
        """Delega diretamente para `heuristic_scorer.rank_candidates`.

        Pass-through fino, sem lógica própria adicional - a heurística de
        score (DA-05) é exclusivamente responsabilidade de
        `infrastructure/search/heuristic_scorer.py` (task-013).
        """
        return heuristic_scorer.rank_candidates(track, candidates)

    def _build_search_command(self, track: Track, candidate_count: int) -> list[str]:
        return [
            self.python_executable,
            "-m",
            "yt_dlp",
            *self._build_runtime_args(),
            *self._build_cookie_args(),
            "--ignore-errors",
            "--no-abort-on-error",
            "--dump-json",
            "--no-playlist",
            f"ytsearch{candidate_count}:{build_search_query(track)}",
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
    def _build_error_message(stderr: str) -> str:
        message = stderr.strip() or "unknown yt-dlp error"
        if "No supported JavaScript runtime could be found" in message:
            message += (
                " Configure a runtime with YTDLP_JS_RUNTIME=node (or deno/bun), "
                "or install one of these runtimes on PATH."
            )
        if "Sign in to confirm your age" in message:
            message += (
                " Configure browser cookies with YTDLP_COOKIES_FROM_BROWSER=firefox "
                "(or another supported browser) if you need age-restricted videos."
            )
        return message

    @staticmethod
    def _extract_search_candidates(stdout: str) -> list[Candidate]:
        candidates: list[Candidate] = []
        for line in stdout.splitlines():
            line = line.strip()
            if not line:
                continue
            data = json.loads(line)
            webpage_url = data.get("webpage_url") or data.get("url")
            if not webpage_url:
                continue
            if not webpage_url.startswith(("http://", "https://")):
                webpage_url = f"https://www.youtube.com/watch?v={webpage_url}"
            candidates.append(
                Candidate(
                    title=data.get("title") or "",
                    url=webpage_url,
                    channel=data.get("channel") or "",
                    duration=data.get("duration") or 0,
                )
            )
        return candidates
