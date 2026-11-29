"""Exportadores de comparação de cenários (PDF, XLSX, CSV, DOCX e PPTX)."""
from __future__ import annotations

import csv
import io
import zipfile

AVISO = ("Comparações estruturais não detectam nem comprovam fraude. "
         "Servem apenas para apoiar a priorização da verificação humana.")

MIMES = {
    "pdf": ("application/pdf", "pdf"),
    "xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"),
    "csv": ("application/zip", "zip"),
    "docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", "docx"),
    "pptx": ("application/vnd.openxmlformats-officedocument.presentationml.presentation", "pptx"),
}


def _resumo(c):
    return [
        ("Contas comparadas", c.get("contas_comparadas", 0)),
        ("Contas presentes nos dois cenários", c.get("contas_em_ambas", 0)),
        ("Comunidades no cenário A", c.get("comunidades_a", 0)),
        ("Comunidades no cenário B", c.get("comunidades_b", 0)),
        ("Variação de transações", c.get("delta_transacoes", 0)),
        ("Variação de volume (R$)", c.get("delta_volume", 0)),
        ("Variação da modularidade", c.get("delta_modularidade", 0)),
    ]


def _contas(c):
    cab = ["Conta", "Presente A", "Presente B", "Score A", "Score B", "Variação", "Ranking A", "Ranking B", "Status A", "Status B"]
    linhas = [[x.get("conta"), x.get("presente_a"), x.get("presente_b"), x.get("score_a"),
               x.get("score_b"), x.get("delta_score"), x.get("ranking_a"), x.get("ranking_b"),
               x.get("status_a"), x.get("status_b")] for x in c.get("mudancas_contas", [])]
    return cab, linhas


def _comunidades(c):
    cab = ["Comunidade A", "Comunidade B", "Jaccard", "Contas mantidas", "Adicionadas", "Removidas"]
    linhas = [[x.get("comunidade_a"), x.get("comunidade_b"), x.get("jaccard"),
               ", ".join(x.get("contas_iguais", [])), ", ".join(x.get("contas_adicionadas", [])),
               ", ".join(x.get("contas_removidas", []))]
              for x in c.get("correspondencias_comunidades", [])]
    return cab, linhas


def gerar_comparacao(comparacao: dict, formato: str) -> tuple[bytes, str, str]:
    """Gera o formato solicitado e retorna (conteúdo, MIME, extensão)."""
    formato = str(formato).lower()
    if formato not in MIMES:
        raise ValueError("Formato de comparação não suportado.")
    resumo = _resumo(comparacao)
    cab_contas, linhas_contas = _contas(comparacao)
    cab_com, linhas_com = _comunidades(comparacao)

    if formato == "pdf":
        try:
            from reportlab.lib import colors
            from reportlab.lib.pagesizes import A4, landscape
            from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
            from reportlab.lib.units import mm
            from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
        except ImportError as erro:
            raise RuntimeError("ReportLab não está instalado.") from erro
        saida = io.BytesIO()
        doc = SimpleDocTemplate(saida, pagesize=landscape(A4), rightMargin=12*mm,
                                leftMargin=12*mm, topMargin=12*mm, bottomMargin=12*mm)
        estilos = getSampleStyleSheet()
        estilos.add(ParagraphStyle(name="NexoAviso", parent=estilos["BodyText"], textColor=colors.darkred))
        elementos = [Paragraph("NEXO — Relatório de comparação de cenários", estilos["Title"]),
                     Spacer(1, 5*mm), Paragraph(AVISO, estilos["NexoAviso"]),
                     Spacer(1, 5*mm), Paragraph("Resumo da comparação", estilos["Heading2"])]
        tabela = Table([["Indicador", "Valor"], *[[str(k), str(v)] for k, v in resumo]],
                       colWidths=[90*mm, 70*mm])
        tabela.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.lightblue),
                                    ("GRID",(0,0),(-1,-1),.35,colors.grey),("PADDING",(0,0),(-1,-1),5)]))
        elementos += [tabela, Spacer(1, 6*mm), Paragraph("Variações por conta", estilos["Heading2"])]
        dados = [cab_contas] + [[str(v) if v is not None else "—" for v in linha] for linha in linhas_contas]
        tabela_contas = Table(dados, repeatRows=1)
        tabela_contas.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.lightblue),
                                           ("GRID",(0,0),(-1,-1),.3,colors.grey),
                                           ("FONTSIZE",(0,0),(-1,-1),7),("PADDING",(0,0),(-1,-1),3)]))
        elementos += [tabela_contas, Spacer(1, 6*mm), Paragraph("Correspondência de comunidades", estilos["Heading2"])]
        dados_com = [cab_com] + [[str(v) if v is not None else "—" for v in linha] for linha in linhas_com]
        tabela_com = Table(dados_com, repeatRows=1)
        tabela_com.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.lightblue),
                                        ("GRID",(0,0),(-1,-1),.3,colors.grey),
                                        ("FONTSIZE",(0,0),(-1,-1),7),("PADDING",(0,0),(-1,-1),3)]))
        elementos.append(tabela_com)
        doc.build(elementos)
        return saida.getvalue(), *MIMES[formato]

    if formato == "xlsx":
        try:
            import xlsxwriter
        except ImportError as erro:
            raise RuntimeError("XlsxWriter não está instalado.") from erro
        saida = io.BytesIO()
        wb = xlsxwriter.Workbook(saida, {"in_memory": True})
        cab = wb.add_format({"bold": True, "bg_color": "#D9EAF7", "border": 1})
        titulo = wb.add_format({"bold": True, "font_size": 16})
        resumo_ws = wb.add_worksheet("Resumo")
        resumo_ws.write("A1", "NEXO — Comparação de cenários", titulo)
        resumo_ws.write("A3", "Aviso metodológico: " + AVISO)
        for i, (k, v) in enumerate(resumo, start=4):
            resumo_ws.write(i, 0, k, cab)
            resumo_ws.write(i, 1, v)
        ws = wb.add_worksheet("Contas")
        for j, v in enumerate(cab_contas): ws.write(0, j, v, cab)
        for i, linha in enumerate(linhas_contas, start=1):
            for j, v in enumerate(linha): ws.write(i, j, v)
        ws.freeze_panes(1, 0)
        wc = wb.add_worksheet("Comunidades")
        for j, v in enumerate(cab_com): wc.write(0, j, v, cab)
        for i, linha in enumerate(linhas_com, start=1):
            for j, v in enumerate(linha): wc.write(i, j, v)
        wc.freeze_panes(1, 0)
        if linhas_contas:
            chart = wb.add_chart({"type": "column"})
            limite = min(len(linhas_contas), 20)
            chart.add_series({"name": "Variação de score",
                              "categories": ["Contas", 1, 0, limite, 0],
                              "values": ["Contas", 1, 5, limite, 5]})
            chart.set_title({"name": "Variação do score por conta"})
            resumo_ws.insert_chart("D3", chart)
        wb.close()
        return saida.getvalue(), *MIMES[formato]

    if formato == "csv":
        saida = io.BytesIO()
        with zipfile.ZipFile(saida, "w", compression=zipfile.ZIP_DEFLATED) as pacote:
            def escrever(nome, cabecalho, linhas):
                texto = io.StringIO(newline="")
                writer = csv.writer(texto, delimiter=";", lineterminator="\n")
                writer.writerow(cabecalho)
                for linha in linhas:
                    writer.writerow([str(v).replace(".", ",") if isinstance(v, float) else v for v in linha])
                pacote.writestr(nome, texto.getvalue().encode("utf-8-sig"))
            escrever("resumo.csv", ["Indicador", "Valor"], resumo)
            escrever("contas.csv", cab_contas, linhas_contas)
            escrever("comunidades.csv", cab_com, linhas_com)
            pacote.writestr("aviso.txt", AVISO)
        return saida.getvalue(), *MIMES[formato]

    if formato == "docx":
        try:
            from docx import Document
        except ImportError as erro:
            raise RuntimeError("python-docx não está instalado.") from erro
        doc = Document()
        doc.add_heading("NEXO — Comparação de cenários", 0)
        doc.add_paragraph(AVISO)
        doc.add_heading("Resumo", level=1)
        tabela = doc.add_table(rows=1, cols=2)
        tabela.style = "Light Shading Accent 1"
        tabela.rows[0].cells[0].text, tabela.rows[0].cells[1].text = "Indicador", "Valor"
        for k, v in resumo:
            cells = tabela.add_row().cells
            cells[0].text, cells[1].text = str(k), str(v)
        for titulo, cabecalho, linhas in [("Variações por conta", cab_contas, linhas_contas),
                                          ("Correspondência de comunidades", cab_com, linhas_com)]:
            doc.add_heading(titulo, level=1)
            tabela = doc.add_table(rows=1, cols=len(cabecalho))
            tabela.style = "Light Shading Accent 1"
            for cell, valor in zip(tabela.rows[0].cells, cabecalho): cell.text = valor
            for linha in linhas:
                for cell, valor in zip(tabela.add_row().cells, linha):
                    cell.text = "—" if valor is None else str(valor)
        saida = io.BytesIO()
        doc.save(saida)
        return saida.getvalue(), *MIMES[formato]

    try:
        from pptx import Presentation
        from pptx.chart.data import CategoryChartData
        from pptx.enum.chart import XL_CHART_TYPE
        from pptx.util import Inches, Pt
    except ImportError as erro:
        raise RuntimeError("python-pptx não está instalado.") from erro
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    slide = prs.slides.add_slide(prs.slide_layouts[0])
    slide.shapes.title.text = "NEXO — Comparação de cenários"
    slide.placeholders[1].text = AVISO
    slide = prs.slides.add_slide(prs.slide_layouts[5])
    slide.shapes.title.text = "Resumo da comparação"
    box = slide.shapes.add_textbox(Inches(.8), Inches(1.2), Inches(5.2), Inches(5.5))
    tf = box.text_frame
    for i, (k, v) in enumerate(resumo):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = f"{k}: {v}"
        p.font.size = Pt(17)
    if linhas_contas:
        dados = CategoryChartData()
        top = [x for x in linhas_contas if x[5] is not None][:15]
        dados.categories = [str(x[0]) for x in top]
        dados.add_series("Variação de score", [float(x[5]) for x in top])
        slide.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(6.0), Inches(1.3),
                               Inches(6.5), Inches(5.3), dados)
    slide = prs.slides.add_slide(prs.slide_layouts[5])
    slide.shapes.title.text = "Correspondência de comunidades"
    linhas = linhas_com[:12]
    tabela = slide.shapes.add_table(len(linhas)+1, 4, Inches(.7), Inches(1.3), Inches(11.9), Inches(5.4)).table
    for j, valor in enumerate(["Comunidade A", "Comunidade B", "Jaccard", "Contas mantidas"]):
        tabela.cell(0,j).text = valor
    for i, linha in enumerate(linhas, start=1):
        for j, valor in enumerate([linha[0], linha[1], linha[2], linha[3]]):
            tabela.cell(i,j).text = "—" if valor is None else str(valor)
    saida = io.BytesIO()
    prs.save(saida)
    return saida.getvalue(), *MIMES[formato]
