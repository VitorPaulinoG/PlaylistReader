# play-downloader

Reescrita de `playlist-downloader` + `playlist-downloader-ui` (mantidos como referência, não removidos) com foco em extensibilidade: o domínio deixa de ser modelado em torno de flags de CLI (um único `DownloadOptions` compartilhado pelos 3 modos) e passa a ter um caso de uso por feature, e a UI deixa de ser Qt Widgets para virar uma interface HTML/CSS real, renderizada via [`pywebview`](https://pywebview.flowrl.com/).

## Status

**Sprint 1 concluída** (`feat-shell-download-automatizado`): shell da aplicação (3 abas) + **Download Automatizado** completo e funcional, com 385 testes automatizados passando.

| Feature | Status |
|---|---|
| Download Automatizado | ✅ Implementado |
| Download Manual | 🚧 Placeholder na UI — planejado para a Sprint 2 |
| Revisar Playlist | 🚧 Placeholder na UI — planejado para a Sprint 3 |
| Preview de vídeo do candidato | 📋 Backlog — planejado para a Sprint 4 |

## Requisitos

- Python >= 3.11
- [FFmpeg](https://ffmpeg.org/) disponível no `PATH` (usado pelo `yt-dlp` para extrair áudio)
- Runtime de webview do sistema operacional, consumido pelo `pywebview`:
  - **Linux:** WebKitGTK + PyGObject (`python3-gi`) ou Qt + `qtpy`/PySide6
  - **Windows:** WebView2 Runtime (já vem instalado no Windows 10/11 atualizados)
  - **macOS:** WebKit nativo (incluído no sistema)

## Instalação

```bash
cd play-downloader
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev,ui]"
```

- `dev` — `pytest`/`pytest-cov`, para rodar a suíte de testes
- `ui` — `pywebview`, necessário para abrir a aplicação desktop

> **Linux — `ModuleNotFoundError: No module named 'gi'`:** o `pywebview` não traz o binding GTK (`gi`) como dependência pip — ele depende de biblioteca de sistema. Confirme que o sistema tem `python3-gi` instalado (`sudo apt install python3-gi gir1.2-webkit2-4.1` no Ubuntu/Debian — geralmente já vem em ambientes desktop GNOME) e **recrie o venv com `--system-site-packages`** para ele herdar o binding do sistema:
> ```bash
> rm -rf .venv
> python3 -m venv --system-site-packages .venv
> source .venv/bin/activate
> pip install -e ".[dev,ui]"
> ```
> (`pip install pygobject` direto no venv falha sem `pkg-config`/headers de build do `cairo` — herdar do sistema é o caminho mais simples.)
>
> **Linux — `symbol lookup error: libpthread.so.0: undefined symbol __libc_pthread_init`:** ocorre quando o app é iniciado a partir do **terminal integrado do VS Code instalado como Snap** (`snap list | grep code`). O VS Code snap (base `core20`, Ubuntu 20.04) injeta variáveis de ambiente (`GIO_MODULE_DIR`, `GTK_PATH`, `GTK_EXE_PREFIX`, etc.) que apontam módulos GTK/GIO para versões compiladas contra o glibc antigo (`core20`, glibc 2.31), incompatível com o WebKitGTK do Ubuntu atual.
>
> O app detecta esse cenário automaticamente e se re-executa com ambiente limpo — na maioria dos casos o erro some após a primeira tentativa. Se persistir, use um **terminal fora do VS Code** (atalho padrão do GNOME: `Ctrl+Alt+T`) para rodar o app:
> ```bash
> cd ~/Documentos/projects/playlist-ops/play-downloader
> source .venv/bin/activate
> play-downloader
> ```

## Uso

```bash
play-downloader
# ou, sem instalar o entry point:
python -m play_downloader.main
```

Variáveis de ambiente:

| Variável | Efeito |
|---|---|
| `PLAY_DOWNLOADER_DEBUG=1` | Logging em nível `DEBUG` e abre as ferramentas de desenvolvedor da webview |

## Desenvolvimento

```bash
pytest                    # suíte completa
pytest --cov=play_downloader --cov-report=term-missing
```

Estrutura de código (ports & adapters / hexagonal — ver `docs/architecture.md` para detalhes):

```
play_downloader/
├── domain/           # entities, ports (Protocols), erros — sem dependências externas
├── application/      # casos de uso (um por feature) + suas Options tipadas
├── infrastructure/   # adapters concretos (yt-dlp, YAML, ID3, writers de relatório)
└── ui/                # shell pywebview, classes Api, ViewModels, assets HTML/CSS/JS
```

## Features

1. **Download Automatizado** — baixa uma playlist inteira a partir de um arquivo YAML (mesma ideia do `playlist-downloader` atual).
2. **Download Manual** — busca detalhada por título, artistas, álbum, posição (na faixa) e URL opcional. Se a URL for informada, o download é direto e os campos de metadados (título/artistas/álbum) só servem para popular o ID3 do arquivo final — não disparam busca.
3. **Revisar Playlist** — compara um YAML de playlist com um diretório já baixado e lista as músicas faltantes.

## Opções

- **Heuristic Search** (junção de smart search + review search): disponível em Download Automatizado e Download Manual. Quando habilitada, um checkbox adicional "Com Revisão" liga/desliga o modo review.
- **Paginação** (`size`/`offset`): disponível apenas em Download Automatizado.
- **Overwrite**: nunca é escolhido antecipadamente. Ao detectar conflito com arquivo existente, a aplicação abre um modal perguntando se deve substituir — com opção de marcar "sempre substituir" para o restante da operação.

### Painel de Revisão (quando Heuristic Search + Revisão estão ativos)

Painel lateral direito com os detalhes do candidato atual (título, URL, canal, duração, score, motivos) e 4 ações:

- **Confirmar** — baixa o candidato atual.
- **Próximo** — vai para o próximo candidato do mesmo item.
- **Melhorar Busca** — ver fluxo abaixo. *(habilitado a partir da Sprint 2 — nesta sprint o botão existe na UI, mas fica desabilitado)*
- **Pular** — descarta a música atual da sequência (sem baixar) e segue para a próxima.

Não existe "Abortar" dentro do painel de Revisão — abortar só está disponível no painel de Progresso (visível durante qualquer execução, com ou sem review).

## Fluxo especial: "Melhorar Busca" *(planejado — Sprint 2)*

Quando o usuário clica em "Melhorar Busca" durante a Revisão (de Download Automatizado ou Manual):

1. A aba ativa troca automaticamente para **Download Manual**, com os campos de busca pré-preenchidos com os dados do candidato/música atual.
2. A busca manual feita a partir daqui **não usa Heuristic Search** — é uma busca direta.
3. A sequência de revisão original (de onde o usuário saiu) **não é interrompida**: ela fica em espera. Após o download manual ser concluído (ou cancelado), a aplicação retorna à aba/sequência original, continuando a partir da **próxima** música.

## UI/UX

Layout base (abas A: Download Automatizado / Download Manual / Revisar Playlist):

```
┏━━━━━━━━━━━━━━━━━━━━━━━━┯━━━━━━━━━━━┓
┃          ( A )         │           ┃   A. Abas das 3 features
┠────────────────────────┤           ┃
┃          ( B )         │           ┃   B. Paths de entrada/saída (varia por aba)
┠────────────────────────┤           ┃
┃                        │           ┃
┃          ( C )         │           ┃   C. Visualizador da playlist (nome editável + tabela)
┃                        │   ( F )   ┃   F. Revisão de candidatos (habilitado só com Heuristic+Revisão)
┠────────────────────────┤           ┃
┃                        │           ┃
┃          ( D )         │           ┃   D. Progresso (tabela de baixadas + opções de download)
┃                        │           ┃
┠────────────────────────┤           ┃
┃          ( E )         │           ┃   E. Resumo (Baixadas/Puladas/Não Resolvidas/Falhas)
┗━━━━━━━━━━━━━━━━━━━━━━━━┷━━━━━━━━━━━┛
```

- **Download Automatizado** *(implementado)*: layout completo acima (A, B, C, D, E, F).
- **Download Manual** *(planejado)*: sem o painel C. B passa a ser o formulário de busca (título, URL opcional, artistas, álbum, posição, diretório de destino).
- **Revisar Playlist** *(planejado)*: layout reduzido — A, B (YAML + diretório da playlist), D (botão "Revisar" + tabela de faltantes), F. Sem C nem E.

Painel D (Progresso) sempre expõe, além da tabela: switch "Busca Heurística" (com checkbox "Com Revisão" dependente), switch "Paginação" (com inputs de tamanho/deslocamento, só em Download Automatizado).

## Decisões de Arquitetura

- **Um único processo desktop**, sem backend REST e sem subprocess para uma CLI: o domínio é consumido in-process. Justificativa: cliente único (a própria app desktop), então um servidor HTTP local só adicionaria lifecycle de processo/porta sem nenhum consumidor real.
- **Domínio em Python** organizado em ports & adapters / hexagonal, com **um caso de uso por feature** (`AutomatedDownloadUseCase`, e futuramente `ManualDownloadUseCase`, `ReviewPlaylistUseCase`), cada um com sua própria estrutura de opções tipada — não um `DownloadOptions` único compartilhado entre modos (essa foi a causa da rigidez identificada no `playlist-downloader` atual, onde regras de negócio por modo precisavam ser revalidadas em múltiplas camadas).
- **Frontend em pywebview**: HTML/CSS/JS reais renderizados na webview nativa do SO, com bridge JS↔Python in-process (sem HTTP). Resolve o visual datado do Qt Widgets sem introduzir um processo servidor.
- **Preview de vídeo do candidato (backlog, não MVP)**: quando suportado, será um iframe/`<video>` apontando para o embed do YouTube do candidato — não extração de stream via yt-dlp só para preview.

Detalhes completos em `docs/architecture.md` e `docs/specs.md`.

## Fora de escopo (por enquanto)

- Preview de vídeo embutido no painel de Revisão (backlog — Sprint 4).
- Suporte a múltiplos clientes (web/mobile) do "domínio como serviço" — sem REST por ora.
- Empacotamento como binário standalone (PyInstaller/Briefcase) — distribuição é via `pip install -e .` por ora.
