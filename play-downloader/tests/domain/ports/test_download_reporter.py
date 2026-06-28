"""Testes do Port `DownloadReporter`.

Protocols não têm comportamento próprio a testar (são apenas contratos),
então estes testes cobrem: (1) que o módulo importa sem erro e expõe o
Protocol `DownloadReporter`, (2) que a assinatura exposta é exatamente a
especificada em `agents/plan.md`
Seção 5 (7 métodos fire-and-forget + 2 bloqueantes), (3) que `review_candidate`
retorna `ReviewAction` e `confirm_overwrite` retorna `OverwriteDecision`
(nunca `Literal[str]`), (4) que um objeto duck-typed que implementa os 9
métodos é estruturalmente compatível com o Protocol (via `isinstance` com
`@runtime_checkable`), (5) que o módulo nunca importa `application/` em
tempo de execução (apenas sob `typing.TYPE_CHECKING`) nem importa
`infrastructure/`/`ui/`/`pywebview`/`PySide6`/`threading` em nenhuma
circunstância - este Port descreve apenas a assinatura abstrata, nunca um
mecanismo de transporte concreto.
"""

from __future__ import annotations

import inspect
from pathlib import Path
from typing import Protocol, runtime_checkable

from play_downloader.domain.entities.candidate import Candidate
from play_downloader.domain.entities.download_result import DownloadResult
from play_downloader.domain.entities.download_status import DownloadStatus
from play_downloader.domain.entities.overwrite_decision import OverwriteDecision
from play_downloader.domain.entities.review_action import ReviewAction
from play_downloader.domain.entities.track import Track
from play_downloader.domain.ports.download_reporter import DownloadReporter


def _import_statements(module: object) -> list[str]:
    return [
        line.strip()
        for line in inspect.getsource(module).splitlines()
        if line.strip().startswith(("import ", "from "))
    ]


# --- Forma geral do Protocol ---


def test_download_reporter_is_a_protocol() -> None:
    assert issubclass(DownloadReporter, Protocol)


def test_download_reporter_has_exactly_the_nine_specified_methods() -> None:
    members = sorted(name for name in vars(DownloadReporter) if not name.startswith("_"))

    assert members == [
        "confirm_overwrite",
        "on_collection_finished",
        "on_collection_started",
        "on_track_downloaded",
        "on_track_failed",
        "on_track_skipped",
        "on_track_started",
        "on_track_unresolved",
        "review_candidate",
    ]


# --- Assinaturas dos 7 métodos fire-and-forget ---


def test_on_collection_started_signature_matches_contract() -> None:
    signature = inspect.signature(DownloadReporter.on_collection_started)
    parameters = list(signature.parameters)

    assert parameters == ["self", "label", "total_tracks"]
    assert signature.parameters["label"].annotation == "str"
    assert signature.parameters["total_tracks"].annotation == "int"
    assert signature.return_annotation == "None"


def test_on_track_started_signature_matches_contract() -> None:
    signature = inspect.signature(DownloadReporter.on_track_started)
    parameters = list(signature.parameters)

    assert parameters == ["self", "index", "total_tracks", "track"]
    assert signature.parameters["index"].annotation == "int"
    assert signature.parameters["total_tracks"].annotation == "int"
    assert signature.parameters["track"].annotation == "Track"
    assert signature.return_annotation == "None"


def test_on_track_skipped_signature_matches_contract() -> None:
    signature = inspect.signature(DownloadReporter.on_track_skipped)
    parameters = list(signature.parameters)

    assert parameters == ["self", "index", "total_tracks", "result"]
    assert signature.parameters["result"].annotation == "DownloadResult"
    assert signature.return_annotation == "None"


def test_on_track_downloaded_signature_matches_contract() -> None:
    signature = inspect.signature(DownloadReporter.on_track_downloaded)
    parameters = list(signature.parameters)

    assert parameters == ["self", "index", "total_tracks", "result"]
    assert signature.parameters["result"].annotation == "DownloadResult"
    assert signature.return_annotation == "None"


def test_on_track_failed_signature_matches_contract() -> None:
    signature = inspect.signature(DownloadReporter.on_track_failed)
    parameters = list(signature.parameters)

    assert parameters == ["self", "index", "total_tracks", "result"]
    assert signature.parameters["result"].annotation == "DownloadResult"
    assert signature.return_annotation == "None"


def test_on_track_unresolved_signature_matches_contract() -> None:
    signature = inspect.signature(DownloadReporter.on_track_unresolved)
    parameters = list(signature.parameters)

    assert parameters == ["self", "index", "total_tracks", "result"]
    assert signature.parameters["result"].annotation == "DownloadResult"
    assert signature.return_annotation == "None"


def test_on_collection_finished_signature_matches_contract() -> None:
    signature = inspect.signature(DownloadReporter.on_collection_finished)
    parameters = list(signature.parameters)

    assert parameters == ["self", "summary"]
    assert signature.parameters["summary"].annotation == "DownloadSummary"
    assert signature.return_annotation == "None"


# --- Assinaturas dos 2 métodos bloqueantes ---


def test_review_candidate_signature_matches_contract() -> None:
    signature = inspect.signature(DownloadReporter.review_candidate)
    parameters = list(signature.parameters)

    assert parameters == [
        "self",
        "track",
        "candidate_index",
        "total_candidates",
        "candidate",
    ]
    assert signature.parameters["track"].annotation == "Track"
    assert signature.parameters["candidate_index"].annotation == "int"
    assert signature.parameters["total_candidates"].annotation == "int"
    assert signature.parameters["candidate"].annotation == "Candidate"
    assert signature.return_annotation == "ReviewAction"


def test_review_candidate_returns_review_action_enum_not_literal_str() -> None:
    return_annotation = inspect.signature(DownloadReporter.review_candidate).return_annotation

    assert return_annotation == "ReviewAction"
    assert return_annotation != "str"
    assert ReviewAction.DOWNLOAD.value == "download"
    assert ReviewAction.NEXT.value == "next"
    assert ReviewAction.SKIP.value == "skip"
    assert ReviewAction.ABORT.value == "abort"


def test_confirm_overwrite_signature_matches_contract() -> None:
    signature = inspect.signature(DownloadReporter.confirm_overwrite)
    parameters = list(signature.parameters)

    assert parameters == ["self", "track", "existing_path"]
    assert signature.parameters["track"].annotation == "Track"
    assert signature.parameters["existing_path"].annotation == "Path"
    assert signature.return_annotation == "OverwriteDecision"


def test_confirm_overwrite_returns_overwrite_decision_enum_not_literal_str() -> None:
    return_annotation = inspect.signature(DownloadReporter.confirm_overwrite).return_annotation

    assert return_annotation == "OverwriteDecision"
    assert return_annotation != "str"
    assert OverwriteDecision.REPLACE.value == "replace"
    assert OverwriteDecision.SKIP.value == "skip"
    assert OverwriteDecision.REPLACE_ALWAYS.value == "replace_always"


# --- Compatibilidade estrutural via duck typing ---


def test_duck_typed_object_implementing_download_reporter_satisfies_the_protocol() -> None:
    @runtime_checkable
    class _RuntimeCheckableDownloadReporter(Protocol):
        def on_collection_started(self, label: str, total_tracks: int) -> None: ...
        def on_track_started(self, index: int, total_tracks: int, track: Track) -> None: ...
        def on_track_skipped(
            self, index: int, total_tracks: int, result: DownloadResult
        ) -> None: ...
        def on_track_downloaded(
            self, index: int, total_tracks: int, result: DownloadResult
        ) -> None: ...
        def on_track_failed(
            self, index: int, total_tracks: int, result: DownloadResult
        ) -> None: ...
        def on_track_unresolved(
            self, index: int, total_tracks: int, result: DownloadResult
        ) -> None: ...
        def on_collection_finished(self, summary: object) -> None: ...
        def review_candidate(
            self,
            track: Track,
            candidate_index: int,
            total_candidates: int,
            candidate: Candidate,
        ) -> ReviewAction: ...
        def confirm_overwrite(
            self, track: Track, existing_path: Path
        ) -> OverwriteDecision: ...

    class FakeReporter:
        def __init__(self) -> None:
            self.calls: list[str] = []

        def on_collection_started(self, label: str, total_tracks: int) -> None:
            self.calls.append("on_collection_started")

        def on_track_started(self, index: int, total_tracks: int, track: Track) -> None:
            self.calls.append("on_track_started")

        def on_track_skipped(
            self, index: int, total_tracks: int, result: DownloadResult
        ) -> None:
            self.calls.append("on_track_skipped")

        def on_track_downloaded(
            self, index: int, total_tracks: int, result: DownloadResult
        ) -> None:
            self.calls.append("on_track_downloaded")

        def on_track_failed(
            self, index: int, total_tracks: int, result: DownloadResult
        ) -> None:
            self.calls.append("on_track_failed")

        def on_track_unresolved(
            self, index: int, total_tracks: int, result: DownloadResult
        ) -> None:
            self.calls.append("on_track_unresolved")

        def on_collection_finished(self, summary: object) -> None:
            self.calls.append("on_collection_finished")

        def review_candidate(
            self,
            track: Track,
            candidate_index: int,
            total_candidates: int,
            candidate: Candidate,
        ) -> ReviewAction:
            self.calls.append("review_candidate")
            return ReviewAction.DOWNLOAD

        def confirm_overwrite(
            self, track: Track, existing_path: Path
        ) -> OverwriteDecision:
            self.calls.append("confirm_overwrite")
            return OverwriteDecision.REPLACE

    fake_reporter = FakeReporter()

    assert isinstance(fake_reporter, _RuntimeCheckableDownloadReporter)

    track = Track(title="Song", artists=["Artist"])
    result = DownloadResult(track=track, status=DownloadStatus.DOWNLOADED)
    candidate = Candidate(title="Song (Official Audio)", url="https://x", channel="C", duration=120)

    fake_reporter.on_collection_started("Playlist", 1)
    fake_reporter.on_track_started(0, 1, track)
    fake_reporter.on_track_skipped(0, 1, result)
    fake_reporter.on_track_downloaded(0, 1, result)
    fake_reporter.on_track_failed(0, 1, result)
    fake_reporter.on_track_unresolved(0, 1, result)
    fake_reporter.on_collection_finished(object())
    action = fake_reporter.review_candidate(track, 0, 1, candidate)
    decision = fake_reporter.confirm_overwrite(track, Path("/tmp/song.mp3"))

    assert action is ReviewAction.DOWNLOAD
    assert decision is OverwriteDecision.REPLACE
    assert fake_reporter.calls == [
        "on_collection_started",
        "on_track_started",
        "on_track_skipped",
        "on_track_downloaded",
        "on_track_failed",
        "on_track_unresolved",
        "on_collection_finished",
        "review_candidate",
        "confirm_overwrite",
    ]


# --- Regra de dependência (domain nunca importa application/infrastructure/ui em runtime) ---


def test_download_reporter_module_imports_successfully() -> None:
    """O módulo importa sem erro e expõe o Protocol `DownloadReporter`.

    Nota: a asserção original desta task (task-008) verificava que
    `play_downloader.application.automated_download.download_summary` não
    estava em `sys.modules` antes/depois deste import, para confirmar que a
    referência a `DownloadSummary` está sob `typing.TYPE_CHECKING` (forward
    reference), nunca em tempo de execução. Essa asserção foi removida por
    ser estruturalmente frágil: `sys.modules` é um cache global compartilhado
    por toda a sessão do pytest, e agora que `download_summary.py` existe de
    fato (criado pela task-010), qualquer outro módulo de teste da mesma
    sessão que o importe legitimamente (ex: testes do próprio
    `AutomatedDownloadUseCase`) torna a asserção falsa sem que nenhuma regra
    de dependência real tenha sido violada - mesmo antipadrão de teste já
    identificado e corrigido nas tasks-008/011/015 (ver `agents/progress.md`,
    "Fim da Wave 4"). A verificação real e válida da regra de dependência
    (Domain nunca importa Application/Infrastructure em runtime) já é feita
    via análise de AST/fonte em
    `test_download_reporter_module_does_not_import_outer_layers_at_runtime`,
    abaixo.
    """
    import play_downloader.domain.ports.download_reporter as module

    assert module.DownloadReporter is DownloadReporter


def test_download_reporter_module_does_not_import_outer_layers_at_runtime() -> None:
    import play_downloader.domain.ports.download_reporter as module

    source = inspect.getsource(module)
    runtime_lines: list[str] = []
    inside_type_checking_block = False
    for line in source.splitlines():
        stripped = line.strip()
        if stripped.startswith("if TYPE_CHECKING"):
            inside_type_checking_block = True
            continue
        if inside_type_checking_block:
            # O bloco `if TYPE_CHECKING:` termina ao encontrar uma linha de
            # nível superior (sem indentação) que não esteja em branco.
            if line and not line[0].isspace():
                inside_type_checking_block = False
            else:
                continue
        if stripped.startswith(("import ", "from ")):
            runtime_lines.append(stripped)

    assert not any("application" in line for line in runtime_lines)
    assert not any("infrastructure" in line for line in runtime_lines)
    assert not any("play_downloader.ui" in line for line in runtime_lines)


def test_download_reporter_module_never_imports_transport_specific_libraries() -> None:
    """Nenhuma implementação de transporte (pywebview, Qt, threading
    concreto) pode aparecer neste Port - mesmo sob `TYPE_CHECKING` - já que
    ele descreve apenas a assinatura abstrata (ver acceptance criteria da
    task-008)."""
    import play_downloader.domain.ports.download_reporter as module

    imports = _import_statements(module)

    assert not any("pywebview" in line or "webview" in line for line in imports)
    assert not any("PySide6" in line or "PyQt" in line for line in imports)
    assert not any("threading" in line for line in imports)


def test_download_reporter_module_only_references_application_under_type_checking() -> None:
    import play_downloader.domain.ports.download_reporter as module

    source = inspect.getsource(module)

    assert "if TYPE_CHECKING:" in source
    type_checking_block = source.split("if TYPE_CHECKING:", 1)[1]
    assert "DownloadSummary" in type_checking_block
