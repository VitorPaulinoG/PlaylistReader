"""Caso de uso `ReviewPlaylistUseCase` — comparação YAML vs. diretório de áudio.

Compara as faixas declaradas em um arquivo YAML de playlist com os arquivos
de áudio presentes em um diretório de saída, identificando quais faixas ainda
não foram baixadas. Toda a lógica de scan é local a este módulo — o use case
não precisa de `TrackDownloader` (BR-031: feature somente leitura).

Algoritmo de matching (plan.md Q-01):
  1. Coletar stems dos arquivos de áudio em `output_dir` (extensões em
     `_AUDIO_EXTENSIONS`).
  2. Normalizar stems e título de cada Track com `_normalize()`:
     - Minúsculas → NFD → ASCII (ignorando erros) → substituição de
       não-alfanuméricos por espaço → colapso de espaços.
  3. Uma faixa é **encontrada** se `norm_title == norm_stem` ou
     `norm_title in norm_stem` (o critério `in` cobre o padrão
     `"01 - bohemian rhapsody"` → `norm_title = "bohemian rhapsody"`).

Fluxo de `execute()`:
  1. `parser.parse(yaml_path)` — PlaylistParseError propaga sem ser engolido.
  2. Validar `output_dir` (exists + is_dir) — DomainError se falhar.
  3. `_scan_audio_stems(output_dir)` — PermissionError convertido em DomainError.
  4. `reporter.on_review_started(playlist.name, len(playlist.tracks))`
  5. Construir `missing_tracks`.
  6. Construir `PlaylistReviewSummary`.
  7. `reporter.on_review_finished(summary)`.
  8. `return summary`.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from play_downloader.domain.errors.domain_error import DomainError

if TYPE_CHECKING:
    from play_downloader.domain.entities.track import Track
    from play_downloader.domain.ports.playlist_parser import PlaylistParser
    from play_downloader.domain.ports.review_reporter import ReviewReporter

    from play_downloader.application.review_playlist.playlist_review_summary import (
        PlaylistReviewSummary,
    )
    from play_downloader.application.review_playlist.review_playlist_options import (
        ReviewPlaylistOptions,
    )

# Extensões de arquivo de áudio reconhecidas pelo scanner.
_AUDIO_EXTENSIONS: frozenset[str] = frozenset(
    {".mp3", ".flac", ".m4a", ".ogg", ".wav", ".opus", ".aac"}
)


def _normalize(text: str) -> str:
    """Normaliza texto para comparação de nomes de arquivos vs. títulos de faixas.

    Pipeline:
      1. Minúsculas.
      2. Decomposição Unicode NFD (separa caractere base de diacrítico).
      3. Encode ASCII ignorando erros (remove diacríticos e chars não-ASCII).
      4. Decode ASCII → string Python pura em ASCII.
      5. Substitui qualquer char fora de [a-z0-9 ] por espaço.
      6. Colapsa múltiplos espaços contíguos; strip.

    Função de módulo (não método estático) para ser importável e testável
    diretamente nos testes de integração e unitários sem instanciar o use case.
    """
    nfd = unicodedata.normalize("NFD", text.lower())
    ascii_text = nfd.encode("ascii", "ignore").decode("ascii")
    cleaned = re.sub(r"[^a-z0-9 ]", " ", ascii_text)
    return " ".join(cleaned.split())


@dataclass(slots=True)
class ReviewPlaylistUseCase:
    """Compara faixas de uma playlist YAML com arquivos de áudio em um diretório.

    Recebe `PlaylistParser` e `ReviewReporter` via injeção de dependência —
    nunca instancia implementações concretas de Infrastructure (regra de
    dependência em `docs/architecture.md` Seção 3).

    Deve ser executado em `threading.Thread(daemon=True)` pela camada de API
    (`ReviewPlaylistApi`) — não bloqueia a thread principal do pywebview
    (antipadrão proibido em `docs/details/forbidden-patterns.md`).
    """

    parser: PlaylistParser
    reporter: ReviewReporter

    def execute(
        self,
        yaml_path: Path,
        output_dir: Path,
        options: ReviewPlaylistOptions,
    ) -> PlaylistReviewSummary:
        """Executa a revisão de playlist e retorna o resumo de faixas faltantes.

        Args:
            yaml_path: Caminho para o arquivo YAML de playlist.
            output_dir: Diretório com os arquivos de áudio já baixados.
            options: Opções de configuração da revisão (sem campos neste sprint).

        Returns:
            `PlaylistReviewSummary` com a lista de faixas não encontradas.

        Raises:
            PlaylistParseError: Quando `yaml_path` não existe ou é inválido.
            DomainError: Quando `output_dir` não existe, não é diretório ou
                há PermissionError ao ler seu conteúdo.
        """
        # Imports de runtime protegidos por TYPE_CHECKING — importados aqui
        # para evitar importação circular (domain ← application).
        from play_downloader.application.review_playlist.playlist_review_summary import (
            PlaylistReviewSummary,
        )

        # 1. Parse do YAML — PlaylistParseError propaga sem ser engolido.
        playlist = self.parser.parse(yaml_path)

        # 2. Validar output_dir antes de chamar reporter (AC-06 e plan.md §2.2).
        if not output_dir.exists() or not output_dir.is_dir():
            raise DomainError(
                f"Diretório de saída inválido ou inexistente: {output_dir}"
            )

        # 3. Scan dos stems de áudio — PermissionError convertido em DomainError.
        audio_stems = self._scan_audio_stems(output_dir)

        # 4. Notificar início da revisão (após validações, antes do matching).
        self.reporter.on_review_started(playlist.name, len(playlist.tracks))

        # 5. Identificar faixas sem correspondência no diretório.
        missing_tracks = [
            track
            for track in playlist.tracks
            if not self._has_match(track, audio_stems)
        ]

        # 6. Construir o resumo.
        summary = PlaylistReviewSummary(
            playlist_name=playlist.name,
            total_tracks=len(playlist.tracks),
            missing_tracks=missing_tracks,
        )

        # 7. Notificar conclusão bem-sucedida.
        self.reporter.on_review_finished(summary)

        return summary

    @staticmethod
    def _scan_audio_stems(output_dir: Path) -> frozenset[str]:
        """Coleta os stems normalizados de todos os arquivos de áudio em `output_dir`.

        Itera os entries de primeiro nível (não recursivo) de `output_dir`,
        filtra pelos que são arquivos com extensão em `_AUDIO_EXTENSIONS` e
        retorna um `frozenset` dos stems normalizados (nome sem extensão,
        processado por `_normalize`).

        Args:
            output_dir: Diretório a ser escaneado.

        Returns:
            `frozenset[str]` com os stems normalizados encontrados.

        Raises:
            DomainError: Quando há `PermissionError` ao iterar o diretório.
        """
        stems: set[str] = set()
        try:
            for entry in output_dir.iterdir():
                if entry.is_file() and entry.suffix.lower() in _AUDIO_EXTENSIONS:
                    stems.add(_normalize(entry.stem))
        except PermissionError as exc:
            raise DomainError(
                f"Sem permissão para ler o diretório: {output_dir}"
            ) from exc
        return frozenset(stems)

    @staticmethod
    def _has_match(track: Track, audio_stems: frozenset[str]) -> bool:
        """Verifica se `track` tem correspondência em `audio_stems`.

        Normaliza `track.title` e verifica:
          - Igualdade exata (`norm_title == stem`): cobre nomes como
            `"bohemian rhapsody"` para `"bohemian rhapsody.mp3"`.
          - Subcadeia (`norm_title in stem`): cobre nomes com prefixo de
            posição como `"01 - bohemian rhapsody"` onde
            `norm_title = "bohemian rhapsody"`.

        Args:
            track: Faixa cujo título será comparado.
            audio_stems: Conjunto de stems normalizados do diretório de saída.

        Returns:
            `True` se ao menos um stem corresponde ao título da faixa.
        """
        norm_title = _normalize(track.title)
        if not norm_title:
            return False
        return any(norm_title == stem or norm_title in stem for stem in audio_stems)
