"""Testes de `YtDlpSearchProvider` (busca via subprocess `yt-dlp`).

`subprocess.run` é sempre mockado (`unittest.mock.patch`) - nenhum teste
executa `yt-dlp` real, replicando a estratégia de mitigação de risco da
Seção 9 de `agents/plan.md`.
"""

from __future__ import annotations

import json
import subprocess
from unittest.mock import patch

import pytest

from play_downloader.domain.entities.candidate import Candidate
from play_downloader.domain.entities.track import Track
from play_downloader.domain.errors.search_resolution_error import SearchResolutionError
from play_downloader.infrastructure.search.ytdlp_search_provider import (
    YtDlpSearchProvider,
    build_search_query,
)


def _track(**overrides: object) -> Track:
    defaults: dict[str, object] = {
        "title": "Africa",
        "artists": ["Toto"],
        "album": "Toto IV",
    }
    defaults.update(overrides)
    return Track(**defaults)  # type: ignore[arg-type]


def _completed_process(stdout: str = "", stderr: str = "", returncode: int = 0) -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess(args=[], returncode=returncode, stdout=stdout, stderr=stderr)


def _json_line(**overrides: object) -> str:
    defaults: dict[str, object] = {
        "title": "Africa",
        "webpage_url": "https://www.youtube.com/watch?v=FTQbiNvZqaY",
        "channel": "TotoVEVO",
        "duration": 295,
        "id": "FTQbiNvZqaY",
    }
    defaults.update(overrides)
    return json.dumps(defaults)


class TestBuildSearchQuery:
    def test_should_quote_title_and_join_terms_with_dash(self) -> None:
        track = _track()
        query = build_search_query(track)
        assert query == '"Africa" - Toto - Toto IV'

    def test_should_quote_title_only_when_no_other_search_terms(self) -> None:
        track = _track(artists=[], album=None)
        query = build_search_query(track)
        assert query == '"Africa"'


class TestSearchCandidatesCommand:
    def test_should_build_subprocess_command_with_expected_arguments(self) -> None:
        provider = YtDlpSearchProvider(python_executable="/usr/bin/python3")
        track = _track()

        with patch(
            "play_downloader.infrastructure.search.ytdlp_search_provider.subprocess.run"
        ) as mock_run:
            mock_run.return_value = _completed_process(stdout=_json_line())
            provider.search_candidates(track, candidate_count=5)

        mock_run.assert_called_once()
        called_args, called_kwargs = mock_run.call_args
        command = called_args[0]

        assert command[0] == "/usr/bin/python3"
        assert command[1:3] == ["-m", "yt_dlp"]
        assert "--dump-json" in command
        assert "--no-playlist" in command
        assert "--ignore-errors" in command
        assert "--no-abort-on-error" in command
        assert command[-1] == f"ytsearch5:{build_search_query(track)}"
        assert called_kwargs == {"capture_output": True, "text": True}

    def test_should_include_js_runtime_args_when_configured(self) -> None:
        provider = YtDlpSearchProvider(js_runtime="deno")
        track = _track()

        with patch(
            "play_downloader.infrastructure.search.ytdlp_search_provider.subprocess.run"
        ) as mock_run:
            mock_run.return_value = _completed_process(stdout=_json_line())
            provider.search_candidates(track, candidate_count=3)

        command = mock_run.call_args[0][0]
        assert "--js-runtimes" in command
        assert command[command.index("--js-runtimes") + 1] == "deno"

    def test_should_include_cookie_args_when_configured(self) -> None:
        provider = YtDlpSearchProvider(cookies_from_browser="firefox")
        track = _track()

        with patch(
            "play_downloader.infrastructure.search.ytdlp_search_provider.subprocess.run"
        ) as mock_run:
            mock_run.return_value = _completed_process(stdout=_json_line())
            provider.search_candidates(track, candidate_count=3)

        command = mock_run.call_args[0][0]
        assert "--cookies-from-browser" in command
        assert command[command.index("--cookies-from-browser") + 1] == "firefox"

    def test_should_omit_runtime_and_cookie_args_when_not_configured(self) -> None:
        provider = YtDlpSearchProvider()
        track = _track()

        with (
            patch(
                "play_downloader.infrastructure.search.ytdlp_search_provider.os.getenv",
                return_value=None,
            ),
            patch(
                "play_downloader.infrastructure.search.ytdlp_search_provider.shutil.which",
                return_value=None,
            ),
            patch(
                "play_downloader.infrastructure.search.ytdlp_search_provider.subprocess.run"
            ) as mock_run,
        ):
            mock_run.return_value = _completed_process(stdout=_json_line())
            provider.search_candidates(track, candidate_count=3)

        command = mock_run.call_args[0][0]
        assert "--js-runtimes" not in command
        assert "--cookies-from-browser" not in command

    def test_should_detect_js_runtime_from_path_when_not_explicitly_configured(self) -> None:
        provider = YtDlpSearchProvider()
        track = _track()

        with (
            patch(
                "play_downloader.infrastructure.search.ytdlp_search_provider.os.getenv",
                return_value=None,
            ),
            patch(
                "play_downloader.infrastructure.search.ytdlp_search_provider.shutil.which",
                side_effect=lambda name: "/usr/bin/node" if name == "node" else None,
            ),
            patch(
                "play_downloader.infrastructure.search.ytdlp_search_provider.subprocess.run"
            ) as mock_run,
        ):
            mock_run.return_value = _completed_process(stdout=_json_line())
            provider.search_candidates(track, candidate_count=3)

        command = mock_run.call_args[0][0]
        assert command[command.index("--js-runtimes") + 1] == "node"

    def test_should_use_env_vars_when_fields_not_explicitly_set(self) -> None:
        provider = YtDlpSearchProvider()
        track = _track()

        def fake_getenv(name: str) -> str | None:
            return {
                "YTDLP_JS_RUNTIME": "bun",
                "YTDLP_COOKIES_FROM_BROWSER": "chrome",
            }.get(name)

        with (
            patch(
                "play_downloader.infrastructure.search.ytdlp_search_provider.os.getenv",
                side_effect=fake_getenv,
            ),
            patch(
                "play_downloader.infrastructure.search.ytdlp_search_provider.subprocess.run"
            ) as mock_run,
        ):
            mock_run.return_value = _completed_process(stdout=_json_line())
            provider.search_candidates(track, candidate_count=3)

        command = mock_run.call_args[0][0]
        assert command[command.index("--js-runtimes") + 1] == "bun"
        assert command[command.index("--cookies-from-browser") + 1] == "chrome"


class TestSearchCandidatesParsing:
    def test_should_parse_json_lines_into_candidates_without_score(self) -> None:
        provider = YtDlpSearchProvider()
        track = _track()
        stdout = "\n".join([_json_line(), _json_line(title="Africa (Live)", id="other123")])

        with patch(
            "play_downloader.infrastructure.search.ytdlp_search_provider.subprocess.run"
        ) as mock_run:
            mock_run.return_value = _completed_process(stdout=stdout)
            candidates = provider.search_candidates(track, candidate_count=2)

        assert len(candidates) == 2
        assert all(isinstance(candidate, Candidate) for candidate in candidates)
        assert all(candidate.score == 0.0 for candidate in candidates)
        assert all(candidate.reasons == [] for candidate in candidates)
        assert candidates[0].title == "Africa"
        assert candidates[0].channel == "TotoVEVO"
        assert candidates[0].duration == 295

    def test_should_ignore_blank_lines_in_stdout(self) -> None:
        provider = YtDlpSearchProvider()
        track = _track()
        stdout = f"\n  \n{_json_line()}\n\n"

        with patch(
            "play_downloader.infrastructure.search.ytdlp_search_provider.subprocess.run"
        ) as mock_run:
            mock_run.return_value = _completed_process(stdout=stdout)
            candidates = provider.search_candidates(track, candidate_count=1)

        assert len(candidates) == 1

    def test_should_normalize_bare_video_id_into_full_youtube_url(self) -> None:
        provider = YtDlpSearchProvider()
        track = _track()
        line = json.dumps({"title": "Africa", "url": "FTQbiNvZqaY", "channel": "TotoVEVO", "duration": 295})

        with patch(
            "play_downloader.infrastructure.search.ytdlp_search_provider.subprocess.run"
        ) as mock_run:
            mock_run.return_value = _completed_process(stdout=line)
            candidates = provider.search_candidates(track, candidate_count=1)

        assert candidates[0].url == "https://www.youtube.com/watch?v=FTQbiNvZqaY"

    def test_should_keep_already_full_webpage_url_unchanged(self) -> None:
        provider = YtDlpSearchProvider()
        track = _track()

        with patch(
            "play_downloader.infrastructure.search.ytdlp_search_provider.subprocess.run"
        ) as mock_run:
            mock_run.return_value = _completed_process(stdout=_json_line())
            candidates = provider.search_candidates(track, candidate_count=1)

        assert candidates[0].url == "https://www.youtube.com/watch?v=FTQbiNvZqaY"

    def test_should_skip_entries_without_any_url(self) -> None:
        provider = YtDlpSearchProvider()
        track = _track()
        line_without_url = json.dumps({"title": "No URL", "channel": "X", "duration": 10})
        stdout = "\n".join([line_without_url, _json_line()])

        with patch(
            "play_downloader.infrastructure.search.ytdlp_search_provider.subprocess.run"
        ) as mock_run:
            mock_run.return_value = _completed_process(stdout=stdout)
            candidates = provider.search_candidates(track, candidate_count=2)

        assert len(candidates) == 1
        assert candidates[0].title == "Africa"

    def test_should_default_missing_optional_fields_to_safe_values(self) -> None:
        provider = YtDlpSearchProvider()
        track = _track()
        line = json.dumps({"webpage_url": "https://www.youtube.com/watch?v=abc"})

        with patch(
            "play_downloader.infrastructure.search.ytdlp_search_provider.subprocess.run"
        ) as mock_run:
            mock_run.return_value = _completed_process(stdout=line)
            candidates = provider.search_candidates(track, candidate_count=1)

        assert candidates[0].title == ""
        assert candidates[0].channel == ""
        assert candidates[0].duration == 0


class TestSearchCandidatesErrors:
    def test_should_raise_search_resolution_error_when_subprocess_fails_without_candidates(self) -> None:
        provider = YtDlpSearchProvider()
        track = _track()

        with patch(
            "play_downloader.infrastructure.search.ytdlp_search_provider.subprocess.run"
        ) as mock_run:
            mock_run.return_value = _completed_process(stderr="boom", returncode=1)
            with pytest.raises(SearchResolutionError) as exc_info:
                provider.search_candidates(track, candidate_count=5)

        assert "boom" in str(exc_info.value)
        assert track.title in str(exc_info.value) or track.display_title in str(exc_info.value)

    def test_should_raise_search_resolution_error_when_no_candidates_and_success_returncode(self) -> None:
        provider = YtDlpSearchProvider()
        track = _track()

        with patch(
            "play_downloader.infrastructure.search.ytdlp_search_provider.subprocess.run"
        ) as mock_run:
            mock_run.return_value = _completed_process(stdout="", returncode=0)
            with pytest.raises(SearchResolutionError) as exc_info:
                provider.search_candidates(track, candidate_count=5)

        assert "no valid candidates were returned" in str(exc_info.value)

    def test_should_prefer_returning_candidates_over_raising_when_subprocess_failed_but_parsed_some(
        self,
    ) -> None:
        provider = YtDlpSearchProvider()
        track = _track()

        with patch(
            "play_downloader.infrastructure.search.ytdlp_search_provider.subprocess.run"
        ) as mock_run:
            mock_run.return_value = _completed_process(stdout=_json_line(), stderr="partial failure", returncode=1)
            candidates = provider.search_candidates(track, candidate_count=1)

        assert len(candidates) == 1

    def test_should_append_js_runtime_hint_when_stderr_mentions_missing_runtime(self) -> None:
        provider = YtDlpSearchProvider()
        track = _track()
        stderr = "ERROR: No supported JavaScript runtime could be found on this system"

        with patch(
            "play_downloader.infrastructure.search.ytdlp_search_provider.subprocess.run"
        ) as mock_run:
            mock_run.return_value = _completed_process(stderr=stderr, returncode=1)
            with pytest.raises(SearchResolutionError) as exc_info:
                provider.search_candidates(track, candidate_count=5)

        assert "YTDLP_JS_RUNTIME" in str(exc_info.value)

    def test_should_append_cookies_hint_when_stderr_mentions_age_confirmation(self) -> None:
        provider = YtDlpSearchProvider()
        track = _track()
        stderr = "ERROR: Sign in to confirm your age"

        with patch(
            "play_downloader.infrastructure.search.ytdlp_search_provider.subprocess.run"
        ) as mock_run:
            mock_run.return_value = _completed_process(stderr=stderr, returncode=1)
            with pytest.raises(SearchResolutionError) as exc_info:
                provider.search_candidates(track, candidate_count=5)

        assert "YTDLP_COOKIES_FROM_BROWSER" in str(exc_info.value)

    def test_should_use_default_error_message_when_stderr_is_blank(self) -> None:
        provider = YtDlpSearchProvider()
        track = _track()

        with patch(
            "play_downloader.infrastructure.search.ytdlp_search_provider.subprocess.run"
        ) as mock_run:
            mock_run.return_value = _completed_process(stderr="   ", returncode=1)
            with pytest.raises(SearchResolutionError) as exc_info:
                provider.search_candidates(track, candidate_count=5)

        assert "unknown yt-dlp error" in str(exc_info.value)


class TestRankCandidatesDelegation:
    def test_should_delegate_to_heuristic_scorer_rank_candidates(self) -> None:
        provider = YtDlpSearchProvider()
        track = _track()
        candidates = [
            Candidate(title="Africa", url="https://youtube.com/watch?v=1", channel="Toto", duration=295),
            Candidate(title="Unrelated", url="https://youtube.com/watch?v=2", channel="Someone", duration=10),
        ]

        with patch(
            "play_downloader.infrastructure.search.ytdlp_search_provider.heuristic_scorer.rank_candidates"
        ) as mock_rank:
            mock_rank.return_value = ["sentinel"]
            result = provider.rank_candidates(track, candidates)

        mock_rank.assert_called_once_with(track, candidates)
        assert result == ["sentinel"]

    def test_should_produce_same_result_as_calling_heuristic_scorer_directly(self) -> None:
        from play_downloader.infrastructure.search import heuristic_scorer

        provider = YtDlpSearchProvider()
        track = _track()
        candidates = [
            Candidate(title="Africa", url="https://youtube.com/watch?v=1", channel="Toto", duration=295),
            Candidate(title="Africa (Karaoke Version)", url="https://youtube.com/watch?v=2", channel="Karaoke Co", duration=295),
        ]

        provider_result = provider.rank_candidates(track, candidates)
        direct_result = heuristic_scorer.rank_candidates(track, candidates)

        assert provider_result == direct_result
