"""Adapters de Infrastructure que escrevem metadados e relatorios em disco.

Contem `Id3MetadataWriter` (implementacao do Port `MetadataWriter`) e os 3
writers de relatorio de fim de execucao (`SkippedTracksWriter`,
`UnresolvedTracksWriter`, `FailedTracksWriter`), que filtram
`list[DownloadResult]` por `DownloadStatus` e delegam a escrita do manifesto
YAML para `ManifestWriter` (ver `manifest_writer.py`).
"""
