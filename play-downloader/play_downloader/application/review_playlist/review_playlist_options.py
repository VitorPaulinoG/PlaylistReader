"""Options do caso de uso de Revisão de Playlist.

Sem campos neste sprint — operação somente leitura sem configurações variáveis
(ver plan.md Q-01 e Seção 2.2). O dataclass existe para aderência ao padrão
'um Options por use case' (antipadrão proibido em
`docs/details/forbidden-patterns.md`) e para permitir extensão futura
(ex: `extensions: frozenset[str]` para customizar as extensões de áudio
reconhecidas). Sem `__post_init__` pois não há nada a validar.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ReviewPlaylistOptions:
    """Opções de configuração do modo Revisar Playlist.

    Sem campos neste sprint — operação somente leitura sem configurações
    variáveis. Existe para aderência ao padrão 'um Options por use case'
    e para permitir extensão futura.
    """
