"""Testes de `WebviewDownloadReporter` (task-023).

Cobre os 9 métodos do Port `DownloadReporter` (7 fire-and-forget + 2
bloqueantes), validando, sem nenhum `webview.Window` real:

- que cada método fire-and-forget chama `window.evaluate_js` exatamente uma
  vez, com o nome de evento `playDownloader:<nome>` e um payload JSON válido
  construído pelo ViewModel correspondente (task-022);
- que `review_candidate`/`confirm_overwrite` seguem exatamente a sequência
  `_check_abort()` -> `evaluate_js(...)` -> `<event>.wait()` -> ler resposta
  pendente -> `<event>.clear()` (Seção 5, regra 3 de `agents/plan.md`),
  nunca chamando `.clear()` antes de `.wait()` retornar;
- que os 3 `threading.Event` (abort recebido via construtor, `_review_event`,
  `_overwrite_event`) são completamente isolados entre si;
- que `_check_abort()` é a primeira ação de todos os 9 métodos, levantando
  `KeyboardInterrupt` sem chamar `evaluate_js` quando `abort_event` está
  setado;
- que `submit_review_response`/`submit_overwrite_decision` podem ser
  chamados antes do `wait()` correspondente começar, sem causar deadlock
  (replicando `test_submit_review_response_before_wait_does_not_hang` do
  legado Qt).
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from play_downloader.application.automated_download.download_summary import (
    DownloadSummary,
)
from play_downloader.domain.entities.candidate import Candidate
from play_downloader.domain.entities.download_result import DownloadResult
from play_downloader.domain.entities.download_status import DownloadStatus
from play_downloader.domain.entities.overwrite_decision import OverwriteDecision
from play_downloader.domain.entities.review_action import ReviewAction
from play_downloader.domain.entities.track import Track
from play_downloader.ui.api.view_models.candidate_view_model import CandidateViewModel
from play_downloader.ui.api.view_models.overwrite_view_model import OverwriteViewModel
from play_downloader.ui.api.view_models.summary_view_model import SummaryViewModel
from play_downloader.ui.api.view_models.track_view_model import TrackViewModel
from play_downloader.ui.api.webview_download_reporter import WebviewDownloadReporter


def _make_reporter(
    abort_event: threading.Event | None = None,
) -> tuple[WebviewDownloadReporter, MagicMock]:
    window = MagicMock()
    reporter = WebviewDownloadReporter(
        window=window, abort_event=abort_event or threading.Event()
    )
    return reporter, window


def _evaluated_js(window: MagicMock) -> str:
    window.evaluate_js.assert_called_once()
    (script,), _kwargs = window.evaluate_js.call_args
    return script


def _extract_event_name_and_payload(script: str, expected_event_name: str) -> dict:
    prefix = f"document.dispatchEvent(new CustomEvent('playDownloader:{expected_event_name}', {{ detail: "
    assert script.startswith(prefix), script
    assert script.endswith(" }))"), script
    json_payload = script[len(prefix) : -len(" }))")]
    return json.loads(json_payload)


class TestFireAndForgetNotifications:
    def test_on_collection_started_dispatches_expected_event_and_payload(self) -> None:
        reporter, window = _make_reporter()

        reporter.on_collection_started("My Playlist", 4)

        script = _evaluated_js(window)
        payload = _extract_event_name_and_payload(script, "collectionStarted")
        assert payload == {"label": "My Playlist", "total_tracks": 4}

    def test_on_track_started_dispatches_track_view_model_payload(self) -> None:
        reporter, window = _make_reporter()
        track = Track(title="Imagine", artists=["John Lennon"], album="Imagine", position=1)

        reporter.on_track_started(0, 4, track)

        script = _evaluated_js(window)
        payload = _extract_event_name_and_payload(script, "trackStarted")
        assert payload == TrackViewModel.from_track(track, 0, 4)

    def test_on_track_skipped_dispatches_track_view_model_from_result(self) -> None:
        reporter, window = _make_reporter()
        track = Track(title="Hey Jude", artists=["The Beatles"])
        result = DownloadResult(track=track, status=DownloadStatus.SKIPPED)

        reporter.on_track_skipped(1, 4, result)

        script = _evaluated_js(window)
        payload = _extract_event_name_and_payload(script, "trackSkipped")
        assert payload == TrackViewModel.from_result(result, 1, 4)
        assert payload["status"] == "skipped"

    def test_on_track_downloaded_dispatches_track_view_model_from_result(self) -> None:
        reporter, window = _make_reporter()
        track = Track(title="Imagine", artists=["John Lennon"])
        result = DownloadResult(
            track=track,
            status=DownloadStatus.DOWNLOADED,
            output_path=Path("/music/Imagine.mp3"),
        )

        reporter.on_track_downloaded(2, 4, result)

        script = _evaluated_js(window)
        payload = _extract_event_name_and_payload(script, "trackDownloaded")
        assert payload == TrackViewModel.from_result(result, 2, 4)
        assert payload["output_path"] == "/music/Imagine.mp3"

    def test_on_track_failed_dispatches_track_view_model_from_result(self) -> None:
        reporter, window = _make_reporter()
        track = Track(title="Lost Track", artists=[])
        result = DownloadResult(
            track=track, status=DownloadStatus.FAILED, error="yt-dlp exited with code 1"
        )

        reporter.on_track_failed(3, 4, result)

        script = _evaluated_js(window)
        payload = _extract_event_name_and_payload(script, "trackFailed")
        assert payload == TrackViewModel.from_result(result, 3, 4)
        assert payload["error"] == "yt-dlp exited with code 1"

    def test_on_track_unresolved_dispatches_track_view_model_from_result(self) -> None:
        reporter, window = _make_reporter()
        track = Track(title="Mystery Track", artists=["Mystery Artist"])
        result = DownloadResult(track=track, status=DownloadStatus.UNRESOLVED)

        reporter.on_track_unresolved(0, 1, result)

        script = _evaluated_js(window)
        payload = _extract_event_name_and_payload(script, "trackUnresolved")
        assert payload == TrackViewModel.from_result(result, 0, 1)

    def test_on_collection_finished_dispatches_summary_view_model_payload(self) -> None:
        reporter, window = _make_reporter()
        summary = DownloadSummary(
            label="My Playlist",
            total_tracks=4,
            downloaded_count=2,
            skipped_count=1,
            unresolved_count=1,
            failed_count=0,
            results=[],
        )

        reporter.on_collection_finished(summary)

        script = _evaluated_js(window)
        payload = _extract_event_name_and_payload(script, "collectionFinished")
        assert payload == SummaryViewModel.from_summary(summary)


class TestCheckAbortOnAllNineMethods:
    """`_check_abort()` é a primeira ação de TODOS os 9 métodos do Port."""

    def test_on_collection_started_raises_keyboard_interrupt_without_dispatch(self) -> None:
        abort_event = threading.Event()
        abort_event.set()
        reporter, window = _make_reporter(abort_event)

        with pytest.raises(KeyboardInterrupt):
            reporter.on_collection_started("My Playlist", 4)

        window.evaluate_js.assert_not_called()

    def test_on_track_started_raises_keyboard_interrupt_without_dispatch(self) -> None:
        abort_event = threading.Event()
        abort_event.set()
        reporter, window = _make_reporter(abort_event)
        track = Track(title="Imagine", artists=["John Lennon"])

        with pytest.raises(KeyboardInterrupt):
            reporter.on_track_started(0, 1, track)

        window.evaluate_js.assert_not_called()

    def test_on_track_skipped_raises_keyboard_interrupt_without_dispatch(self) -> None:
        abort_event = threading.Event()
        abort_event.set()
        reporter, window = _make_reporter(abort_event)
        track = Track(title="Hey Jude", artists=["The Beatles"])
        result = DownloadResult(track=track, status=DownloadStatus.SKIPPED)

        with pytest.raises(KeyboardInterrupt):
            reporter.on_track_skipped(0, 1, result)

        window.evaluate_js.assert_not_called()

    def test_on_track_downloaded_raises_keyboard_interrupt_without_dispatch(self) -> None:
        abort_event = threading.Event()
        abort_event.set()
        reporter, window = _make_reporter(abort_event)
        track = Track(title="Imagine", artists=["John Lennon"])
        result = DownloadResult(track=track, status=DownloadStatus.DOWNLOADED)

        with pytest.raises(KeyboardInterrupt):
            reporter.on_track_downloaded(0, 1, result)

        window.evaluate_js.assert_not_called()

    def test_on_track_failed_raises_keyboard_interrupt_without_dispatch(self) -> None:
        abort_event = threading.Event()
        abort_event.set()
        reporter, window = _make_reporter(abort_event)
        track = Track(title="Lost Track", artists=[])
        result = DownloadResult(track=track, status=DownloadStatus.FAILED, error="boom")

        with pytest.raises(KeyboardInterrupt):
            reporter.on_track_failed(0, 1, result)

        window.evaluate_js.assert_not_called()

    def test_on_track_unresolved_raises_keyboard_interrupt_without_dispatch(self) -> None:
        abort_event = threading.Event()
        abort_event.set()
        reporter, window = _make_reporter(abort_event)
        track = Track(title="Mystery Track", artists=[])
        result = DownloadResult(track=track, status=DownloadStatus.UNRESOLVED)

        with pytest.raises(KeyboardInterrupt):
            reporter.on_track_unresolved(0, 1, result)

        window.evaluate_js.assert_not_called()

    def test_on_collection_finished_raises_keyboard_interrupt_without_dispatch(self) -> None:
        abort_event = threading.Event()
        abort_event.set()
        reporter, window = _make_reporter(abort_event)
        summary = DownloadSummary(
            label="My Playlist",
            total_tracks=0,
            downloaded_count=0,
            skipped_count=0,
            unresolved_count=0,
            failed_count=0,
            results=[],
        )

        with pytest.raises(KeyboardInterrupt):
            reporter.on_collection_finished(summary)

        window.evaluate_js.assert_not_called()

    def test_review_candidate_raises_keyboard_interrupt_without_dispatch(self) -> None:
        abort_event = threading.Event()
        abort_event.set()
        reporter, window = _make_reporter(abort_event)
        track = Track(title="Imagine", artists=["John Lennon"])
        candidate = Candidate(
            title="Imagine (Official Video)",
            url="https://www.youtube.com/watch?v=abc",
            channel="John Lennon",
            duration=185,
        )

        with pytest.raises(KeyboardInterrupt):
            reporter.review_candidate(track, 0, 1, candidate)

        window.evaluate_js.assert_not_called()

    def test_confirm_overwrite_raises_keyboard_interrupt_without_dispatch(self) -> None:
        abort_event = threading.Event()
        abort_event.set()
        reporter, window = _make_reporter(abort_event)
        track = Track(title="Hey Jude", artists=["The Beatles"])

        with pytest.raises(KeyboardInterrupt):
            reporter.confirm_overwrite(track, Path("/music/Hey Jude.mp3"))

        window.evaluate_js.assert_not_called()

    def test_check_abort_does_not_raise_when_event_not_set(self) -> None:
        reporter, _window = _make_reporter()
        reporter._check_abort()  # não deve levantar nada


class TestReviewCandidateBlockingContract:
    def test_review_candidate_dispatches_candidate_ready_event_with_expected_payload(
        self,
    ) -> None:
        reporter, window = _make_reporter()
        track = Track(title="Imagine", artists=["John Lennon"])
        candidate = Candidate(
            title="John Lennon - Imagine (Official Video)",
            url="https://www.youtube.com/watch?v=abc123",
            channel="John Lennon",
            duration=185,
            score=87.5,
            reasons=["title_exact_match"],
        )

        def _respond_immediately() -> None:
            reporter.submit_review_response(ReviewAction.DOWNLOAD)

        threading.Timer(0.01, _respond_immediately).start()
        action = reporter.review_candidate(track, 1, 5, candidate)

        assert action is ReviewAction.DOWNLOAD
        script = _evaluated_js(window)
        payload = _extract_event_name_and_payload(script, "candidateReady")
        assert payload == CandidateViewModel.from_candidate(track, 1, 5, candidate)

    @pytest.mark.parametrize(
        "action",
        [ReviewAction.DOWNLOAD, ReviewAction.NEXT, ReviewAction.SKIP, ReviewAction.ABORT],
    )
    def test_review_candidate_returns_exact_action_submitted(
        self, action: ReviewAction
    ) -> None:
        reporter, _window = _make_reporter()
        track = Track(title="Imagine", artists=["John Lennon"])
        candidate = Candidate(
            title="Imagine", url="https://www.youtube.com/watch?v=abc", channel="c", duration=10
        )

        threading.Timer(0.01, reporter.submit_review_response, args=(action,)).start()
        result = reporter.review_candidate(track, 0, 1, candidate)

        assert result is action

    def test_review_candidate_clears_event_only_after_wait_returns(self) -> None:
        """Verifica explicitamente a ordem wait() -> ler resposta -> clear()
        (Seção 5, regra 3 de agents/plan.md) - nunca clear() antes do wait()
        retornar."""
        reporter, _window = _make_reporter()
        track = Track(title="Imagine", artists=["John Lennon"])
        candidate = Candidate(
            title="Imagine", url="https://www.youtube.com/watch?v=abc", channel="c", duration=10
        )

        call_order: list[str] = []
        original_wait = reporter._review_event.wait
        original_clear = reporter._review_event.clear

        def _tracked_wait(*args: object, **kwargs: object) -> bool:
            call_order.append("wait_start")
            result = original_wait(*args, **kwargs)
            call_order.append("wait_end")
            return result

        def _tracked_clear() -> None:
            call_order.append("clear")
            original_clear()

        reporter._review_event.wait = _tracked_wait  # type: ignore[method-assign]
        reporter._review_event.clear = _tracked_clear  # type: ignore[method-assign]

        threading.Timer(0.01, reporter.submit_review_response, args=(ReviewAction.NEXT,)).start()
        reporter.review_candidate(track, 0, 1, candidate)

        assert call_order == ["wait_start", "wait_end", "clear"]

    def test_review_candidate_reads_pending_response_before_clearing_pending_state(
        self,
    ) -> None:
        """A resposta pendente é lida (e retornada) antes de
        `_pending_review_response` ser zerado por `clear()`."""
        reporter, _window = _make_reporter()
        track = Track(title="Imagine", artists=["John Lennon"])
        candidate = Candidate(
            title="Imagine", url="https://www.youtube.com/watch?v=abc", channel="c", duration=10
        )

        threading.Timer(0.01, reporter.submit_review_response, args=(ReviewAction.SKIP,)).start()
        action = reporter.review_candidate(track, 0, 1, candidate)

        assert action is ReviewAction.SKIP
        assert reporter._pending_review_response is None
        assert not reporter._review_event.is_set()

    def test_submit_review_response_before_wait_does_not_hang(self) -> None:
        """Réplica do teste documentado no legado Qt: chamar
        `submit_review_response` ANTES de `review_candidate` começar a
        bloquear não deve causar deadlock."""
        reporter, _window = _make_reporter()
        track = Track(title="Imagine", artists=["John Lennon"])
        candidate = Candidate(
            title="Imagine", url="https://www.youtube.com/watch?v=abc", channel="c", duration=10
        )

        # Resposta submetida antes mesmo de review_candidate ser chamado.
        reporter.submit_review_response(ReviewAction.DOWNLOAD)

        action = reporter.review_candidate(track, 0, 1, candidate)

        assert action is ReviewAction.DOWNLOAD


class TestConfirmOverwriteBlockingContract:
    def test_confirm_overwrite_dispatches_overwrite_conflict_event_with_expected_payload(
        self,
    ) -> None:
        reporter, window = _make_reporter()
        track = Track(title="Hey Jude", artists=["The Beatles"])
        existing_path = Path("/music/output/Hey Jude.mp3")

        threading.Timer(
            0.01, reporter.submit_overwrite_decision, args=(OverwriteDecision.REPLACE,)
        ).start()
        decision = reporter.confirm_overwrite(track, existing_path)

        assert decision is OverwriteDecision.REPLACE
        script = _evaluated_js(window)
        payload = _extract_event_name_and_payload(script, "overwriteConflict")
        assert payload == OverwriteViewModel.from_track(track, existing_path)

    @pytest.mark.parametrize(
        "decision",
        [OverwriteDecision.REPLACE, OverwriteDecision.SKIP, OverwriteDecision.REPLACE_ALWAYS],
    )
    def test_confirm_overwrite_returns_exact_decision_submitted(
        self, decision: OverwriteDecision
    ) -> None:
        reporter, _window = _make_reporter()
        track = Track(title="Hey Jude", artists=["The Beatles"])

        threading.Timer(
            0.01, reporter.submit_overwrite_decision, args=(decision,)
        ).start()
        result = reporter.confirm_overwrite(track, Path("/music/Hey Jude.mp3"))

        assert result is decision

    def test_confirm_overwrite_clears_event_only_after_wait_returns(self) -> None:
        reporter, _window = _make_reporter()
        track = Track(title="Hey Jude", artists=["The Beatles"])

        call_order: list[str] = []
        original_wait = reporter._overwrite_event.wait
        original_clear = reporter._overwrite_event.clear

        def _tracked_wait(*args: object, **kwargs: object) -> bool:
            call_order.append("wait_start")
            result = original_wait(*args, **kwargs)
            call_order.append("wait_end")
            return result

        def _tracked_clear() -> None:
            call_order.append("clear")
            original_clear()

        reporter._overwrite_event.wait = _tracked_wait  # type: ignore[method-assign]
        reporter._overwrite_event.clear = _tracked_clear  # type: ignore[method-assign]

        threading.Timer(
            0.01, reporter.submit_overwrite_decision, args=(OverwriteDecision.SKIP,)
        ).start()
        reporter.confirm_overwrite(track, Path("/music/Hey Jude.mp3"))

        assert call_order == ["wait_start", "wait_end", "clear"]

    def test_confirm_overwrite_reads_pending_decision_before_clearing_pending_state(
        self,
    ) -> None:
        reporter, _window = _make_reporter()
        track = Track(title="Hey Jude", artists=["The Beatles"])

        threading.Timer(
            0.01, reporter.submit_overwrite_decision, args=(OverwriteDecision.REPLACE_ALWAYS,)
        ).start()
        decision = reporter.confirm_overwrite(track, Path("/music/Hey Jude.mp3"))

        assert decision is OverwriteDecision.REPLACE_ALWAYS
        assert reporter._pending_overwrite_decision is None
        assert not reporter._overwrite_event.is_set()

    def test_submit_overwrite_decision_before_wait_does_not_hang(self) -> None:
        reporter, _window = _make_reporter()
        track = Track(title="Hey Jude", artists=["The Beatles"])

        reporter.submit_overwrite_decision(OverwriteDecision.REPLACE)

        decision = reporter.confirm_overwrite(track, Path("/music/Hey Jude.mp3"))

        assert decision is OverwriteDecision.REPLACE


class TestThreeEventsAreIsolated:
    """Os 3 threading.Event (abort/review/overwrite) nunca se misturam."""

    def test_releasing_review_event_does_not_unblock_pending_confirm_overwrite(
        self,
    ) -> None:
        reporter, _window = _make_reporter()
        track = Track(title="Hey Jude", artists=["The Beatles"])

        overwrite_finished = threading.Event()
        overwrite_result: list[OverwriteDecision] = []

        def _run_confirm_overwrite() -> None:
            decision = reporter.confirm_overwrite(track, Path("/music/Hey Jude.mp3"))
            overwrite_result.append(decision)
            overwrite_finished.set()

        worker = threading.Thread(target=_run_confirm_overwrite, daemon=True)
        worker.start()
        # Garante que confirm_overwrite já está bloqueado em _overwrite_event.wait().
        threading.Event().wait(0.02)

        # Libera o Event ERRADO (review) - não deve afetar confirm_overwrite.
        reporter.submit_review_response(ReviewAction.DOWNLOAD)
        assert not overwrite_finished.wait(timeout=0.05)
        assert overwrite_result == []

        # Agora libera o Event correto (overwrite) - desbloqueia de fato.
        reporter.submit_overwrite_decision(OverwriteDecision.SKIP)
        assert overwrite_finished.wait(timeout=1)
        assert overwrite_result == [OverwriteDecision.SKIP]
        worker.join(timeout=1)

    def test_releasing_overwrite_event_does_not_unblock_pending_review_candidate(
        self,
    ) -> None:
        reporter, _window = _make_reporter()
        track = Track(title="Imagine", artists=["John Lennon"])
        candidate = Candidate(
            title="Imagine", url="https://www.youtube.com/watch?v=abc", channel="c", duration=10
        )

        review_finished = threading.Event()
        review_result: list[ReviewAction] = []

        def _run_review_candidate() -> None:
            action = reporter.review_candidate(track, 0, 1, candidate)
            review_result.append(action)
            review_finished.set()

        worker = threading.Thread(target=_run_review_candidate, daemon=True)
        worker.start()
        threading.Event().wait(0.02)

        # Libera o Event ERRADO (overwrite) - não deve afetar review_candidate.
        reporter.submit_overwrite_decision(OverwriteDecision.REPLACE)
        assert not review_finished.wait(timeout=0.05)
        assert review_result == []

        # Agora libera o Event correto (review) - desbloqueia de fato.
        reporter.submit_review_response(ReviewAction.NEXT)
        assert review_finished.wait(timeout=1)
        assert review_result == [ReviewAction.NEXT]
        worker.join(timeout=1)

    def test_abort_event_set_during_pending_review_candidate_does_not_unblock_it(
        self,
    ) -> None:
        """O Event de abort é completamente distinto de `_review_event` -
        setá-lo depois que `review_candidate` já passou pela checagem
        inicial e está bloqueado em `wait()` não desbloqueia o callback
        (apenas a PRÓXIMA chamada a um método do Port levantará
        KeyboardInterrupt)."""
        abort_event = threading.Event()
        reporter, _window = _make_reporter(abort_event)
        track = Track(title="Imagine", artists=["John Lennon"])
        candidate = Candidate(
            title="Imagine", url="https://www.youtube.com/watch?v=abc", channel="c", duration=10
        )

        review_finished = threading.Event()

        def _run_review_candidate() -> None:
            reporter.review_candidate(track, 0, 1, candidate)
            review_finished.set()

        worker = threading.Thread(target=_run_review_candidate, daemon=True)
        worker.start()
        threading.Event().wait(0.02)

        abort_event.set()
        assert not review_finished.wait(timeout=0.05)

        # Libera explicitamente para não deixar a thread de teste pendurada.
        reporter.submit_review_response(ReviewAction.SKIP)
        assert review_finished.wait(timeout=1)
        worker.join(timeout=1)

    def test_abort_event_is_received_via_constructor_not_created_internally(self) -> None:
        abort_event = threading.Event()
        reporter, _window = _make_reporter(abort_event)

        assert reporter._abort_event is abort_event
        assert reporter._review_event is not abort_event
        assert reporter._overwrite_event is not abort_event
        assert reporter._review_event is not reporter._overwrite_event


class TestDispatchPayloadIsJsonSerializable:
    def test_dispatch_builds_valid_custom_event_script(self) -> None:
        reporter, window = _make_reporter()

        reporter._dispatch("customEvent", {"foo": "bar", "n": 1})

        script = _evaluated_js(window)
        assert script == (
            "document.dispatchEvent(new CustomEvent('playDownloader:customEvent', "
            '{ detail: {"foo": "bar", "n": 1} }))'
        )
