"""ViewModels de tradução Entity de domínio -> `dict` JSON-serializável.

Cada módulo deste pacote expõe uma função/classe `*ViewModel` com métodos de
fábrica `from_*(...)` que recebem Entities de domínio (`Track`, `Candidate`,
`DownloadResult`, `DownloadSummary`) e retornam um `dict` contendo apenas
tipos primitivos (`str`, `int`, `float`, `bool`, `list`, `dict`, `None`) -
nunca um objeto `Path` ou `Enum` cru. Esses dicts são o payload despachado
por `WebviewDownloadReporter` via `window.evaluate_js` (ver DA-14 em
`agents/plan.md`) como `detail` de um `CustomEvent` no DOM.

Réplica, em formato `dict` puro (em vez de objeto Qt/dataclass consumido por
Signals), do comportamento de `playlist_downloader_ui/view_models/` (Qt) -
`CandidateViewModel`/`TrackRowViewModel` legados.
"""

from play_downloader.ui.api.view_models.candidate_view_model import CandidateViewModel
from play_downloader.ui.api.view_models.overwrite_view_model import OverwriteViewModel
from play_downloader.ui.api.view_models.summary_view_model import SummaryViewModel
from play_downloader.ui.api.view_models.track_view_model import TrackViewModel

__all__ = [
    "CandidateViewModel",
    "OverwriteViewModel",
    "SummaryViewModel",
    "TrackViewModel",
]
