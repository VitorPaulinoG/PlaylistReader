"""Entities de domínio do `play_downloader`.

Dataclasses imutáveis (`frozen=True, slots=True`) que representam os conceitos
centrais do domínio, conforme `docs/specs.md` Seção 2: `Track`, `Playlist`,
`Candidate`, `DownloadResult`, `ReviewResult`, além dos Enums `ReviewAction`,
`OverwriteDecision` e `DownloadStatus`. Nunca importam de `application/`,
`infrastructure/` ou `ui/` (regra de dependência, ver `docs/architecture.md`
Seção 3).
"""
