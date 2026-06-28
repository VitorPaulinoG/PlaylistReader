"""Camada de Infrastructure do `play_downloader`.

Contém as implementações concretas dos Ports definidos em `domain/ports/`
(`YtDlpTrackDownloader`, `YamlPlaylistParser`, `Id3MetadataWriter`,
`YtDlpSearchProvider`, heurística de score, writers de relatório), além de
DTOs internos que são detalhe de implementação de um adapter específico (ex:
`DownloadArtifact`, ver `infrastructure/downloaders/`).

Implementa interfaces definidas no Domain; nunca o contrário — Domain nunca
importa de Infrastructure em tempo de execução (regra de dependência, ver
`docs/architecture.md` Seção 3).
"""
