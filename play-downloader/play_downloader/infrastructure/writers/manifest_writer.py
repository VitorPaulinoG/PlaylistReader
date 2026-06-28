"""Adapter base `ManifestWriter` - escreve um manifesto YAML de `Track`s.

Replica `playlist_downloader/services/writers/manifest_writer.py`, adaptado
ao formato de YAML em inglês desta reescrita (`playlist.name`/
`playlist.tracks`, ver `infrastructure/parsers/yaml_playlist_parser.py`) e
ao novo diretório de manifestos `.play-downloader` (em vez de
`.playlist-downloader` do legado - ver DA mencionada na task-012,
deliberadamente diferente para não colidir com manifestos do projeto antigo
caso o usuário reaproveite o mesmo `output_dir`).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from play_downloader.domain.entities.track import Track

_MANIFEST_ROOT_DIRNAME = ".play-downloader"
_FORBIDDEN_FILENAME_CHARS = '<>:"/\\|?*'
_DEFAULT_STEM = "playlist"


@dataclass(slots=True)
class ManifestWriter:
    """Escreve um manifesto YAML com a lista de `Track`s de um único tipo.

    Compartilhada por `SkippedTracksWriter`/`UnresolvedTracksWriter`/
    `FailedTracksWriter`, que filtram `list[DownloadResult]` por
    `DownloadStatus` antes de delegar a escrita a esta classe (ver DA-02 em
    `agents/plan.md` - decisão de os writers de relatório receberem
    `DownloadResult`, não `Track`, simplificando a chamada de
    `AutomatedDownloadUseCase`).
    """

    def write(
        self,
        output_dir: Path,
        playlist_name: str,
        tracks: list[Track],
        manifest_type: str,
    ) -> Path | None:
        """Escreve o manifesto e retorna o `Path` gerado, ou `None` se `tracks` estiver vazia.

        Não cria nenhum arquivo nem diretório quando `tracks` é uma lista
        vazia - replica o comportamento condicional do legado (nenhum
        manifesto "skipped"/"unresolved"/"failed" vazio é gerado).
        """
        if not tracks:
            return None

        manifest_dir = output_dir / _MANIFEST_ROOT_DIRNAME / manifest_type
        manifest_dir.mkdir(parents=True, exist_ok=True)

        target_path = manifest_dir / self._build_filename(manifest_dir, playlist_name, manifest_type)
        payload = {
            "playlist": {
                "name": playlist_name,
                "tracks": [self._serialize_track(track) for track in tracks],
            }
        }
        with target_path.open("w", encoding="utf-8") as file:
            yaml.safe_dump(payload, file, allow_unicode=True, sort_keys=False)
        return target_path

    @staticmethod
    def _build_filename(manifest_dir: Path, playlist_name: str, manifest_type: str) -> str:
        stem = _sanitize_name(playlist_name) or _DEFAULT_STEM
        sequence = 1
        while True:
            filename = f"{stem}-{sequence:03d}.{manifest_type}.yaml"
            if not (manifest_dir / filename).exists():
                return filename
            sequence += 1

    @staticmethod
    def _serialize_track(track: Track) -> dict:
        return {
            "title": track.title,
            "artists": list(track.artists),
            "album": track.album,
            "position": track.position,
            "source_url": track.source_url,
        }


def _sanitize_name(value: str) -> str:
    sanitized = value.strip()
    for char in _FORBIDDEN_FILENAME_CHARS:
        sanitized = sanitized.replace(char, "")
    return sanitized
