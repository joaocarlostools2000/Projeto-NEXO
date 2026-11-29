"""Comparação pura entre dois resultados analíticos do NEXO.

A identidade numérica atribuída pelo Louvain não é estável entre execuções.
Por isso, a comparação de comunidades usa a sobreposição de seus membros.
"""
from __future__ import annotations

from typing import Any


def _contas(resultado: dict) -> dict[str, dict]:
    return {str(c.get("id", c.get("id_conta"))): c for c in resultado.get("contas", [])}


def _comunidades(resultado: dict) -> list[set[str]]:
    grupos = resultado.get("comunidades", [])
    return [set(map(str, g.get("contas", []))) for g in grupos]


def _jaccard(a: set[str], b: set[str]) -> float:
    uniao = a | b
    return len(a & b) / len(uniao) if uniao else 1.0


def comparar(a: dict, b: dict) -> dict[str, Any]:
    """Compara duas análises sem assumir que IDs de comunidades são persistentes."""
    ca, cb = _contas(a), _contas(b)
    ids = sorted(set(ca) | set(cb))
    ga, gb = _comunidades(a), _comunidades(b)

    correspondencias = []
    usados_b: set[int] = set()
    for i, grupo_a in enumerate(ga, start=1):
        candidatos = [(_jaccard(grupo_a, grupo_b), j, grupo_b)
                      for j, grupo_b in enumerate(gb, start=1) if j not in usados_b]
        if candidatos:
            semelhanca, j, grupo_b = max(candidatos, key=lambda x: (x[0], -x[1]))
            usados_b.add(j)
        else:
            semelhanca, j, grupo_b = 0.0, None, set()
        correspondencias.append({
            "comunidade_a": i,
            "comunidade_b": j,
            "jaccard": round(semelhanca, 6),
            "contas_iguais": sorted(grupo_a & grupo_b),
            "contas_adicionadas": sorted(grupo_b - grupo_a),
            "contas_removidas": sorted(grupo_a - grupo_b),
        })

    mudancas = []
    for ident in ids:
        antes, depois = ca.get(ident), cb.get(ident)
        mudancas.append({
            "conta": ident,
            "presente_a": antes is not None,
            "presente_b": depois is not None,
            "score_a": antes.get("score") if antes else None,
            "score_b": depois.get("score") if depois else None,
            "delta_score": round(float(depois.get("score", 0)) - float(antes.get("score", 0)), 2)
                           if antes and depois else None,
            "ranking_a": antes.get("ranking") if antes else None,
            "ranking_b": depois.get("ranking") if depois else None,
            "status_a": antes.get("status") if antes else None,
            "status_b": depois.get("status") if depois else None,
            "comunidade_a": antes.get("com") if antes else None,
            "comunidade_b": depois.get("com") if depois else None,
        })

    return {
        "contas_comparadas": len(ids),
        "contas_em_ambas": len(set(ca) & set(cb)),
        "comunidades_a": len(ga),
        "comunidades_b": len(gb),
        "correspondencias_comunidades": correspondencias,
        "mudancas_contas": mudancas,
        "delta_transacoes": (b.get("dashboard", {}).get("total_transacoes", 0)
                             - a.get("dashboard", {}).get("total_transacoes", 0)),
        "delta_volume": round(float(b.get("dashboard", {}).get("volume_total", 0))
                              - float(a.get("dashboard", {}).get("volume_total", 0)), 2),
        "delta_modularidade": round(float(b.get("dashboard", {}).get("modularidade_louvain", 0))
                                    - float(a.get("dashboard", {}).get("modularidade_louvain", 0)), 6),
    }


def compacto(resultado: dict) -> dict[str, Any]:
    """Resumo adequado a cards e cabeçalhos de relatórios."""
    mudancas = resultado.get("mudancas_contas", [])
    alteradas = [m for m in mudancas if m.get("delta_score") not in (None, 0)]
    subiram = [m for m in alteradas if m["delta_score"] > 0]
    cairam = [m for m in alteradas if m["delta_score"] < 0]
    return {
        "contas_comparadas": resultado.get("contas_comparadas", 0),
        "contas_com_score_alterado": len(alteradas),
        "contas_com_score_maior": len(subiram),
        "contas_com_score_menor": len(cairam),
        "delta_transacoes": resultado.get("delta_transacoes", 0),
        "delta_volume": resultado.get("delta_volume", 0),
        "delta_modularidade": resultado.get("delta_modularidade", 0),
        "mudancas_comunidades": sum(
            1 for c in resultado.get("correspondencias_comunidades", [])
            if c.get("jaccard") < 1
        ),
    }
