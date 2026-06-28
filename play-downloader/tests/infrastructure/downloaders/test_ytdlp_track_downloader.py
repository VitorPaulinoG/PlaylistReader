"""Testes de `YtDlpTrackDownloader`.

`subprocess.run` é sempre mockado (`unittest.mock.patch`) — nunca executa
`yt-dlp` real, conforme `agents/tasks.json` (task-015) e a Seção 9 (Riscos)
de `agents/plan.md`. `tmp_path` do pytest é usado apenas para simular
arquivos de saída de um `yt-dlp` fake (nunca subprocess real).
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from play_downloader.domain.entities.candidate import Candidate
from play_downloader.domain.entities.track import Track
from play_downloader.domain.errors.download_error import DownloadError
from play_downloader.infrastructure.downloaders.download_artifact import (
    DownloadArtifact,
)
from play_downloader.infrastructure.downloaders.ytdlp_track_downloader import (
    YtDlpTrackDownloader,
    build_search_query,
    sanitize_filename,
)


def _completed_process(
    returncode: int = 0, stdout: str = "", stderr: str = ""
) -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess(
        args=[], returncode=returncode, stdout=stdout, stderr=stderr
    )


@pytest.fixture
def track() -> Track:
    return Track(title="Song Title", artists=["Some Artist"], album="Some Album")


# --- build_search_query / sanitize_filename (funções puras de módulo) ---


def test_build_search_query_wraps_title_in_quotes_and_joins_terms(track: Track) -> None:
    query = build_search_query(track)

    assert query == '"Song Title" - Some Artist - Some Album'


def test_build_search_query_with_only_title() -> None:
    bare_track = Track(title="Solo Title")

    assert build_search_query(bare_track) == '"Solo Title"'


@pytest.mark.parametrize(
    "raw_name, expected",
    [
        ("normal name", "normal name"),
        ('a<b>c:d"e/f\\g|h?i*j', "abcdefghij"),
        ("  padded  ", "padded"),
    ],
)
def test_sanitize_filename_strips_invalid_characters(raw_name: str, expected: str) -> None:
    assert sanitize_filename(raw_name) == expected


# --- resolve_target_path (funcao pura, sem I/O) ---


def test_resolve_target_path_is_deterministic_for_same_track_and_output_dir(
    track: Track,
) -> None:
    downloader = YtDlpTrackDownloader()
    output_dir = Path("/some/output/dir")

    first_call = downloader.resolve_target_path(track, output_dir)
    second_call = downloader.resolve_target_path(track, output_dir)

    assert first_call == second_call
    assert first_call == output_dir / "Song Title - Some Artist.mp3"


def test_resolve_target_path_sanitizes_invalid_filename_characters() -> None:
    downloader = YtDlpTrackDownloader()
    dangerous_track = Track(title='Song: "Live"', artists=["A/B"])
    output_dir = Path("/output")

    target_path = downloader.resolve_target_path(dangerous_track, output_dir)

    assert target_path == output_dir / "Song Live - AB.mp3"


def test_resolve_target_path_never_touches_filesystem(
    track: Track, tmp_path: Path
) -> None:
    downloader = YtDlpTrackDownloader()
    non_existent_dir = tmp_path / "never-created"

    with patch("pathlib.Path.exists") as mocked_exists, patch(
        "pathlib.Path.mkdir"
    ) as mocked_mkdir:
        result = downloader.resolve_target_path(track, non_existent_dir)

    mocked_exists.assert_not_called()
    mocked_mkdir.assert_not_called()
    assert result == non_existent_dir / "Song Title - Some Artist.mp3"


# --- download_from_url: comando subprocess ---


def test_download_from_url_builds_subprocess_command_correctly(
    track: Track, tmp_path: Path
) -> None:
    output_dir = tmp_path / "downloads"
    downloader = YtDlpTrackDownloader(python_executable="python3")
    fake_filepath = output_dir / "abc123.mp3"

    with patch(
        "play_downloader.infrastructure.downloaders.ytdlp_track_downloader.subprocess.run"
    ) as mocked_run:
        mocked_run.return_value = _completed_process(
            returncode=0,
            stdout=f"https://www.youtube.com/watch?v=abc123\n{fake_filepath}\n",
        )
        fake_filepath.parent.mkdir(parents=True, exist_ok=True)
        fake_filepath.write_bytes(b"fake-audio")

        downloader.download_from_url(
            track=track, url="https://example.com/video", output_dir=output_dir
        )

    mocked_run.assert_called_once()
    command = mocked_run.call_args.args[0]

    assert command[0] == "python3"
    assert command[1:3] == ["-m", "yt_dlp"]
    assert "--extract-audio" in command
    assert "--audio-format" in command
    assert command[command.index("--audio-format") + 1] == "mp3"
    assert "-o" in command
    assert command[command.index("-o") + 1] == str(output_dir / "%(id)s.%(ext)s")
    assert "--no-playlist" in command
    assert command[-1] == "https://example.com/video"
    assert mocked_run.call_args.kwargs == {"capture_output": True, "text": True}


def test_download_from_url_includes_js_runtime_and_cookie_args_when_configured(
    track: Track, tmp_path: Path
) -> None:
    output_dir = tmp_path / "downloads"
    downloader = YtDlpTrackDownloader(
        js_runtime="deno", cookies_from_browser="firefox"
    )
    fake_filepath = output_dir / "abc123.mp3"

    with patch(
        "play_downloader.infrastructure.downloaders.ytdlp_track_downloader.subprocess.run"
    ) as mocked_run:
        mocked_run.return_value = _completed_process(
            returncode=0, stdout=f"{fake_filepath}\n"
        )
        fake_filepath.parent.mkdir(parents=True, exist_ok=True)
        fake_filepath.write_bytes(b"fake-audio")

        downloader.download_from_url(
            track=track, url="https://example.com/video", output_dir=output_dir
        )

    command = mocked_run.call_args.args[0]

    assert "--js-runtimes" in command
    assert command[command.index("--js-runtimes") + 1] == "deno"
    assert "--cookies-from-browser" in command
    assert command[command.index("--cookies-from-browser") + 1] == "firefox"


def test_download_from_url_falls_back_to_env_vars_for_runtime_and_cookies(
    track: Track, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("YTDLP_JS_RUNTIME", "bun")
    monkeypatch.setenv("YTDLP_COOKIES_FROM_BROWSER", "chrome")
    output_dir = tmp_path / "downloads"
    downloader = YtDlpTrackDownloader()
    fake_filepath = output_dir / "abc123.mp3"

    with patch(
        "play_downloader.infrastructure.downloaders.ytdlp_track_downloader.subprocess.run"
    ) as mocked_run:
        mocked_run.return_value = _completed_process(
            returncode=0, stdout=f"{fake_filepath}\n"
        )
        fake_filepath.parent.mkdir(parents=True, exist_ok=True)
        fake_filepath.write_bytes(b"fake-audio")

        downloader.download_from_url(
            track=track, url="https://example.com/video", output_dir=output_dir
        )

    command = mocked_run.call_args.args[0]

    assert command[command.index("--js-runtimes") + 1] == "bun"
    assert command[command.index("--cookies-from-browser") + 1] == "chrome"


def test_download_from_url_detects_js_runtime_on_path_when_not_configured(
    track: Track, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("YTDLP_JS_RUNTIME", raising=False)
    monkeypatch.delenv("YTDLP_COOKIES_FROM_BROWSER", raising=False)
    output_dir = tmp_path / "downloads"
    downloader = YtDlpTrackDownloader()
    fake_filepath = output_dir / "abc123.mp3"

    with patch(
        "play_downloader.infrastructure.downloaders.ytdlp_track_downloader.shutil.which",
        side_effect=lambda runtime: "/usr/bin/node" if runtime == "node" else None,
    ), patch(
        "play_downloader.infrastructure.downloaders.ytdlp_track_downloader.subprocess.run"
    ) as mocked_run:
        mocked_run.return_value = _completed_process(
            returncode=0, stdout=f"{fake_filepath}\n"
        )
        fake_filepath.parent.mkdir(parents=True, exist_ok=True)
        fake_filepath.write_bytes(b"fake-audio")

        downloader.download_from_url(
            track=track, url="https://example.com/video", output_dir=output_dir
        )

    command = mocked_run.call_args.args[0]
    assert command[command.index("--js-runtimes") + 1] == "node"


def test_download_from_url_omits_runtime_and_cookie_args_when_unavailable(
    track: Track, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("YTDLP_JS_RUNTIME", raising=False)
    monkeypatch.delenv("YTDLP_COOKIES_FROM_BROWSER", raising=False)
    output_dir = tmp_path / "downloads"
    downloader = YtDlpTrackDownloader()
    fake_filepath = output_dir / "abc123.mp3"

    with patch(
        "play_downloader.infrastructure.downloaders.ytdlp_track_downloader.shutil.which",
        return_value=None,
    ), patch(
        "play_downloader.infrastructure.downloaders.ytdlp_track_downloader.subprocess.run"
    ) as mocked_run:
        mocked_run.return_value = _completed_process(
            returncode=0, stdout=f"{fake_filepath}\n"
        )
        fake_filepath.parent.mkdir(parents=True, exist_ok=True)
        fake_filepath.write_bytes(b"fake-audio")

        downloader.download_from_url(
            track=track, url="https://example.com/video", output_dir=output_dir
        )

    command = mocked_run.call_args.args[0]
    assert "--js-runtimes" not in command
    assert "--cookies-from-browser" not in command


# --- download_from_url: criação de diretório, movimentação e overwrite ---


def test_download_from_url_creates_output_dir_when_missing(
    track: Track, tmp_path: Path
) -> None:
    output_dir = tmp_path / "missing" / "nested"
    downloader = YtDlpTrackDownloader()
    fake_filepath = output_dir / "abc123.mp3"

    with patch(
        "play_downloader.infrastructure.downloaders.ytdlp_track_downloader.subprocess.run"
    ) as mocked_run:
        mocked_run.return_value = _completed_process(
            returncode=0, stdout=f"{fake_filepath}\n"
        )

        def _fake_run_side_effect(*_args, **_kwargs):
            fake_filepath.parent.mkdir(parents=True, exist_ok=True)
            fake_filepath.write_bytes(b"fake-audio")
            return mocked_run.return_value

        mocked_run.side_effect = _fake_run_side_effect

        artifact = downloader.download_from_url(
            track=track, url="https://example.com/video", output_dir=output_dir
        )

    assert output_dir.exists()
    assert artifact.filepath == output_dir / "Song Title - Some Artist.mp3"
    assert artifact.filepath.exists()
    assert artifact.skipped is False


def test_download_from_url_keeps_file_in_place_when_yt_dlp_already_named_it_correctly(
    track: Track, tmp_path: Path
) -> None:
    """Quando o yt-dlp já gera o arquivo com o nome final exato (improvável
    com o padrão `%(id)s.%(ext)s`, mas suportado por `_move_to_track_name`),
    nenhum `rename`/`replace` é necessário."""
    output_dir = tmp_path / "downloads"
    output_dir.mkdir()
    downloader = YtDlpTrackDownloader()
    already_named_filepath = output_dir / "Song Title - Some Artist.mp3"
    already_named_filepath.write_bytes(b"fake-audio")

    with patch(
        "play_downloader.infrastructure.downloaders.ytdlp_track_downloader.subprocess.run"
    ) as mocked_run:
        mocked_run.return_value = _completed_process(
            returncode=0, stdout=f"{already_named_filepath}\n"
        )

        artifact = downloader.download_from_url(
            track=track,
            url="https://example.com/video",
            output_dir=output_dir,
            overwrite=True,
        )

    assert artifact.filepath == already_named_filepath
    assert already_named_filepath.exists()


def test_download_from_url_moves_downloaded_file_to_resolved_target_path(
    track: Track, tmp_path: Path
) -> None:
    output_dir = tmp_path / "downloads"
    output_dir.mkdir()
    downloader = YtDlpTrackDownloader()
    raw_filepath = output_dir / "abc123.mp3"
    raw_filepath.write_bytes(b"fake-audio")

    with patch(
        "play_downloader.infrastructure.downloaders.ytdlp_track_downloader.subprocess.run"
    ) as mocked_run:
        mocked_run.return_value = _completed_process(
            returncode=0,
            stdout=f"https://www.youtube.com/watch?v=abc123\n{raw_filepath}\n",
        )

        artifact = downloader.download_from_url(
            track=track, url="https://example.com/video", output_dir=output_dir
        )

    expected_path = output_dir / "Song Title - Some Artist.mp3"
    assert artifact.filepath == expected_path
    assert expected_path.exists()
    assert not raw_filepath.exists()
    assert artifact.source_url == "https://www.youtube.com/watch?v=abc123"
    assert artifact.skipped is False


def test_download_from_url_uses_requested_url_as_source_when_stdout_has_no_url(
    track: Track, tmp_path: Path
) -> None:
    output_dir = tmp_path / "downloads"
    output_dir.mkdir()
    downloader = YtDlpTrackDownloader()
    raw_filepath = output_dir / "abc123.mp3"
    raw_filepath.write_bytes(b"fake-audio")

    with patch(
        "play_downloader.infrastructure.downloaders.ytdlp_track_downloader.subprocess.run"
    ) as mocked_run:
        mocked_run.return_value = _completed_process(
            returncode=0, stdout=f"{raw_filepath}\n"
        )

        artifact = downloader.download_from_url(
            track=track, url="https://example.com/video", output_dir=output_dir
        )

    assert artifact.source_url == "https://example.com/video"


def test_download_from_url_overwrites_existing_file_when_overwrite_true(
    track: Track, tmp_path: Path
) -> None:
    output_dir = tmp_path / "downloads"
    output_dir.mkdir()
    downloader = YtDlpTrackDownloader()

    existing_target = output_dir / "Song Title - Some Artist.mp3"
    existing_target.write_bytes(b"old-audio")

    raw_filepath = output_dir / "abc123.mp3"
    raw_filepath.write_bytes(b"new-audio")

    with patch(
        "play_downloader.infrastructure.downloaders.ytdlp_track_downloader.subprocess.run"
    ) as mocked_run:
        mocked_run.return_value = _completed_process(
            returncode=0, stdout=f"{raw_filepath}\n"
        )

        artifact = downloader.download_from_url(
            track=track,
            url="https://example.com/video",
            output_dir=output_dir,
            overwrite=True,
        )

    assert artifact.filepath == existing_target
    assert existing_target.read_bytes() == b"new-audio"
    assert not raw_filepath.exists()


def test_move_to_track_name_generates_numbered_suffix_when_conflict_and_not_overwriting(
    track: Track, tmp_path: Path
) -> None:
    """`download_from_url` intercepta o conflito mais comum antecipadamente
    (guarda de `target_path.exists()` antes do subprocess rodar, ver
    `test_download_from_url_skips_subprocess_when_target_exists_and_overwrite_false`).
    `_move_to_track_name` é testada isoladamente aqui para cobrir o cenário
    de corrida em que o arquivo de destino passa a existir só *depois* da
    checagem inicial (entre a checagem e o `rename` do subprocess) -
    replicando `_move_to_track_name` do legado, que sempre gera sufixo
    numérico em vez de sobrescrever quando `overwrite=False`."""
    output_dir = tmp_path / "downloads"
    output_dir.mkdir()

    existing_target = output_dir / "Song Title - Some Artist.mp3"
    existing_target.write_bytes(b"unrelated-existing-audio")

    raw_filepath = output_dir / "abc123.mp3"
    raw_filepath.write_bytes(b"new-audio")

    final_path = YtDlpTrackDownloader._move_to_track_name(
        raw_filepath, output_dir, track, overwrite=False
    )

    expected_path = output_dir / "Song Title - Some Artist (2).mp3"
    assert final_path == expected_path
    assert expected_path.exists()
    assert existing_target.read_bytes() == b"unrelated-existing-audio"
    assert not raw_filepath.exists()


def test_download_from_url_skips_subprocess_when_target_exists_and_overwrite_false(
    track: Track, tmp_path: Path
) -> None:
    output_dir = tmp_path / "downloads"
    output_dir.mkdir()
    existing_target = output_dir / "Song Title - Some Artist.mp3"
    existing_target.write_bytes(b"already-here")

    downloader = YtDlpTrackDownloader()

    with patch(
        "play_downloader.infrastructure.downloaders.ytdlp_track_downloader.subprocess.run"
    ) as mocked_run:
        artifact = downloader.download_from_url(
            track=track,
            url="https://example.com/video",
            output_dir=output_dir,
            overwrite=False,
        )

    mocked_run.assert_not_called()
    assert artifact == DownloadArtifact(filepath=existing_target, skipped=True)


def test_download_from_url_runs_subprocess_when_target_exists_and_overwrite_true(
    track: Track, tmp_path: Path
) -> None:
    output_dir = tmp_path / "downloads"
    output_dir.mkdir()
    existing_target = output_dir / "Song Title - Some Artist.mp3"
    existing_target.write_bytes(b"old-audio")

    raw_filepath = output_dir / "abc123.mp3"
    raw_filepath.write_bytes(b"new-audio")

    downloader = YtDlpTrackDownloader()

    with patch(
        "play_downloader.infrastructure.downloaders.ytdlp_track_downloader.subprocess.run"
    ) as mocked_run:
        mocked_run.return_value = _completed_process(
            returncode=0, stdout=f"{raw_filepath}\n"
        )

        artifact = downloader.download_from_url(
            track=track,
            url="https://example.com/video",
            output_dir=output_dir,
            overwrite=True,
        )

    mocked_run.assert_called_once()
    assert artifact.skipped is False


# --- download_from_url: tratamento de falha ---


def test_download_from_url_raises_download_error_when_subprocess_fails(
    track: Track, tmp_path: Path
) -> None:
    output_dir = tmp_path / "downloads"
    downloader = YtDlpTrackDownloader()

    with patch(
        "play_downloader.infrastructure.downloaders.ytdlp_track_downloader.subprocess.run"
    ) as mocked_run:
        mocked_run.return_value = _completed_process(
            returncode=1, stderr="ERROR: video unavailable"
        )

        with pytest.raises(DownloadError, match="video unavailable"):
            downloader.download_from_url(
                track=track, url="https://example.com/video", output_dir=output_dir
            )


def test_download_from_url_raises_download_error_when_no_filepath_found_in_stdout(
    track: Track, tmp_path: Path
) -> None:
    output_dir = tmp_path / "downloads"
    downloader = YtDlpTrackDownloader()

    with patch(
        "play_downloader.infrastructure.downloaders.ytdlp_track_downloader.subprocess.run"
    ) as mocked_run:
        mocked_run.return_value = _completed_process(
            returncode=0, stdout="https://www.youtube.com/watch?v=abc123\n"
        )

        with pytest.raises(DownloadError, match="Unexpected yt-dlp output"):
            downloader.download_from_url(
                track=track, url="https://example.com/video", output_dir=output_dir
            )


def test_download_from_url_never_lets_called_process_error_propagate_raw(
    track: Track, tmp_path: Path
) -> None:
    output_dir = tmp_path / "downloads"
    downloader = YtDlpTrackDownloader()

    with patch(
        "play_downloader.infrastructure.downloaders.ytdlp_track_downloader.subprocess.run"
    ) as mocked_run:
        mocked_run.return_value = _completed_process(returncode=1, stderr="boom")

        with pytest.raises(DownloadError):
            downloader.download_from_url(
                track=track, url="https://example.com/video", output_dir=output_dir
            )


# --- download: delega para download_from_url com ytsearch1: ---


def test_download_delegates_to_download_from_url_with_search_query(
    track: Track, tmp_path: Path
) -> None:
    output_dir = tmp_path / "downloads"
    downloader = YtDlpTrackDownloader()
    expected_url = f"ytsearch1:{build_search_query(track)}"

    with patch.object(
        YtDlpTrackDownloader, "download_from_url"
    ) as mocked_download_from_url:
        mocked_download_from_url.return_value = DownloadArtifact(
            filepath=output_dir / "Song Title - Some Artist.mp3"
        )

        result = downloader.download(track=track, output_dir=output_dir, overwrite=True)

    mocked_download_from_url.assert_called_once_with(
        track=track, url=expected_url, output_dir=output_dir, overwrite=True
    )
    assert result == mocked_download_from_url.return_value


def test_download_uses_default_overwrite_false(track: Track, tmp_path: Path) -> None:
    output_dir = tmp_path / "downloads"
    downloader = YtDlpTrackDownloader()

    with patch.object(YtDlpTrackDownloader, "download_from_url") as mocked_download_from_url:
        mocked_download_from_url.return_value = DownloadArtifact(filepath=None)

        downloader.download(track=track, output_dir=output_dir)

    assert mocked_download_from_url.call_args.kwargs["overwrite"] is False


# --- download_candidate: delega para download_from_url com candidate.url ---


def test_download_candidate_delegates_to_download_from_url_with_candidate_url(
    track: Track, tmp_path: Path
) -> None:
    output_dir = tmp_path / "downloads"
    downloader = YtDlpTrackDownloader()
    candidate = Candidate(
        title="A great match",
        url="https://www.youtube.com/watch?v=xyz789",
        channel="Some Channel",
        duration=200,
        score=87.5,
        reasons=["exact title match"],
    )

    with patch.object(YtDlpTrackDownloader, "download_from_url") as mocked_download_from_url:
        mocked_download_from_url.return_value = DownloadArtifact(
            filepath=output_dir / "Song Title - Some Artist.mp3",
            source_url=candidate.url,
        )

        result = downloader.download_candidate(
            track=track, candidate=candidate, output_dir=output_dir, overwrite=True
        )

    mocked_download_from_url.assert_called_once_with(
        track=track, url=candidate.url, output_dir=output_dir, overwrite=True
    )
    assert result == mocked_download_from_url.return_value


def test_download_candidate_uses_default_overwrite_false(
    track: Track, tmp_path: Path
) -> None:
    output_dir = tmp_path / "downloads"
    downloader = YtDlpTrackDownloader()
    candidate = Candidate(
        title="A great match",
        url="https://www.youtube.com/watch?v=xyz789",
        channel="Some Channel",
        duration=200,
    )

    with patch.object(YtDlpTrackDownloader, "download_from_url") as mocked_download_from_url:
        mocked_download_from_url.return_value = DownloadArtifact(filepath=None)

        downloader.download_candidate(track=track, candidate=candidate, output_dir=output_dir)

    assert mocked_download_from_url.call_args.kwargs["overwrite"] is False


# --- Conformidade estrutural com o Port TrackDownloader ---


def test_ytdlp_track_downloader_implements_track_downloader_protocol() -> None:
    from typing import Protocol, runtime_checkable

    @runtime_checkable
    class _RuntimeCheckableTrackDownloader(Protocol):
        def resolve_target_path(self, track: Track, output_dir: Path) -> Path: ...
        def download(self, track: Track, output_dir: Path, overwrite: bool = False): ...
        def download_from_url(
            self, track: Track, url: str, output_dir: Path, overwrite: bool = False
        ): ...
        def download_candidate(
            self,
            track: Track,
            candidate: Candidate,
            output_dir: Path,
            overwrite: bool = False,
        ): ...

    downloader = YtDlpTrackDownloader()

    assert isinstance(downloader, _RuntimeCheckableTrackDownloader)
