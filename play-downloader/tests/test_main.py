"""Testes de `play_downloader.main` (composição real do shell, task-021).

`main()` é a substituição do stub do Backend (DA-01) pela composição real:
chama `webview_app.create_window()` e `webview.start(...)`. Todos os testes
mockam `webview_app.create_window`/`webview.start` - nenhum teste abre uma
janela pywebview real (ver `tests/ui/test_webview_app.py` para os testes de
composição de adapters de `webview_app.create_window` em si).
"""

from __future__ import annotations

import logging
from unittest.mock import MagicMock, patch

import pytest

import play_downloader.main as main_module


def _reset_root_logger_handlers() -> None:
    """`logging.basicConfig` é no-op se o root logger já tem handlers - os
    testes resetam os handlers entre execuções para validar o nível
    configurado de forma isolada e determinística."""
    root_logger = logging.getLogger()
    for handler in list(root_logger.handlers):
        root_logger.removeHandler(handler)


@pytest.fixture(autouse=True)
def _skip_snap_relaunch(monkeypatch: pytest.MonkeyPatch) -> None:
    """Seta o marcador de ambiente limpo para todos os testes deste módulo.

    Sem este fixture, `main()` chamaria `os.execve` (mecanismo de proteção
    contra poluição do Snap) e substituiria o processo de teste — impedindo
    qualquer asserção de rodar.
    """
    monkeypatch.setenv(main_module._CLEAN_LAUNCH_MARKER, "1")


def test_main_calls_create_window_and_webview_start_in_order() -> None:
    """`main()` cria a janela via `webview_app.create_window()` e em seguida
    inicia o loop de eventos via `webview.start(...)` - nunca o contrário."""
    _reset_root_logger_handlers()
    call_order: list[str] = []

    with (
        patch.object(main_module.webview_app, "create_window") as mock_create_window,
        patch.object(main_module.webview, "start") as mock_start,
    ):
        mock_create_window.side_effect = lambda: call_order.append("create_window")
        mock_start.side_effect = lambda **_: call_order.append("start")

        main_module.main()

        mock_create_window.assert_called_once_with()
        mock_start.assert_called_once()
        assert call_order == ["create_window", "start"]


def test_main_defaults_to_info_level_and_debug_false_without_env_var(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sem `PLAY_DOWNLOADER_DEBUG`, o nível de log é INFO e `webview.start`
    recebe `debug=False`."""
    _reset_root_logger_handlers()
    monkeypatch.delenv("PLAY_DOWNLOADER_DEBUG", raising=False)

    with (
        patch.object(main_module.webview_app, "create_window", return_value=MagicMock()),
        patch.object(main_module.webview, "start") as mock_start,
    ):
        main_module.main()

        assert logging.getLogger().level == logging.INFO
        mock_start.assert_called_once_with(debug=False)


def test_main_enables_debug_level_when_env_var_is_set(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`PLAY_DOWNLOADER_DEBUG=1` ativa o nível DEBUG e propaga `debug=True`
    para `webview.start(...)` (docs/details/code-patterns.md)."""
    _reset_root_logger_handlers()
    monkeypatch.setenv("PLAY_DOWNLOADER_DEBUG", "1")

    with (
        patch.object(main_module.webview_app, "create_window", return_value=MagicMock()),
        patch.object(main_module.webview, "start") as mock_start,
    ):
        main_module.main()

        assert logging.getLogger().level == logging.DEBUG
        mock_start.assert_called_once_with(debug=True)


def test_main_does_not_enable_debug_for_values_other_than_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Qualquer valor diferente da string `"1"` (ex: `"true"`, `"0"`) não
    ativa o modo debug - réplica do contrato exato de `os.environ.get(...) ==
    '1'` exigido pelos acceptanceCriteria da task-021."""
    _reset_root_logger_handlers()
    monkeypatch.setenv("PLAY_DOWNLOADER_DEBUG", "true")

    with (
        patch.object(main_module.webview_app, "create_window", return_value=MagicMock()),
        patch.object(main_module.webview, "start") as mock_start,
    ):
        main_module.main()

        assert logging.getLogger().level == logging.INFO
        mock_start.assert_called_once_with(debug=False)


def test_main_relaunches_when_clean_launch_marker_is_absent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sem o marcador `_CLEAN_LAUNCH_MARKER`, `main()` chama
    `_relaunch_with_clean_env()` em vez de abrir a janela."""
    monkeypatch.delenv(main_module._CLEAN_LAUNCH_MARKER, raising=False)

    with (
        patch.object(main_module, "_relaunch_with_clean_env") as mock_relaunch,
        patch.object(main_module.webview_app, "create_window") as mock_create,
        patch.object(main_module.webview, "start") as mock_start,
    ):
        main_module.main()

        mock_relaunch.assert_called_once()
        mock_create.assert_not_called()
        mock_start.assert_not_called()
