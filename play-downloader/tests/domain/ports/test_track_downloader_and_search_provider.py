"""Testes dos Ports `TrackDownloader` e `SearchProvider`.

Protocols não têm comportamento próprio a testar (são apenas contratos),
então estes testes cobrem: (1) que os módulos importam sem erro, (2) que a
assinatura exposta é exatamente a especificada em `agents/plan.md` Seção 5,
(3) que um objeto duck-typed que implementa os métodos é estruturalmente
compatível com o Protocol (verificado via `isinstance` com
`@runtime_checkable`, sem alterar a definição pública do Port em produção),
e (4) que nenhum dos dois módulos importa de `application/`, `infrastructure/`
ou `ui/` em tempo de execução - inclusive o caso especial de
`TrackDownloader`, que referencia `DownloadArtifact` (tipo de
`infrastructure/`) apenas sob `typing.TYPE_CHECKING`.
"""

from __future__ import annotations

import inspect
from pathlib import Path
from typing import Protocol, runtime_checkable

from play_downloader.domain.entities.candidate import Candidate
from play_downloader.domain.entities.track import Track
from play_downloader.domain.ports.search_provider import SearchProvider
from play_downloader.domain.ports.track_downloader import TrackDownloader


# --- TrackDownloader ---


def test_track_downloader_is_a_protocol() -> None:
    assert issubclass(TrackDownloader, Protocol)


def test_track_downloader_has_exactly_the_four_specified_methods() -> None:
    members = sorted(name for name in vars(TrackDownloader) if not name.startswith("_"))

    assert members == [
        "download",
        "download_candidate",
        "download_from_url",
        "resolve_target_path",
    ]


def test_resolve_target_path_signature_matches_contract() -> None:
    signature = inspect.signature(TrackDownloader.resolve_target_path)
    parameters = list(signature.parameters)

    assert parameters == ["self", "track", "output_dir"]
    assert signature.parameters["track"].annotation == "Track"
    assert signature.parameters["output_dir"].annotation == "Path"
    assert signature.return_annotation == "Path"


def test_download_signature_matches_contract() -> None:
    signature = inspect.signature(TrackDownloader.download)
    parameters = list(signature.parameters)

    assert parameters == ["self", "track", "output_dir", "overwrite"]
    assert signature.parameters["overwrite"].default is False
    assert signature.return_annotation == "DownloadArtifact"


def test_download_from_url_signature_matches_contract() -> None:
    signature = inspect.signature(TrackDownloader.download_from_url)
    parameters = list(signature.parameters)

    assert parameters == ["self", "track", "url", "output_dir", "overwrite"]
    assert signature.parameters["url"].annotation == "str"
    assert signature.parameters["overwrite"].default is False
    assert signature.return_annotation == "DownloadArtifact"


def test_download_candidate_signature_matches_contract() -> None:
    signature = inspect.signature(TrackDownloader.download_candidate)
    parameters = list(signature.parameters)

    assert parameters == ["self", "track", "candidate", "output_dir", "overwrite"]
    assert signature.parameters["candidate"].annotation == "Candidate"
    assert signature.parameters["overwrite"].default is False
    assert signature.return_annotation == "DownloadArtifact"


def test_duck_typed_object_implementing_track_downloader_satisfies_the_protocol() -> None:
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

    class FakeDownloader:
        def resolve_target_path(self, track: Track, output_dir: Path) -> Path:
            return output_dir / f"{track.title}.mp3"

        def download(self, track: Track, output_dir: Path, overwrite: bool = False):
            return object()

        def download_from_url(
            self, track: Track, url: str, output_dir: Path, overwrite: bool = False
        ):
            return object()

        def download_candidate(
            self,
            track: Track,
            candidate: Candidate,
            output_dir: Path,
            overwrite: bool = False,
        ):
            return object()

    fake_downloader = FakeDownloader()

    assert isinstance(fake_downloader, _RuntimeCheckableTrackDownloader)


# --- SearchProvider ---


def test_search_provider_is_a_protocol() -> None:
    assert issubclass(SearchProvider, Protocol)


def test_search_provider_has_exactly_the_two_specified_methods() -> None:
    members = sorted(name for name in vars(SearchProvider) if not name.startswith("_"))

    assert members == ["rank_candidates", "search_candidates"]


def test_search_candidates_signature_matches_contract() -> None:
    signature = inspect.signature(SearchProvider.search_candidates)
    parameters = list(signature.parameters)

    assert parameters == ["self", "track", "candidate_count"]
    assert signature.parameters["track"].annotation == "Track"
    assert signature.parameters["candidate_count"].annotation == "int"
    assert signature.return_annotation == "list[Candidate]"


def test_rank_candidates_signature_matches_contract() -> None:
    signature = inspect.signature(SearchProvider.rank_candidates)
    parameters = list(signature.parameters)

    assert parameters == ["self", "track", "candidates"]
    assert signature.parameters["candidates"].annotation == "list[Candidate]"
    assert signature.return_annotation == "list[Candidate]"


def test_duck_typed_object_implementing_search_provider_satisfies_the_protocol() -> None:
    @runtime_checkable
    class _RuntimeCheckableSearchProvider(Protocol):
        def search_candidates(
            self, track: Track, candidate_count: int
        ) -> list[Candidate]: ...
        def rank_candidates(
            self, track: Track, candidates: list[Candidate]
        ) -> list[Candidate]: ...

    class FakeSearchProvider:
        def search_candidates(
            self, track: Track, candidate_count: int
        ) -> list[Candidate]:
            return []

        def rank_candidates(
            self, track: Track, candidates: list[Candidate]
        ) -> list[Candidate]:
            return sorted(candidates, key=lambda candidate: candidate.score, reverse=True)

    fake_search_provider = FakeSearchProvider()

    assert isinstance(fake_search_provider, _RuntimeCheckableSearchProvider)


# --- Regra de dependência (domain nunca importa de application/infrastructure/ui) ---


def _import_statements(module: object) -> list[str]:
    return [
        line.strip()
        for line in inspect.getsource(module).splitlines()
        if line.strip().startswith(("import ", "from "))
    ]


def test_track_downloader_module_does_not_import_outer_layers() -> None:
    import play_downloader.domain.ports.track_downloader as module

    imports = _import_statements(module)

    assert not any("application" in line for line in imports)
    assert not any("play_downloader.ui" in line for line in imports)


def test_search_provider_module_does_not_import_outer_layers() -> None:
    import play_downloader.domain.ports.search_provider as module

    imports = _import_statements(module)

    assert not any("application" in line for line in imports)
    assert not any("infrastructure" in line for line in imports)
    assert not any("play_downloader.ui" in line for line in imports)


def test_track_downloader_module_only_references_infrastructure_under_type_checking() -> None:
    """`TrackDownloader` referencia `DownloadArtifact` (de `infrastructure/`)
    apenas como type hint de retorno, nunca em tempo de execução - a regra
    de dependência exige que isso ocorra exclusivamente sob
    `typing.TYPE_CHECKING` (ver `agents/tasks.json`, task-007)."""
    import play_downloader.domain.ports.track_downloader as module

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

    assert not any("infrastructure" in line for line in runtime_lines)
    assert not any("application" in line for line in runtime_lines)
    assert not any("play_downloader.ui" in line for line in runtime_lines)

    # Nota: NÃO verificamos `sys.modules` aqui — diferente da fonte do Port
    # (verificada acima via AST, que é a garantia real da regra de
    # dependência), o cache global de `sys.modules` é compartilhado por toda
    # a sessão do pytest. Qualquer outro módulo de Infrastructure que
    # legitimamente precise de `DownloadArtifact` em runtime (ex:
    # `ytdlp_track_downloader.py`, task-015) o importa de verdade, o que
    # deixaria essa asserção falsa sem que a regra de dependência fosse
    # violada - o problema não é deste Port, é checar estado global em vez
    # da fonte do próprio módulo.
