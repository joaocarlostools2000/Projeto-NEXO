"""Relatórios estruturados e independentes do formato de exportação."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

AVISO_METODOLOGICO = (
    "Indicadores estruturais e pontuações são auxiliares e não detectam nem "
    "comprovam fraude. Servem apenas para priorizar a verificação humana."
)

def relatorio_analise(dados: dict, risco: dict | None = None) -> dict[str, Any]:
    """Monta blocos de relatório sem depender de PDF, Excel ou interface."""
    dash = dados.get("dashboard", {})
    contas = list(dados.get("contas", []))
    comunidades = list(dados.get("comunidades", []))
    top = sorted(contas, key=lambda c: (-float(c.get("score", 0)), str(c.get("id", ""))))[:10]
    blocos = [
        {"tipo": "aviso", "titulo": "Limite de interpretação", "texto": AVISO_METODOLOGICO},
        {"tipo": "paragrafo", "titulo": "Escopo",
         "texto": "Análise estrutural da rede de transações selecionada. Os resultados dependem da base, do período e dos parâmetros informados."},
        {"tipo": "indicadores", "titulo": "Visão geral", "itens": [
            {"rotulo": "Contas", "valor": dash.get("total_contas", len(contas))},
            {"rotulo": "Transações", "valor": dash.get("total_transacoes", len(dados.get("transacoes", [])))},
            {"rotulo": "Comunidades Louvain", "valor": dash.get("total_comunidades", len(comunidades))},
            {"rotulo": "Volume movimentado (R$)", "valor": dash.get("volume_total", 0)},
            {"rotulo": "Modularidade", "valor": dash.get("modularidade_louvain", 0)},
        ]},
        {"tipo": "tabela", "titulo": "Contas com maiores scores estruturais",
         "colunas": ["Conta", "Score", "Ranking", "Comunidade", "Classificação"],
         "linhas": [[c.get("id"), c.get("score"), c.get("ranking"), c.get("com"), c.get("status")]
                    for c in top]},
        {"tipo": "grafico", "titulo": "Distribuição de contas por comunidade",
         "rotulos": [str(c.get("id")) for c in comunidades],
         "valores": [int(c.get("quantidade_contas", len(c.get("contas", [])))) for c in comunidades]},
        {"tipo": "lista", "titulo": "Padrões estruturais observados",
         "itens": [{"texto": f"{p.get('tipo', 'Padrão')} — conta {p.get('conta', 'N/D')}: {p.get('criterio', '')}"}
                   for p in dados.get("padroes", [])[:30]]},
    ]
    if risco:
        blocos.append({
            "tipo": "tabela", "titulo": "Indicadores para priorização de verificação humana",
            "colunas": ["Conta", "Pontos", "Nível", "Evidências"],
            "linhas": [[c.get("conta"), c.get("pontos"), c.get("nivel"),
                        "; ".join(e.get("evidencia", "") for e in c.get("evidencias", []))]
                       for c in risco.get("contas", [])[:30]],
        })
        blocos.append({"tipo": "aviso", "titulo": "Interpretação dos indicadores",
                       "texto": risco.get("aviso", AVISO_METODOLOGICO)})
    return {
        "tipo": "analise",
        "titulo": "NEXO — Relatório de análise estrutural",
        "gerado_em": datetime.now(timezone.utc).isoformat(),
        "versao_motor": dados.get("versao_motor", "2.0"),
        "blocos": blocos,
        "aviso": AVISO_METODOLOGICO,
    }

def relatorio_comparacao(comparacao: dict) -> dict[str, Any]:
    """Monta relatório de comparação sem presumir IDs Louvain estáveis."""
    blocos = [
        {"tipo": "aviso", "titulo": "Limite de interpretação", "texto": AVISO_METODOLOGICO},
        {"tipo": "indicadores", "titulo": "Diferenças entre cenários", "itens": [
            {"rotulo": "Contas comparadas", "valor": comparacao.get("contas_comparadas", 0)},
            {"rotulo": "Delta de transações", "valor": comparacao.get("delta_transacoes", 0)},
            {"rotulo": "Delta de volume (R$)", "valor": comparacao.get("delta_volume", 0)},
            {"rotulo": "Delta de modularidade", "valor": comparacao.get("delta_modularidade", 0)},
        ]},
        {"tipo": "tabela", "titulo": "Correspondência de comunidades por membros",
         "colunas": ["Comunidade A", "Comunidade B", "Jaccard", "Contas mantidas", "Adicionadas", "Removidas"],
         "linhas": [[c.get("comunidade_a"), c.get("comunidade_b"), c.get("jaccard"),
                     ", ".join(c.get("contas_iguais", [])), ", ".join(c.get("contas_adicionadas", [])),
                     ", ".join(c.get("contas_removidas", []))]
                    for c in comparacao.get("correspondencias_comunidades", [])]},
        {"tipo": "tabela", "titulo": "Alterações por conta",
         "colunas": ["Conta", "Score A", "Score B", "Variação", "Ranking A", "Ranking B", "Status A", "Status B"],
         "linhas": [[c.get("conta"), c.get("score_a"), c.get("score_b"), c.get("delta_score"),
                     c.get("ranking_a"), c.get("ranking_b"), c.get("status_a"), c.get("status_b")]
                    for c in comparacao.get("mudancas_contas", [])]},
    ]
    return {
        "tipo": "comparacao",
        "titulo": "NEXO — Relatório de comparação",
        "gerado_em": datetime.now(timezone.utc).isoformat(),
        "blocos": blocos,
        "aviso": AVISO_METODOLOGICO,
    }
