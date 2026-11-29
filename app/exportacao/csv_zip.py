"""Exportação CSV compactada em ZIP (separador ; e decimal ,)."""
from __future__ import annotations

import csv
import io
import zipfile

def _csv(nome_colunas, linhas):
    texto = io.StringIO(newline="")
    escritor = csv.writer(texto, delimiter=";", lineterminator="\n")
    escritor.writerow(nome_colunas)
    for linha in linhas:
        escritor.writerow([str(v).replace(".", ",") if isinstance(v, float) else v for v in linha])
    return texto.getvalue().encode("utf-8-sig")

def gerar_csv_zip(dados: dict, risco: dict | None = None) -> bytes:
    contas = dados.get("contas", [])
    transacoes = dados.get("transacoes", [])
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as pacote:
        pacote.writestr("contas.csv", _csv(
            ["id", "titular", "score", "ranking", "comunidade", "status", "entrada", "saida", "flow"],
            [[c.get("id"), c.get("titular"), c.get("score"), c.get("ranking"), c.get("com"),
              c.get("status"), c.get("entrada"), c.get("saida"), c.get("flow")] for c in contas]))
        pacote.writestr("transacoes.csv", _csv(
            ["id", "origem", "destino", "valor", "data", "hora", "tipo", "status", "simulada"],
            [[t.get("id"), t.get("de"), t.get("para"), t.get("valor"), t.get("data"), t.get("hora"),
              t.get("tipo"), t.get("status"), t.get("simulada", False)] for t in transacoes]))
        if risco:
            pacote.writestr("indicadores_risco.csv", _csv(
                ["conta", "pontos", "nivel", "evidencias"],
                [[c.get("conta"), c.get("pontos"), c.get("nivel"),
                  " | ".join(e.get("evidencia", "") for e in c.get("evidencias", []))]
                 for c in risco.get("contas", [])]))
    return buffer.getvalue()
