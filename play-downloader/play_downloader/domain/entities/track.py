"""Entity `Track` - faixa de uma playlist.

Réplica, com campos em inglês, do `Track` legado de
`playlist_downloader/models/playlist.py`. Esta é uma reescrita deliberada,
não uma porta literal: os nomes de campo seguem o padrão do domínio novo
(`title`/`artists`/`album`/`position`/`source_url`), e os campos
`duracao`/`data_lancamento` do legado não são reintroduzidos, pois
`docs/specs.md` Seção 2 não os lista para `Track` nesta reescrita.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class Track:
    """Faixa declarada em um YAML de playlist ou informada via Download Manual.

    Ver `docs/specs.md` Seção 2 (Entidade: Track).
    """

    title: str
    artists: list[str] = field(default_factory=list)
    album: str | None = None
    position: int | None = None
    source_url: str | None = None

    @property
    def first_artist(self) -> str | None:
        """Primeiro artista da lista, ou `None` quando `artists` está vazia.

        Equivalente a `primeiro_artista` do `Track` legado.
        """
        return self.artists[0] if self.artists else None

    @property
    def display_title(self) -> str:
        """Título amigável para exibição (UI, logs), combinando título e artista.

        Equivalente a `titulo_exibicao` do `Track` legado. Quando não há
        nenhum artista conhecido, retorna apenas o título.
        """
        if self.first_artist:
            return f"{self.title} - {self.first_artist}"
        return self.title

    def search_terms(self) -> list[str]:
        """Termos usados para montar a query de busca no provedor externo.

        Réplica do comportamento de `Track.search_terms()` do legado: sempre
        inclui o título; inclui o primeiro artista quando existir; inclui o
        álbum quando informado.
        """
        terms = [self.title]
        if self.first_artist:
            terms.append(self.first_artist)
        if self.album:
            terms.append(self.album)
        return terms
