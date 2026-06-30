"""Testes de integração de `ReviewPlaylistUseCase`.

Exercitam o use case com o adaptador real de Infrastructure `YamlPlaylistParser`
e com arquivos de áudio reais (vazios) em um diretório temporário fornecido pelo
fixture `tmp_path` do pytest. O objetivo é validar o algoritmo de matching
end-to-end com dados reais, complementando os testes unitários de task-002 que
usam fakes.

Cenários cobertos:
  - Match exato: arquivo com mesmo nome normalizado que o título da faixa.
  - Match com prefixo de posição: '01 - bohemian rhapsody.mp3' → title='Bohemian Rhapsody'.
  - Sem match: faixa declarada no YAML não tem arquivo correspondente.
  - Diretório vazio: todas as faixas aparecem como faltantes.
  - Todas as faixas encontradas: missing_tracks vazio, found_count == total_tracks.
  - Extensões mistas: .mp3, .flac, .m4a, .ogg, .wav, .opus, .aac reconhecidas.
  - Extensão não-áudio ignorada: .txt e .jpg não contam como áudio.
  - Títulos com acentos/especiais: 'Café da manhã' encontra 'cafe da manha.mp3'.
  - YAML inexistente: PlaylistParseError (DomainError) propaga sem crash.
  - Diretório sem permissão de leitura: DomainError levantado.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from textwrap import dedent

import pytest

from play_downloader.application.review_playlist.playlist_review_summary import (
    PlaylistReviewSummary,
)
from play_downloader.application.review_playlist.review_playlist_options import (
    ReviewPlaylistOptions,
)
from play_downloader.application.review_playlist.review_playlist_use_case import (
    ReviewPlaylistUseCase,
)
from play_downloader.domain.errors.domain_error import DomainError
from play_downloader.domain.errors.playlist_parse_error import PlaylistParseError
from play_downloader.infrastructure.parsers.yaml_playlist_parser import (
    YamlPlaylistParser,
)


# ---------------------------------------------------------------------------
# Fake local de ReviewReporter
# ---------------------------------------------------------------------------


@dataclass
class FakeReviewReporter:
    """Reporter fake para testes de integração — registra chamadas para asserção."""

    started_calls: list = field(default_factory=list)
    finished_calls: list = field(default_factory=list)
    error_calls: list = field(default_factory=list)

    def on_review_started(self, playlist_name: str, total_tracks: int) -> None:
        self.started_calls.append((playlist_name, total_tracks))

    def on_review_finished(self, summary: PlaylistReviewSummary) -> None:
        self.finished_calls.append(summary)

    def on_review_error(self, message: str) -> None:
        self.error_calls.append(message)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _write_yaml(path: Path, content: str) -> None:
    """Escreve `content` em `path` com encoding UTF-8."""
    path.write_text(dedent(content), encoding="utf-8")


def _make_use_case() -> tuple[ReviewPlaylistUseCase, FakeReviewReporter]:
    """Cria um `ReviewPlaylistUseCase` com parser e reporter reais/fake."""
    reporter = FakeReviewReporter()
    use_case = ReviewPlaylistUseCase(
        parser=YamlPlaylistParser(),
        reporter=reporter,
    )
    return use_case, reporter


# ---------------------------------------------------------------------------
# Cenário 1 — Match exato
# ---------------------------------------------------------------------------


def test_exact_match_track_is_not_in_missing_tracks(tmp_path: Path) -> None:
    """YAML title='Bohemian Rhapsody' + arquivo 'bohemian rhapsody.mp3' → encontrado."""
    yaml_path = tmp_path / "playlist.yaml"
    _write_yaml(
        yaml_path,
        """\
        playlist:
          nome: "Classic Rock"
          musicas:
            - nome: "Bohemian Rhapsody"
              artistas: ["Queen"]
              posicao: 1
        """,
    )
    (tmp_path / "bohemian rhapsody.mp3").touch()

    use_case, reporter = _make_use_case()
    summary = use_case.execute(yaml_path, tmp_path, ReviewPlaylistOptions())

    assert summary.missing_tracks == []
    assert summary.missing_count == 0
    assert summary.found_count == 1


# ---------------------------------------------------------------------------
# Cenário 2 — Match com prefixo de posição
# ---------------------------------------------------------------------------


def test_position_prefix_match_track_is_not_in_missing_tracks(tmp_path: Path) -> None:
    """Arquivo '01 - bohemian rhapsody.mp3' encontra title='Bohemian Rhapsody'."""
    yaml_path = tmp_path / "playlist.yaml"
    _write_yaml(
        yaml_path,
        """\
        playlist:
          nome: "Classic Rock"
          musicas:
            - nome: "Bohemian Rhapsody"
              artistas: ["Queen"]
              posicao: 1
        """,
    )
    (tmp_path / "01 - bohemian rhapsody.mp3").touch()

    use_case, reporter = _make_use_case()
    summary = use_case.execute(yaml_path, tmp_path, ReviewPlaylistOptions())

    assert summary.missing_tracks == []
    assert summary.missing_count == 0
    assert summary.found_count == 1


# ---------------------------------------------------------------------------
# Cenário 3 — Sem match
# ---------------------------------------------------------------------------


def test_track_without_matching_file_appears_in_missing_tracks(tmp_path: Path) -> None:
    """Faixa declarada no YAML sem arquivo correspondente → aparece em missing_tracks."""
    yaml_path = tmp_path / "playlist.yaml"
    _write_yaml(
        yaml_path,
        """\
        playlist:
          nome: "My Playlist"
          musicas:
            - nome: "Bohemian Rhapsody"
              artistas: ["Queen"]
        """,
    )
    # Arquivo de outro título presente — não deve casar com a faixa declarada.
    (tmp_path / "stairway to heaven.mp3").touch()

    use_case, reporter = _make_use_case()
    summary = use_case.execute(yaml_path, tmp_path, ReviewPlaylistOptions())

    assert summary.missing_count == 1
    assert summary.missing_tracks[0].title == "Bohemian Rhapsody"
    assert summary.found_count == 0


# ---------------------------------------------------------------------------
# Cenário 4 — Diretório vazio
# ---------------------------------------------------------------------------


def test_empty_directory_all_tracks_are_missing(tmp_path: Path) -> None:
    """Diretório sem nenhum arquivo → todas as faixas aparecem como faltantes."""
    yaml_path = tmp_path / "playlist.yaml"
    _write_yaml(
        yaml_path,
        """\
        playlist:
          nome: "Empty Dir Playlist"
          musicas:
            - nome: "Song A"
              artistas: ["Artist A"]
            - nome: "Song B"
              artistas: ["Artist B"]
        """,
    )

    use_case, reporter = _make_use_case()
    summary = use_case.execute(yaml_path, tmp_path, ReviewPlaylistOptions())

    assert summary.total_tracks == 2
    assert summary.missing_count == 2
    assert summary.found_count == 0


# ---------------------------------------------------------------------------
# Cenário 5 — Todas as faixas encontradas
# ---------------------------------------------------------------------------


def test_all_tracks_found_missing_tracks_is_empty(tmp_path: Path) -> None:
    """Quando todos os arquivos existem, missing_tracks é vazio."""
    yaml_path = tmp_path / "playlist.yaml"
    _write_yaml(
        yaml_path,
        """\
        playlist:
          nome: "Complete Playlist"
          musicas:
            - nome: "Song A"
              artistas: ["Artist A"]
            - nome: "Song B"
              artistas: ["Artist B"]
            - nome: "Song C"
              artistas: ["Artist C"]
        """,
    )
    (tmp_path / "song a.mp3").touch()
    (tmp_path / "song b.mp3").touch()
    (tmp_path / "song c.mp3").touch()

    use_case, reporter = _make_use_case()
    summary = use_case.execute(yaml_path, tmp_path, ReviewPlaylistOptions())

    assert summary.missing_tracks == []
    assert summary.found_count == 3
    assert summary.missing_count == 0


# ---------------------------------------------------------------------------
# Cenário 6 — Extensões de áudio mistas
# ---------------------------------------------------------------------------


def test_mixed_audio_extensions_are_all_recognized(tmp_path: Path) -> None:
    """Extensões .mp3, .flac, .m4a, .ogg, .wav, .opus, .aac são reconhecidas."""
    yaml_path = tmp_path / "playlist.yaml"
    _write_yaml(
        yaml_path,
        """\
        playlist:
          nome: "Mixed Extensions"
          musicas:
            - nome: "Song Flac"
              artistas: ["Artist"]
            - nome: "Song Ogg"
              artistas: ["Artist"]
            - nome: "Song M4a"
              artistas: ["Artist"]
            - nome: "Song Wav"
              artistas: ["Artist"]
            - nome: "Song Opus"
              artistas: ["Artist"]
            - nome: "Song Aac"
              artistas: ["Artist"]
            - nome: "Song Mp3"
              artistas: ["Artist"]
        """,
    )
    (tmp_path / "song flac.flac").touch()
    (tmp_path / "song ogg.ogg").touch()
    (tmp_path / "song m4a.m4a").touch()
    (tmp_path / "song wav.wav").touch()
    (tmp_path / "song opus.opus").touch()
    (tmp_path / "song aac.aac").touch()
    (tmp_path / "song mp3.mp3").touch()

    use_case, reporter = _make_use_case()
    summary = use_case.execute(yaml_path, tmp_path, ReviewPlaylistOptions())

    assert summary.missing_count == 0
    assert summary.found_count == 7


# ---------------------------------------------------------------------------
# Cenário 7 — Extensão não-áudio ignorada
# ---------------------------------------------------------------------------


def test_non_audio_extensions_are_ignored(tmp_path: Path) -> None:
    """Arquivos .txt e .jpg não são considerados como áudio — faixa permanece faltante."""
    yaml_path = tmp_path / "playlist.yaml"
    _write_yaml(
        yaml_path,
        """\
        playlist:
          nome: "Non-Audio Test"
          musicas:
            - nome: "My Song"
              artistas: ["Artist"]
        """,
    )
    # Mesmo nome da faixa, mas extensão não-áudio — não deve casar.
    (tmp_path / "my song.txt").touch()
    (tmp_path / "my song.jpg").touch()

    use_case, reporter = _make_use_case()
    summary = use_case.execute(yaml_path, tmp_path, ReviewPlaylistOptions())

    assert summary.missing_count == 1
    assert summary.missing_tracks[0].title == "My Song"


# ---------------------------------------------------------------------------
# Cenário 8 — Títulos com acentos/especiais
# ---------------------------------------------------------------------------


def test_accented_title_matches_normalized_filename(tmp_path: Path) -> None:
    """'Café da manhã' encontra arquivo 'cafe da manha.mp3' via normalização."""
    yaml_path = tmp_path / "playlist.yaml"
    _write_yaml(
        yaml_path,
        """\
        playlist:
          nome: "Acentos Test"
          musicas:
            - nome: "Café da manhã"
              artistas: ["Artist"]
        """,
    )
    (tmp_path / "cafe da manha.mp3").touch()

    use_case, reporter = _make_use_case()
    summary = use_case.execute(yaml_path, tmp_path, ReviewPlaylistOptions())

    assert summary.missing_tracks == []
    assert summary.found_count == 1


def test_accented_title_cafe_matches_cafe_mp3(tmp_path: Path) -> None:
    """'Café' encontra arquivo 'cafe.mp3' via normalização de diacrítico."""
    yaml_path = tmp_path / "playlist.yaml"
    _write_yaml(
        yaml_path,
        """\
        playlist:
          nome: "Cafe Test"
          musicas:
            - nome: "Café"
              artistas: ["Artist"]
        """,
    )
    (tmp_path / "cafe.mp3").touch()

    use_case, reporter = _make_use_case()
    summary = use_case.execute(yaml_path, tmp_path, ReviewPlaylistOptions())

    assert summary.missing_tracks == []


# ---------------------------------------------------------------------------
# Cenário 9 — YAML inválido (arquivo não existe)
# ---------------------------------------------------------------------------


def test_nonexistent_yaml_raises_playlist_parse_error(tmp_path: Path) -> None:
    """YAML inexistente levanta PlaylistParseError (DomainError) sem crash."""
    yaml_path = tmp_path / "does_not_exist.yaml"

    use_case, reporter = _make_use_case()

    with pytest.raises(PlaylistParseError):
        use_case.execute(yaml_path, tmp_path, ReviewPlaylistOptions())

    # Reporter nunca foi notificado — erro ocorre antes do started.
    assert reporter.started_calls == []
    assert reporter.finished_calls == []


# ---------------------------------------------------------------------------
# Cenário 10 — Diretório sem permissão de leitura
# ---------------------------------------------------------------------------


@pytest.mark.skipif(os.getuid() == 0, reason="root ignora chmod")
def test_directory_without_read_permission_raises_domain_error(tmp_path: Path) -> None:
    """PermissionError ao iterar o diretório é convertido para DomainError."""
    yaml_path = tmp_path / "playlist.yaml"
    _write_yaml(
        yaml_path,
        """\
        playlist:
          nome: "Permission Test"
          musicas:
            - nome: "Song A"
              artistas: ["Artist"]
        """,
    )
    # Mover o YAML para fora do diretório restrito para que o parser consiga ler.
    import tempfile

    with tempfile.TemporaryDirectory() as safe_dir:
        safe_yaml = Path(safe_dir) / "playlist.yaml"
        safe_yaml.write_text(yaml_path.read_text(encoding="utf-8"), encoding="utf-8")

        os.chmod(tmp_path, 0o000)
        try:
            use_case, reporter = _make_use_case()
            with pytest.raises(DomainError, match="permissão"):
                use_case.execute(safe_yaml, tmp_path, ReviewPlaylistOptions())
        finally:
            os.chmod(tmp_path, 0o755)


# ---------------------------------------------------------------------------
# Testes adicionais de reporter com integração real
# ---------------------------------------------------------------------------


def test_reporter_on_review_started_called_once_with_correct_data(
    tmp_path: Path,
) -> None:
    """on_review_started é chamado exatamente uma vez com playlist_name e total_tracks."""
    yaml_path = tmp_path / "playlist.yaml"
    _write_yaml(
        yaml_path,
        """\
        playlist:
          nome: "Rock Classics"
          musicas:
            - nome: "Song 1"
              artistas: ["Artist"]
            - nome: "Song 2"
              artistas: ["Artist"]
        """,
    )

    use_case, reporter = _make_use_case()
    use_case.execute(yaml_path, tmp_path, ReviewPlaylistOptions())

    assert len(reporter.started_calls) == 1
    assert reporter.started_calls[0] == ("Rock Classics", 2)


def test_reporter_on_review_finished_called_once_with_summary(
    tmp_path: Path,
) -> None:
    """on_review_finished é chamado exatamente uma vez com PlaylistReviewSummary."""
    yaml_path = tmp_path / "playlist.yaml"
    _write_yaml(
        yaml_path,
        """\
        playlist:
          nome: "Finish Test"
          musicas:
            - nome: "Found Song"
              artistas: ["Artist"]
            - nome: "Missing Song"
              artistas: ["Artist"]
        """,
    )
    (tmp_path / "found song.mp3").touch()

    use_case, reporter = _make_use_case()
    use_case.execute(yaml_path, tmp_path, ReviewPlaylistOptions())

    assert len(reporter.finished_calls) == 1
    summary = reporter.finished_calls[0]
    assert summary.playlist_name == "Finish Test"
    assert summary.total_tracks == 2
    assert summary.found_count == 1
    assert summary.missing_count == 1
    assert summary.missing_tracks[0].title == "Missing Song"


def test_reporter_on_review_error_never_called_on_success(tmp_path: Path) -> None:
    """on_review_error nunca é chamado pelo use case em cenários de sucesso."""
    yaml_path = tmp_path / "playlist.yaml"
    _write_yaml(
        yaml_path,
        """\
        playlist:
          nome: "Error Check"
          musicas:
            - nome: "Song"
              artistas: ["Artist"]
        """,
    )

    use_case, reporter = _make_use_case()
    use_case.execute(yaml_path, tmp_path, ReviewPlaylistOptions())

    assert reporter.error_calls == []


def test_default_playlist_name_used_when_nome_absent(tmp_path: Path) -> None:
    """Quando 'nome' está ausente do YAML, o parser retorna o nome padrão 'Playlist'."""
    yaml_path = tmp_path / "playlist.yaml"
    _write_yaml(
        yaml_path,
        """\
        playlist:
          musicas:
            - nome: "Song"
              artistas: ["Artist"]
        """,
    )

    use_case, reporter = _make_use_case()
    summary = use_case.execute(yaml_path, tmp_path, ReviewPlaylistOptions())

    # O parser usa "Playlist" como nome padrão quando 'nome' está ausente.
    assert summary.playlist_name == "Playlist"


def test_empty_musicas_list_produces_no_missing_tracks(tmp_path: Path) -> None:
    """YAML com 'musicas' vazio retorna summary com missing_tracks=[] e total_tracks=0."""
    yaml_path = tmp_path / "playlist.yaml"
    _write_yaml(
        yaml_path,
        """\
        playlist:
          nome: "Empty Musicas"
          musicas: []
        """,
    )

    use_case, reporter = _make_use_case()
    summary = use_case.execute(yaml_path, tmp_path, ReviewPlaylistOptions())

    assert summary.total_tracks == 0
    assert summary.missing_tracks == []
    assert summary.missing_count == 0
    assert summary.found_count == 0
