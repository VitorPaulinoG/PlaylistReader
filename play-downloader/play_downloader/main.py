"""Entry point de console do pacote `play_downloader`.

Substitui o stub minimo do Backend (DA-01 em agents/plan.md) pela composicao
real do shell desktop (Fase 5/task-021 de agents/plan.md): `main()` configura
o logging centralizado da aplicacao (unico `logging.basicConfig` de todo o
processo, conforme docs/details/code-patterns.md), cria a janela pywebview
via `ui/webview_app.create_window()` (DI manual dos adapters reais de
Infrastructure) e bloqueia em `webview.start(...)` ate o usuario fechar a
janela.

A assinatura publica de `main()` permanece compativel com o entry point de
console `play-downloader = play_downloader.main:main` ja registrado em
`pyproject.toml` pelo Backend - apenas o corpo da funcao foi substituido.
"""

from __future__ import annotations

import logging
import os
import sys

import webview

from play_downloader.ui import webview_app

logger = logging.getLogger(__name__)

_DEBUG_ENV_VAR = "PLAY_DOWNLOADER_DEBUG"

# Marcador que impede loop infinito no mecanismo de re-launch.
_CLEAN_LAUNCH_MARKER = "_PLAY_DOWNLOADER_CLEAN_ENV"


def _relaunch_with_clean_env() -> None:
    """Re-executa este processo sem variaveis que causam conflito com libs do
    sistema.

    O VS Code instalado via Snap (base: core20) injeta no terminal integrado
    variaveis que apontam modulos GTK/GIO para versoes compiladas contra o
    glibc antigo do core20 snap (Ubuntu 20.04, glibc 2.31). Quando o
    WebKitGTK do Ubuntu atual (glibc 2.41) tenta carregar esses modulos,
    ocorre "symbol lookup error: libpthread.so.0: undefined symbol
    __libc_pthread_init, version GLIBC_PRIVATE".

    As variaveis problematicas sao GIO_MODULE_DIR (modulos GIO compilados
    pelo electron-launch do VS Code snap a partir de /snap/core20), GTK_PATH,
    GTK_EXE_PREFIX, GDK_PIXBUF_MODULEDIR e similares — alem de LD_LIBRARY_PATH.

    Usa os.execve para substituir o processo atual por uma copia com ambiente
    limpo. A variavel _CLEAN_LAUNCH_MARKER impede loop infinito.
    """
    _SNAP_GTK_VARS = frozenset({
        "LD_LIBRARY_PATH", "LD_PRELOAD", "LD_AUDIT",
        "GIO_MODULE_DIR",
        "GTK_PATH", "GTK_EXE_PREFIX", "GTK_IM_MODULE_FILE", "GTK_IM_MODULE_DIR",
        "GDK_PIXBUF_MODULE_FILE", "GDK_PIXBUF_MODULEDIR",
        "GSETTINGS_SCHEMA_DIR",
    })
    clean_env = {}
    for k, v in os.environ.items():
        if k.startswith("SNAP"):
            continue
        if k in _SNAP_GTK_VARS:
            continue
        if "/snap/core" in v:
            continue
        clean_env[k] = v
    clean_env[_CLEAN_LAUNCH_MARKER] = "1"
    os.execve(
        sys.executable,
        [sys.executable, "-m", "play_downloader.main", *sys.argv[1:]],
        clean_env,
    )


def main() -> None:
    """Ponto de entrada de console.

    Configura o logging centralizado (nivel INFO por padrao, DEBUG quando a
    variavel de ambiente `PLAY_DOWNLOADER_DEBUG=1` esta definida), cria a
    janela pywebview via `webview_app.create_window()` (composicao/DI manual
    dos adapters reais de Infrastructure) e inicia o loop de eventos do
    pywebview (`webview.start(...)`), bloqueando o processo principal ate a
    janela ser encerrada pelo usuario.
    """
    # Primeira execucao: relanca sem LD_LIBRARY_PATH do Snap antes de carregar
    # WebKitGTK. Segunda execucao (marcador presente): segue normalmente.
    if not os.environ.get(_CLEAN_LAUNCH_MARKER):
        _relaunch_with_clean_env()
        return  # nunca chegara aqui — execve substitui o processo

    debug = os.environ.get(_DEBUG_ENV_VAR) == "1"
    logging.basicConfig(level=logging.DEBUG if debug else logging.INFO)

    logger.info("play-downloader: iniciando shell desktop (debug=%s).", debug)
    webview_app.create_window()
    webview.start(debug=debug)


if __name__ == "__main__":
    main()
