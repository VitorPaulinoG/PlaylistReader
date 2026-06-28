"""DTO `DownloadArtifact` - resultado interno de um download efetivo.

Vive deliberadamente em `infrastructure/`, **não** em `domain/entities/`: ele
carrega apenas o caminho do arquivo recém-baixado e a URL de origem, dados
relevantes somente para o adapter de download (`TrackDownloader`) e para
`AutomatedDownloadUseCase` montar o `DownloadResult` final - nunca é exposto
ao `DownloadReporter` nem à UI. Ver DA-07 e Seção 5 ("Contratos dos Ports do
Domínio") em `agents/plan.md`.

O Port `TrackDownloader` (`domain/ports/track_downloader.py`) referencia este
tipo apenas como type hint de retorno - isso não viola a regra de dependência
de `docs/architecture.md` Seção 3 ("Domain nunca importa de Infrastructure"),
pois o Port está descrevendo o contrato que a implementação concreta deve
cumprir, e o import ocorre somente sob `typing.TYPE_CHECKING` (nunca em tempo
de execução).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class DownloadArtifact:
    """Resultado de uma operação de download efetivo do `TrackDownloader`.

    `filepath` é `None` quando o download não produziu nenhum arquivo (ex:
    falha tratada antes de levantar `DownloadError`, embora o caminho comum
    de falha seja levantar a exceção em vez de retornar este DTO). `skipped`
    é `True` quando o arquivo de destino já existia e o adapter decidiu não
    sobrescrever (ver DA-09/DA-10 em `agents/plan.md`) - nesse caso
    `filepath` aponta para o arquivo já existente, não para um novo download.
    """

    filepath: Path | None
    source_url: str | None = None
    skipped: bool = False
