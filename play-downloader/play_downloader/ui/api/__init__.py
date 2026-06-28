"""Camada `Api` exposta ao JS (bridge pywebview) e seus colaboradores.

Contém a classe `AutomatedDownloadApi` (sprint seguinte, task-024),
`WebviewDownloadReporter` (sprint seguinte, task-023) e os ViewModels de
tradução Entity -> dict (`view_models/`, task-022) usados por ambos para
serializar Entities de domínio em payloads JSON-serializáveis enviados ao
JS via `window.evaluate_js`.

Este módulo é deliberadamente vazio - apenas marca `ui/api/` como pacote
Python para que os submódulos sejam importáveis.
"""
