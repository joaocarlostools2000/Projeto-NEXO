"""Exportação DOCX com conteúdo editável e tabelas."""
from __future__ import annotations

def gerar_word(dados: dict, risco: dict | None = None) -> bytes:
    try:
        import io
        from docx import Document
    except ImportError as erro:
        raise RuntimeError("python-docx não está instalado.") from erro
    doc = Document()
    doc.add_heading("NEXO — Relatório de análise estrutural", 0)
    doc.add_paragraph("Indicadores estruturais não detectam nem comprovam fraude. Servem apenas para priorizar a verificação humana.")
    doc.add_heading("Resumo", level=1)
    d = dados.get("dashboard", {})
    tabela = doc.add_table(rows=1, cols=2)
    tabela.style = "Light Shading Accent 1"
    tabela.rows[0].cells[0].text, tabela.rows[0].cells[1].text = "Indicador", "Valor"
    for label, key in [("Contas","total_contas"),("Transações","total_transacoes"),
                       ("Comunidades Louvain","total_comunidades"),("Volume total (R$)","volume_total"),
                       ("Modularidade","modularidade_louvain")]:
        cells = tabela.add_row().cells
        cells[0].text, cells[1].text = label, str(d.get(key, 0))
    doc.add_heading("Contas com maior score estrutural", level=1)
    tabela = doc.add_table(rows=1, cols=5)
    tabela.style = "Light Shading Accent 1"
    for cell, label in zip(tabela.rows[0].cells, ["Conta","Score","Ranking","Comunidade","Status"]):
        cell.text = label
    for c in sorted(dados.get("contas", []), key=lambda x: -float(x.get("score", 0)))[:20]:
        for cell, val in zip(tabela.add_row().cells, [c.get("id"),c.get("score"),c.get("ranking"),c.get("com"),c.get("status")]):
            cell.text = str(val)
    if risco:
        doc.add_heading("Indicadores para priorização de verificação humana", level=1)
        tabela = doc.add_table(rows=1, cols=4)
        tabela.style = "Light Shading Accent 1"
        for cell, label in zip(tabela.rows[0].cells, ["Conta","Pontos","Nível","Evidências"]): cell.text = label
        for c in risco.get("contas", [])[:30]:
            ev = "; ".join(e.get("evidencia", "") for e in c.get("evidencias", []))
            for cell, val in zip(tabela.add_row().cells, [c.get("conta"),c.get("pontos"),c.get("nivel"),ev]):
                cell.text = str(val)
    saida = io.BytesIO()
    doc.save(saida)
    return saida.getvalue()
