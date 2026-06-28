"""Erro levantado quando o parsing de um arquivo de playlist falha."""

from play_downloader.domain.errors.domain_error import DomainError


class PlaylistParseError(DomainError):
    """Levantado quando o arquivo de playlist (YAML) não pode ser interpretado.

    Cobre arquivo inexistente, YAML sintaticamente inválido e estrutura raiz
    inesperada. Não é levantado quando a playlist é estruturalmente válida
    mas não contém faixas — esse é o estado "Empty", tratado pela UI, e não
    um erro de domínio (ver DA-06 em `agents/plan.md`).
    """
