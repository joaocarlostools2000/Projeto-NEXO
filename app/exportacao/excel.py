"""Exportação XLSX com abas e gráfico nativo editável."""
from __future__ import annotations

def gerar_excel(dados: dict, risco: dict | None = None) -> bytes:
    try:
        import io
        import xlsxwriter
    except ImportError as erro:
        raise RuntimeError("XlsxWriter não está instalado.") from erro
    saida = io.BytesIO()
    wb = xlsxwriter.Workbook(saida, {"in_memory": True})
    fmt_titulo = wb.add_format({"bold": True, "font_size": 16})
    fmt_cab = wb.add_format({"bold": True, "bg_color": "#D9EAF7", "border": 1})
    fmt_num = wb.add_format({"num_format": '#,##0.00'})
    dash = wb.add_worksheet("Resumo")
    dash.write("A1", "NEXO — Análise estrutural", fmt_titulo)
    resumo = dados.get("dashboard", {})
    for i, (rotulo, chave) in enumerate([
        ("Contas", "total_contas"), ("Transações", "total_transacoes"),
        ("Comunidades", "total_comunidades"), ("Volume total (R$)", "volume_total"),
        ("Modularidade", "modularidade_louvain")
    ], start=2):
        dash.write(i, 0, rotulo, fmt_cab)
        dash.write(i, 1, resumo.get(chave, 0), fmt_num if chave in ("volume_total", "modularidade_louvain") else None)
    dash.write("A10", "Aviso: indicadores não detectam nem comprovam fraude; servem para priorizar a verificação humana.")
    contas_ws = wb.add_worksheet("Contas")
    cab = ["Conta", "Titular", "Score", "Ranking", "Comunidade", "Status", "Entrada", "Saída", "Fluxo"]
    for col, nome in enumerate(cab): contas_ws.write(0, col, nome, fmt_cab)
    for row, c in enumerate(dados.get("contas", []), start=1):
        vals = [c.get("id"), c.get("titular"), c.get("score"), c.get("ranking"), c.get("com"),
                c.get("status"), c.get("entrada"), c.get("saida"), c.get("flow")]
        for col, val in enumerate(vals): contas_ws.write(row, col, val, fmt_num if col in (2,6,7,8) else None)
    contas_ws.freeze_panes(1, 0)
    tx_ws = wb.add_worksheet("Transações")
    cab_tx = ["ID", "Origem", "Destino", "Valor", "Data", "Hora", "Tipo", "Status", "Simulada"]
    for col, nome in enumerate(cab_tx): tx_ws.write(0, col, nome, fmt_cab)
    for row, t in enumerate(dados.get("transacoes", []), start=1):
        vals = [t.get("id"), t.get("de"), t.get("para"), t.get("valor"), t.get("data"),
                t.get("hora"), t.get("tipo"), t.get("status"), t.get("simulada", False)]
        for col, val in enumerate(vals): tx_ws.write(row, col, val, fmt_num if col == 3 else None)
    tx_ws.freeze_panes(1, 0)
    chart = wb.add_chart({"type": "column"})
    chart.add_series({"name": "Score", "categories": ["Contas", 1, 0, min(len(dados.get("contas", [])), 10), 0],
                      "values": ["Contas", 1, 2, min(len(dados.get("contas", [])), 10), 2]})
    chart.set_title({"name": "Score estrutural — 10 primeiras contas"})
    chart.set_y_axis({"min": 0, "max": 100})
    dash.insert_chart("D2", chart)
    if risco:
        rws = wb.add_worksheet("Indicadores de risco")
        headers = ["Conta", "Pontos", "Nível", "Evidências"]
        for col, nome in enumerate(headers): rws.write(0, col, nome, fmt_cab)
        for row, c in enumerate(risco.get("contas", []), start=1):
            evid = " | ".join(e.get("evidencia", "") for e in c.get("evidencias", []))
            for col, val in enumerate([c.get("conta"), c.get("pontos"), c.get("nivel"), evid]):
                rws.write(row, col, val)
    wb.close()
    return saida.getvalue()
