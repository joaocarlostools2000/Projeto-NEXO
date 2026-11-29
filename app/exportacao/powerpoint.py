"""Exportação PPTX widescreen com gráfico nativo editável."""
from __future__ import annotations

def gerar_powerpoint(dados: dict, risco: dict | None = None) -> bytes:
    try:
        import io
        from pptx import Presentation
        from pptx.chart.data import CategoryChartData
        from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
        from pptx.util import Inches, Pt
    except ImportError as erro:
        raise RuntimeError("python-pptx não está instalado.") from erro
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    slide = prs.slides.add_slide(prs.slide_layouts[0])
    slide.shapes.title.text = "NEXO — Análise estrutural"
    slide.placeholders[1].text = "Indicadores para priorizar a verificação humana; não detectam nem comprovam fraude."
    d = dados.get("dashboard", {})
    slide = prs.slides.add_slide(prs.slide_layouts[5])
    slide.shapes.title.text = "Visão geral da rede"
    labels = ["Contas", "Transações", "Comunidades", "Volume (R$)", "Modularidade"]
    values = [float(d.get("total_contas",0)), float(d.get("total_transacoes",0)),
              float(d.get("total_comunidades",0)), float(d.get("volume_total",0)),
              float(d.get("modularidade_louvain",0))]
    box = slide.shapes.add_textbox(Inches(.7), Inches(1.1), Inches(4.0), Inches(5.4))
    tf = box.text_frame
    for i,(label,value) in enumerate(zip(labels,values)):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = f"{label}: {value:,.2f}" if i >= 3 else f"{label}: {int(value)}"
        p.font.size = Pt(20)
    chart_data = CategoryChartData()
    top = sorted(dados.get("contas", []), key=lambda c: -float(c.get("score",0)))[:10]
    chart_data.categories = [str(c.get("id")) for c in top]
    chart_data.add_series("Score", [float(c.get("score",0)) for c in top])
    chart = slide.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(4.8), Inches(1.2),
                                   Inches(7.8), Inches(5.4), chart_data).chart
    chart.has_legend = False
    chart.has_title = True
    chart.chart_title.text_frame.text = "10 maiores scores estruturais"
    if risco:
        slide = prs.slides.add_slide(prs.slide_layouts[5])
        slide.shapes.title.text = "Indicadores de priorização"
        rows = risco.get("contas", [])[:10]
        tb = slide.shapes.add_table(len(rows)+1, 3, Inches(.8), Inches(1.3), Inches(11.8), Inches(5.4)).table
        for j,h in enumerate(["Conta","Pontos","Nível"]): tb.cell(0,j).text = h
        for i,c in enumerate(rows, start=1):
            tb.cell(i,0).text = str(c.get("conta",""))
            tb.cell(i,1).text = str(c.get("pontos",""))
            tb.cell(i,2).text = str(c.get("nivel",""))
    saida = io.BytesIO()
    prs.save(saida)
    return saida.getvalue()
