"""Fakes de teste reutilizáveis entre suítes (não código de produção).

Diferente de `unittest.mock.Mock` genérico, os fakes deste pacote são
implementações de teste leves, in-memory, que registram as chamadas
recebidas e respondem de forma determinística/configurável - evitam
over-mocking e deixam o comportamento de cada cenário de teste explícito.

`FakeDownloadReporter` (`fake_download_reporter.py`) implementa
estruturalmente o Port `DownloadReporter`
(`play_downloader/domain/ports/download_reporter.py`) e é usado pelos
testes de integração end-to-end de `AutomatedDownloadUseCase`
(`tests/application/automated_download/test_automated_download_use_case_integration.py`,
task-016). NÃO é o `WebviewDownloadReporter` real (responsabilidade do
sdd-frontend-architect, fora deste escopo).
"""
