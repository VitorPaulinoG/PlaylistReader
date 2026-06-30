"""Testes de `AppApi` (task-007).

Cobre os 17 métodos expostos ao JS, a lógica de roteamento de decisões
(Q-01) e o mecanismo de handoff "Melhorar Busca" (Q-02) - usando
`MagicMock` para `_automated`, `_manual` e `window_provider`. Nenhum
teste desta suíte executa yt-dlp, abre uma janela real ou bloqueia em
`threading.Event` real.

Cenários centrais (ver `acceptanceCriteria` da task-007 em
`agents/tasks.json`):

- Cada delegação ao sub-api correto (choose_yaml_file, load_playlist,
  start_download, abort, choose_output_dir, manual_start_download,
  manual_abort);
- `submit_review_response` roteado para `_automated` quando
  `_automated.active_reporter` não é `None`;
- `submit_review_response` roteado para `_manual` quando apenas
  `_manual.active_reporter` não é `None`;
- `submit_overwrite_decision` segue o mesmo roteamento;
- `trigger_improve_search` armazena reporter em `_paused_for_improve_search`;
- `trigger_improve_search` despacha evento via `evaluate_js` (verifica
  `call_args`);
- `trigger_improve_search` NÃO chama `submit_review_response`;
- `notify_manual_download_complete` chama `submit_review_response(ReviewAction.NEXT)`
  no reporter pausado e limpa `_paused_for_improve_search`;
- `notify_manual_download_complete` com `_paused_for_improve_search=None`
  é no-op sem exceção.
"""

from __future__ import annotations

import json
from unittest.mock import MagicMock

from play_downloader.domain.entities.review_action import ReviewAction
from play_downloader.ui.api.app_api import AppApi


def _make_api(
    window: MagicMock | None = None,
) -> tuple[AppApi, MagicMock, MagicMock, MagicMock]:
    """Cria uma instância de `AppApi` com mocks para todas as dependências.

    Retorna `(api, window, automated_mock, manual_mock)`.
    Os mocks de `_automated` e `_manual` têm `active_reporter` configurado
    como `None` por padrão — altere conforme o cenário do teste.
    O mock de `_review` fica acessível via `api._review`.
    """
    window = window if window is not None else MagicMock()
    automated = MagicMock()
    automated.active_reporter = None
    manual = MagicMock()
    manual.active_reporter = None
    review = MagicMock()

    api = AppApi(
        window_provider=lambda: window,
        automated=automated,
        manual=manual,
        review=review,
    )
    return api, window, automated, manual


# --- Delegações ao AutomatedDownloadApi ---


def test_choose_yaml_file_delegates_to_automated() -> None:
    api, _, automated, _ = _make_api()
    automated.choose_yaml_file.return_value = "/home/user/playlist.yaml"

    result = api.choose_yaml_file()

    automated.choose_yaml_file.assert_called_once_with()
    assert result == "/home/user/playlist.yaml"


def test_choose_yaml_file_returns_none_when_automated_returns_none() -> None:
    api, _, automated, _ = _make_api()
    automated.choose_yaml_file.return_value = None

    result = api.choose_yaml_file()

    assert result is None
    automated.choose_yaml_file.assert_called_once()


def test_load_playlist_delegates_to_automated_with_yaml_path() -> None:
    api, _, automated, _ = _make_api()
    expected = {"name": "My Playlist", "tracks": []}
    automated.load_playlist.return_value = expected

    result = api.load_playlist("/tmp/playlist.yaml")

    automated.load_playlist.assert_called_once_with("/tmp/playlist.yaml")
    assert result == expected


def test_start_download_delegates_to_automated_with_form_data() -> None:
    api, _, automated, _ = _make_api()
    form_data = {"yaml_path": "/tmp/p.yaml", "output_dir": "/tmp/out"}

    api.start_download(form_data)

    automated.start_download.assert_called_once_with(form_data)


def test_abort_delegates_to_automated() -> None:
    api, _, automated, _ = _make_api()

    api.abort()

    automated.abort.assert_called_once_with()


def test_choose_output_dir_delegates_to_automated() -> None:
    api, _, automated, _ = _make_api()
    automated.choose_output_dir.return_value = "/home/user/Music"

    result = api.choose_output_dir()

    automated.choose_output_dir.assert_called_once_with()
    assert result == "/home/user/Music"


def test_choose_output_dir_returns_none_when_dialog_cancelled() -> None:
    api, _, automated, _ = _make_api()
    automated.choose_output_dir.return_value = None

    result = api.choose_output_dir()

    assert result is None


# --- Delegações ao ManualDownloadApi ---


def test_manual_start_download_delegates_to_manual_with_form_data() -> None:
    api, _, _, manual = _make_api()
    form_data = {"title": "Bohemian Rhapsody", "output_dir": "/tmp/music"}

    api.manual_start_download(form_data)

    manual.start_download.assert_called_once_with(form_data)


def test_manual_abort_delegates_to_manual() -> None:
    api, _, _, manual = _make_api()

    api.manual_abort()

    manual.abort.assert_called_once_with()


# --- Roteamento de submit_review_response (Q-01) ---


def test_submit_review_response_routes_to_automated_when_active_reporter_is_set() -> None:
    """submit_review_response deve ser roteado para _automated quando
    _automated.active_reporter não é None."""
    api, _, automated, manual = _make_api()
    automated.active_reporter = MagicMock()  # reporter ativo no automated

    api.submit_review_response("download")

    automated.submit_review_response.assert_called_once_with("download")
    manual.submit_review_response.assert_not_called()


def test_submit_review_response_routes_to_manual_when_only_manual_has_active_reporter() -> None:
    """submit_review_response deve ser roteado para _manual quando
    _automated.active_reporter é None mas _manual.active_reporter não é."""
    api, _, automated, manual = _make_api()
    automated.active_reporter = None
    manual.active_reporter = MagicMock()  # reporter ativo somente no manual

    api.submit_review_response("skip")

    manual.submit_review_response.assert_called_once_with("skip")
    automated.submit_review_response.assert_not_called()


def test_submit_review_response_routes_to_manual_as_fallback_when_no_reporter_active() -> None:
    """Quando nenhum download está ativo, o roteamento vai para _manual que
    lida com o no-op (loga warning sem propagar exceção)."""
    api, _, automated, manual = _make_api()
    automated.active_reporter = None
    manual.active_reporter = None

    api.submit_review_response("next")

    manual.submit_review_response.assert_called_once_with("next")
    automated.submit_review_response.assert_not_called()


# --- Roteamento de submit_overwrite_decision (Q-01) ---


def test_submit_overwrite_decision_routes_to_automated_when_active_reporter_is_set() -> None:
    """submit_overwrite_decision deve ser roteado para _automated quando
    _automated.active_reporter não é None."""
    api, _, automated, manual = _make_api()
    automated.active_reporter = MagicMock()

    api.submit_overwrite_decision("replace")

    automated.submit_overwrite_decision.assert_called_once_with("replace")
    manual.submit_overwrite_decision.assert_not_called()


def test_submit_overwrite_decision_routes_to_manual_when_only_manual_has_active_reporter() -> None:
    """submit_overwrite_decision deve ser roteado para _manual quando apenas
    _manual.active_reporter não é None."""
    api, _, automated, manual = _make_api()
    automated.active_reporter = None
    manual.active_reporter = MagicMock()

    api.submit_overwrite_decision("replace_always")

    manual.submit_overwrite_decision.assert_called_once_with("replace_always")
    automated.submit_overwrite_decision.assert_not_called()


def test_submit_overwrite_decision_routes_to_manual_as_fallback_when_no_reporter_active() -> None:
    api, _, automated, manual = _make_api()
    automated.active_reporter = None
    manual.active_reporter = None

    api.submit_overwrite_decision("skip")

    manual.submit_overwrite_decision.assert_called_once_with("skip")
    automated.submit_overwrite_decision.assert_not_called()


# --- trigger_improve_search (Q-02) ---


def test_trigger_improve_search_stores_automated_reporter_when_active() -> None:
    """trigger_improve_search deve armazenar o reporter do automated em
    _paused_for_improve_search quando _automated.active_reporter não é None."""
    api, _, automated, _ = _make_api()
    reporter_mock = MagicMock()
    automated.active_reporter = reporter_mock

    api.trigger_improve_search({"title": "Come Together", "artists": ["Beatles"]})

    assert api._paused_for_improve_search is reporter_mock


def test_trigger_improve_search_stores_manual_reporter_when_only_manual_active() -> None:
    """trigger_improve_search deve armazenar o reporter do manual em
    _paused_for_improve_search quando apenas _manual.active_reporter não é None."""
    api, _, automated, manual = _make_api()
    automated.active_reporter = None
    reporter_mock = MagicMock()
    manual.active_reporter = reporter_mock

    api.trigger_improve_search({"title": "Yesterday", "artists": ["Beatles"]})

    assert api._paused_for_improve_search is reporter_mock


def test_trigger_improve_search_dispatches_event_via_evaluate_js() -> None:
    """trigger_improve_search deve chamar evaluate_js com CustomEvent
    playDownloader:improveSearchRequested e o payload correto."""
    api, window, _, _ = _make_api(window=MagicMock())
    payload = {"title": "Stairway to Heaven", "artists": ["Led Zeppelin"]}

    api.trigger_improve_search(payload)

    window.evaluate_js.assert_called_once()
    call_args = window.evaluate_js.call_args[0][0]
    assert "playDownloader:improveSearchRequested" in call_args
    assert json.dumps(payload) in call_args


def test_trigger_improve_search_does_not_call_submit_review_response() -> None:
    """trigger_improve_search NÃO deve chamar submit_review_response — a
    thread original permanece bloqueada aguardando notify_manual_download_complete."""
    api, _, automated, manual = _make_api()
    automated.active_reporter = MagicMock()

    api.trigger_improve_search({"title": "Hey Jude", "artists": ["Beatles"]})

    automated.submit_review_response.assert_not_called()
    manual.submit_review_response.assert_not_called()
    # _paused_for_improve_search deve estar setado, mas submit_review_response não chamado
    assert api._paused_for_improve_search is not None


def test_trigger_improve_search_dispatches_with_correct_event_name_format() -> None:
    """O CustomEvent deve ter o formato exato 'playDownloader:improveSearchRequested'."""
    api, window, _, _ = _make_api(window=MagicMock())

    api.trigger_improve_search({"title": "Piano Man", "artists": ["Billy Joel"]})

    js_call = window.evaluate_js.call_args[0][0]
    assert "CustomEvent('playDownloader:improveSearchRequested'" in js_call


def test_trigger_improve_search_with_empty_payload_does_not_raise() -> None:
    """Deve despachar mesmo com payload vazio sem levantar exceção."""
    api, _, _, _ = _make_api()

    api.trigger_improve_search({})

    # Não levantou exceção - ok


# --- notify_manual_download_complete (Q-02) ---


def test_notify_manual_download_complete_calls_submit_review_response_with_next() -> None:
    """notify_manual_download_complete deve chamar submit_review_response(ReviewAction.NEXT)
    no reporter pausado armazenado em _paused_for_improve_search."""
    api, _, automated, _ = _make_api()
    reporter_mock = MagicMock()
    automated.active_reporter = reporter_mock

    # Simular o fluxo completo: trigger_improve_search → notify_manual_download_complete
    api.trigger_improve_search({"title": "Hotel California", "artists": ["Eagles"]})
    api.notify_manual_download_complete()

    reporter_mock.submit_review_response.assert_called_once_with(ReviewAction.NEXT)


def test_notify_manual_download_complete_clears_paused_reporter_after_call() -> None:
    """notify_manual_download_complete deve limpar _paused_for_improve_search = None
    após chamar submit_review_response no reporter pausado."""
    api, _, automated, _ = _make_api()
    automated.active_reporter = MagicMock()

    api.trigger_improve_search({"title": "Bohemian Rhapsody", "artists": ["Queen"]})
    assert api._paused_for_improve_search is not None  # sanidade

    api.notify_manual_download_complete()

    assert api._paused_for_improve_search is None


def test_notify_manual_download_complete_is_noop_when_no_paused_reporter() -> None:
    """notify_manual_download_complete deve ser no-op silencioso quando
    _paused_for_improve_search é None (nenhum handoff ativo)."""
    api, _, _, _ = _make_api()
    assert api._paused_for_improve_search is None

    # Não deve levantar exceção.
    api.notify_manual_download_complete()

    assert api._paused_for_improve_search is None


def test_notify_manual_download_complete_second_call_is_noop() -> None:
    """Chamar notify_manual_download_complete duas vezes consecutivas deve ser
    seguro: a segunda chamada é no-op após a primeira limpar o reporter."""
    api, _, automated, _ = _make_api()
    reporter_mock = MagicMock()
    automated.active_reporter = reporter_mock

    api.trigger_improve_search({"title": "Imagine", "artists": ["John Lennon"]})
    api.notify_manual_download_complete()  # primeira — libera a thread
    api.notify_manual_download_complete()  # segunda — deve ser no-op

    reporter_mock.submit_review_response.assert_called_once_with(ReviewAction.NEXT)


# --- Delegações ao ReviewPlaylistApi (prefixo review_) ---


def test_review_start_delegates_to_review_start_review() -> None:
    """review_start(form_data) deve delegar para _review.start_review(form_data)
    com os mesmos dados, exatamente uma vez."""
    api, _, _, _ = _make_api()
    form_data = {"yaml_path": "/home/user/playlist.yaml", "output_dir": "/home/user/Music"}

    api.review_start(form_data)

    api._review.start_review.assert_called_once_with(form_data)


def test_review_start_passes_form_data_unchanged() -> None:
    """review_start deve repassar form_data sem modificar nenhuma chave ou valor."""
    api, _, _, _ = _make_api()
    form_data = {"yaml_path": "/tmp/my.yaml", "output_dir": "/tmp/output"}

    api.review_start(form_data)

    call_args = api._review.start_review.call_args
    assert call_args[0][0] is form_data


def test_review_start_does_not_call_automated_or_manual() -> None:
    """review_start NÃO deve chamar nenhum método de _automated nem de _manual."""
    api, _, automated, manual = _make_api()
    form_data = {"yaml_path": "/a.yaml", "output_dir": "/dir"}

    api.review_start(form_data)

    automated.start_review.assert_not_called()
    automated.start_download.assert_not_called()
    manual.start_download.assert_not_called()


def test_review_start_with_empty_form_data_delegates_without_raising() -> None:
    """review_start com form_data vazio deve delegar sem levantar exceção
    (a validação de campos é responsabilidade de ReviewPlaylistApi, não de AppApi)."""
    api, _, _, _ = _make_api()

    api.review_start({})

    api._review.start_review.assert_called_once_with({})


# --- Integração leve: trigger_improve_search + notify_manual_download_complete ---


def test_full_improve_search_handoff_flow_with_automated_reporter() -> None:
    """Fluxo completo de handoff com reporter do automated:
    1. automated.active_reporter ativo
    2. trigger_improve_search armazena reporter, despacha evento JS
    3. notify_manual_download_complete libera thread com NEXT, limpa referência
    """
    api, window, automated, manual = _make_api(window=MagicMock())
    reporter_mock = MagicMock()
    automated.active_reporter = reporter_mock
    payload = {"title": "Let It Be", "artists": ["Beatles"]}

    # Passo 1: trigger_improve_search
    api.trigger_improve_search(payload)

    assert api._paused_for_improve_search is reporter_mock
    window.evaluate_js.assert_called_once()
    automated.submit_review_response.assert_not_called()

    # Passo 2: download manual corre; notify_manual_download_complete chamado ao final
    api.notify_manual_download_complete()

    reporter_mock.submit_review_response.assert_called_once_with(ReviewAction.NEXT)
    assert api._paused_for_improve_search is None


def test_full_improve_search_handoff_flow_with_manual_reporter() -> None:
    """Fluxo completo de handoff com reporter do manual (Melhorar Busca
    acionado durante revisão de um Download Manual)."""
    api, window, automated, manual = _make_api(window=MagicMock())
    automated.active_reporter = None
    reporter_mock = MagicMock()
    manual.active_reporter = reporter_mock
    payload = {"title": "Smells Like Teen Spirit", "artists": ["Nirvana"]}

    api.trigger_improve_search(payload)

    assert api._paused_for_improve_search is reporter_mock
    window.evaluate_js.assert_called_once()

    api.notify_manual_download_complete()

    reporter_mock.submit_review_response.assert_called_once_with(ReviewAction.NEXT)
    assert api._paused_for_improve_search is None
