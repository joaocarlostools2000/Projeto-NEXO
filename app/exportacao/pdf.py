"""Exportação PDF com tabelas e elementos vetoriais."""
from __future__ import annotations

def gerar_pdf(dados: dict, risco: dict | None = None) -> bytes:
    try:
        import io
        from xml.sax.saxutils import escape
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_CENTER
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    except ImportError as erro:
        raise RuntimeError("ReportLab não está instalado.") from erro
    saida = io.BytesIO()
    doc = SimpleDocTemplate(saida, pagesize=A4, rightMargin=16*mm, leftMargin=16*mm,
                            topMargin=15*mm, bottomMargin=15*mm)
    estilos = getSampleStyleSheet()
    estilos.add(ParagraphStyle(name="AvisoNexo", parent=estilos["BodyText"], textColor=colors.darkred, spaceAfter=8))
    elementos = [Paragraph("NEXO — Relatório de análise estrutural", estilos["Title"]),
                 Spacer(1, 6*mm),
                 Paragraph("Indicadores estruturais não detectam nem comprovam fraude. Servem apenas para priorizar a verificação humana.",
                           estilos["AvisoNexo"])]
    d = dados.get("dashboard", {})
    kpis = [["Indicador", "Valor"], ["Contas", str(d.get("total_contas", 0))],
            ["Transações", str(d.get("total_transacoes", 0))],
            ["Comunidades Louvain", str(d.get("total_comunidades", 0))],
            ["Volume total (R$)", str(d.get("volume_total", 0))],
            ["Modularidade", str(d.get("modularidade_louvain", 0))]]
    tabela = Table(kpis, hAlign="LEFT", colWidths=[65*mm, 65*mm])
    tabela.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.lightblue),
                                ("GRID",(0,0),(-1,-1),0.4,colors.grey),
                                ("PADDING",(0,0),(-1,-1),5)]))
    elementos += [Paragraph("Resumo", estilos["Heading2"]), tabela, Spacer(1, 5*mm),
                  Paragraph("Contas com maior score estrutural", estilos["Heading2"])]
    linhas = [["Conta", "Score", "Ranking", "Comunidade", "Status"]]
    for c in sorted(dados.get("contas", []), key=lambda x: -float(x.get("score", 0)))[:15]:
        linhas.append([str(c.get("id","")), str(c.get("score","")), str(c.get("ranking","")),
                       str(c.get("com","")), escape(str(c.get("status","")))])
    t = Table(linhas, repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.lightblue),
                           ("GRID",(0,0),(-1,-1),0.35,colors.grey),
                           ("FONTSIZE",(0,0),(-1,-1),8),("PADDING",(0,0),(-1,-1),4)]))
    elementos.append(t)
    if risco:
        elementos += [Spacer(1, 5*mm), Paragraph("Indicadores para priorização de verificação humana", estilos["Heading2"])]
        rr = [["Conta", "Pontos", "Nível", "Evidências"]]
        for c in risco.get("contas", [])[:20]:
            ev = "; ".join(e.get("evidencia", "") for e in c.get("evidencias", []))
            rr.append([c.get("conta"), c.get("pontos"), c.get("nivel"), Paragraph(escape(ev), estilos["BodyText"])])
        rt = Table(rr, repeatRows=1, colWidths=[22*mm, 18*mm, 22*mm, 110*mm])
        rt.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.lightblue),
                                ("GRID",(0,0),(-1,-1),0.35,colors.grey),
                                ("FONTSIZE",(0,0),(-1,-1),7),("VALIGN",(0,0),(-1,-1),"TOP")]))
        elementos.append(rt)
    doc.build(elementos)
    return saida.getvalue()
