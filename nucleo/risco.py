"""Regras explicáveis para priorização de verificação humana.

Os limiares padrão são CONFIGURAÇÕES INICIAIS ILUSTRATIVAS, não parâmetros
validados por instituição financeira. Pontuação não identifica nem comprova fraude.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
from statistics import mean
from typing import Any

PARAMETROS_INFO = {
    "volume_min": {"rotulo": "Volume financeiro mínimo (R$)", "min": 0, "max": 100000000},
    "repasse_min": {"rotulo": "Proporção mínima de repasse", "min": 0, "max": 1},
    "repasse_max": {"rotulo": "Proporção máxima de repasse", "min": 1, "max": 10},
    "janela_repasse_horas": {"rotulo": "Janela de repasse (horas)", "min": 1, "max": 720},
    "cadeia_min_contas": {"rotulo": "Contas mínimas na cadeia", "min": 3, "max": 20},
    "ciclo_max_contas": {"rotulo": "Tamanho máximo do ciclo", "min": 2, "max": 10},
    "fan_in_min": {"rotulo": "Origens mínimas (fan-in)", "min": 2, "max": 100},
    "fan_out_min": {"rotulo": "Destinos mínimos (fan-out)", "min": 2, "max": 100},
    "intermediacao_min": {"rotulo": "Betweenness mínima", "min": 0, "max": 1},
    "ponte_comunidades_min": {"rotulo": "Comunidades conectadas mínimas", "min": 2, "max": 20},
    "concentracao_min": {"rotulo": "Concentração mínima em contraparte", "min": 0, "max": 1},
    "valor_alto_min": {"rotulo": "Valor individual elevado (R$)", "min": 0, "max": 100000000},
    "transacoes_min": {"rotulo": "Quantidade mínima de transações", "min": 1, "max": 10000},
    "desvio_valor_min": {"rotulo": "Múltiplo da média para valor atípico", "min": 1, "max": 1000},
}

PARAMETROS_PADRAO = {
    "volume_min": 50000.0,
    "repasse_min": 0.70,
    "repasse_max": 1.30,
    "janela_repasse_horas": 24,
    "cadeia_min_contas": 4,
    "ciclo_max_contas": 4,
    "fan_in_min": 3,
    "fan_out_min": 3,
    "intermediacao_min": 0.10,
    "ponte_comunidades_min": 2,
    "concentracao_min": 0.60,
    "valor_alto_min": 15000.0,
    "transacoes_min": 5,
    "desvio_valor_min": 3.0,
}

PESOS_REGRAS = {
    "volume": 8, "repasse": 12, "cadeia": 10, "ciclo": 10,
    "fan_in": 8, "fan_out": 8, "intermediacao": 12,
    "ponte": 10, "concentracao": 10, "valor": 12,
}


def validar_parametros(parametros: dict | None = None) -> dict:
    """Combina padrões e valores recebidos, rejeitando chaves/valores inválidos."""
    resultado = dict(PARAMETROS_PADRAO)
    for chave, valor in (parametros or {}).items():
        if chave not in PARAMETROS_INFO:
            raise ValueError(f"Parâmetro de risco desconhecido: {chave}")
        info = PARAMETROS_INFO[chave]
        try:
            numero = float(valor)
        except (TypeError, ValueError) as erro:
            raise ValueError(f"Valor inválido para {chave}.") from erro
        if not info["min"] <= numero <= info["max"]:
            raise ValueError(f"{chave} deve estar entre {info['min']} e {info['max']}.")
        if chave in {"janela_repasse_horas", "cadeia_min_contas", "ciclo_max_contas",
                     "fan_in_min", "fan_out_min", "ponte_comunidades_min", "transacoes_min"}:
            if not numero.is_integer():
                raise ValueError(f"{chave} precisa ser inteiro.")
            numero = int(numero)
        resultado[chave] = numero
    if resultado["repasse_min"] > resultado["repasse_max"]:
        raise ValueError("repasse_min não pode ser maior que repasse_max.")
    return resultado


def _data_hora(t: dict) -> datetime | None:
    try:
        return datetime.fromisoformat(f"{t['data']}T{t['hora']}")
    except (KeyError, TypeError, ValueError):
        return None


def _grafo(transacoes: list[dict]):
    adj = defaultdict(set)
    entradas = defaultdict(float)
    saidas = defaultdict(float)
    contraparte = defaultdict(lambda: defaultdict(float))
    por_conta = defaultdict(list)
    for t in transacoes:
        origem, destino = str(t["de"]), str(t["para"])
        valor = float(t.get("valor", 0))
        adj[origem].add(destino)
        entradas[destino] += valor
        saidas[origem] += valor
        contraparte[origem][destino] += valor
        contraparte[destino][origem] += valor
        por_conta[origem].append(t)
        por_conta[destino].append(t)
    return adj, entradas, saidas, contraparte, por_conta


def _caminhos_ciclo(adj: dict, cadeia_min: int, ciclo_max: int) -> tuple[set[str], set[str]]:
    """Busca caminhos simples e ciclos curtos com limite de expansão defensivo."""
    cadeia, ciclo = set(), set()
    limite_profundidade = max(int(cadeia_min), int(ciclo_max))
    expandidos = 0
    limite_expansoes = 20000
    for inicio in sorted(adj):
        pilha = [(inicio, [inicio])]
        while pilha and expandidos < limite_expansoes:
            atual, caminho = pilha.pop()
            for prox in sorted(adj.get(atual, ())):
                expandidos += 1
                if prox == inicio and 2 <= len(caminho) <= ciclo_max:
                    ciclo.update(caminho)
                elif prox not in caminho and len(caminho) < limite_profundidade:
                    novo = caminho + [prox]
                    if len(novo) >= cadeia_min:
                        cadeia.update(novo)
                    pilha.append((prox, novo))
                if expandidos >= limite_expansoes:
                    break
    return cadeia, ciclo


def avaliar_risco(dados: dict, parametros: dict | None = None) -> dict[str, Any]:
    """Aplica dez regras estruturais/financeiras e devolve evidências por conta.

    Entrada: objeto retornado por nucleo.analise.calcular().
    """
    p = validar_parametros(parametros)
    contas = {str(c["id"]): c for c in dados.get("contas", [])}
    transacoes = list(dados.get("transacoes", []))
    adj, entradas, saidas, contraparte, por_conta = _grafo(transacoes)
    cadeia_ids, ciclo_ids = _caminhos_ciclo(adj, int(p["cadeia_min_contas"]), int(p["ciclo_max_contas"]))
    comunidades = {str(c["id"]): set(map(str, c.get("contas", [])))
                   for c in dados.get("comunidades", [])}
    comunidade_da = {conta: cid for cid, membros in comunidades.items() for conta in membros}
    betw = {str(c["id"]): float(c.get("betw", 0)) for c in contas.values()}
    degree = {str(c["id"]): int(c.get("degree", 0)) for c in contas.values()}
    resultados = {ident: {"conta": ident, "pontos": 0, "evidencias": []} for ident in contas}

    def registrar(regra: str, ident: str, detalhe: str):
        if ident not in resultados:
            return
        peso = PESOS_REGRAS[regra]
        resultados[ident]["pontos"] = min(100, resultados[ident]["pontos"] + peso)
        resultados[ident]["evidencias"].append({
            "regra": regra, "peso": peso, "pontos": peso, "evidencia": detalhe,
        })

    # 1. Volume movimentado elevado.
    for ident, conta in contas.items():
        fluxo = float(conta.get("flow", 0))
        if fluxo >= p["volume_min"] and len(por_conta[ident]) >= p["transacoes_min"]:
            registrar("volume", ident, f"Volume movimentado de R$ {fluxo:.2f}.")

    # 2. Entrada e saída próximas dentro de uma janela temporal.
    for ident in contas:
        tx_in = sorted(((_data_hora(t), float(t.get("valor", 0))) for t in transacoes if t["para"] == ident),
                       key=lambda x: x[0] or datetime.min)
        tx_out = sorted(((_data_hora(t), float(t.get("valor", 0))) for t in transacoes if t["de"] == ident),
                        key=lambda x: x[0] or datetime.min)
        if entradas[ident] <= 0 or saidas[ident] <= 0:
            continue
        proporcao = saidas[ident] / entradas[ident]
        janela = timedelta(hours=int(p["janela_repasse_horas"]))
        proximas = any(
            ti and to and timedelta(0) <= to - ti <= janela and
            abs(vi - vo) / max(vi, vo, 0.01) <= 0.30
            for ti, vi in tx_in for to, vo in tx_out
        )
        if p["repasse_min"] <= proporcao <= p["repasse_max"] and proximas:
            registrar("repasse", ident, f"Saídas/entradas = {proporcao:.2f}; há valores próximos na janela configurada.")

    # 3. Participação em cadeia simples com pelo menos N contas.
    if int(p["cadeia_min_contas"]) <= 4:
        for ident in cadeia_ids:
            registrar("cadeia", ident, "Participa de caminho dirigido com pelo menos quatro contas.")
    else:
        # Expansão limitada por profundidade para não enumerar caminhos sem limite.
        for inicio in adj:
            pilha = [(inicio, [inicio])]
            while pilha:
                atual, caminho = pilha.pop()
                if len(caminho) >= int(p["cadeia_min_contas"]):
                    for ident in caminho:
                        registrar("cadeia", ident, f"Participa de cadeia com {len(caminho)} contas.")
                    continue
                for prox in adj.get(atual, ()):
                    if prox not in caminho:
                        pilha.append((prox, caminho + [prox]))

    # 4. Participação em ciclo dirigido.
    for ident in ciclo_ids:
        registrar("ciclo", ident, "Participa de ciclo dirigido na rede.")

    # 5–6. Fan-in e fan-out.
    for ident in contas:
        origens = sum(1 for origem in adj if ident in adj[origem])
        destinos = len(adj.get(ident, ()))
        if origens >= p["fan_in_min"]:
            registrar("fan_in", ident, f"Recebe de {origens} contas distintas.")
        if destinos >= p["fan_out_min"]:
            registrar("fan_out", ident, f"Envia para {destinos} contas distintas.")

    # 7. Intermediação estrutural elevada.
    for ident, valor in betw.items():
        if valor >= p["intermediacao_min"]:
            registrar("intermediacao", ident, f"Betweenness = {valor:.4f}.")

    # 8. Ponte entre comunidades (vizinhos de comunidades diferentes).
    for ident in contas:
        vizinhos = set()
        for origem, destinos in adj.items():
            if ident in destinos:
                vizinhos.add(origem)
        vizinhos.update(adj.get(ident, set()))
        grupos = {comunidade_da[v] for v in vizinhos if v in comunidade_da}
        if len(grupos) >= p["ponte_comunidades_min"]:
            registrar("ponte", ident, f"Conecta vizinhos de {len(grupos)} comunidades.")

    # 9. Concentração em uma contraparte.
    for ident in contas:
        fluxo = entradas[ident] + saidas[ident]
        valores = contraparte[ident]
        if fluxo and valores:
            maior = max(valores.values())
            proporcao = maior / fluxo
            if proporcao >= p["concentracao_min"]:
                registrar("concentracao", ident, f"Maior contraparte representa {proporcao:.1%} do fluxo.")

    # 10. Transação individual alta ou atípica para a base.
    valores_base = [float(t.get("valor", 0)) for t in transacoes]
    media_base = mean(valores_base) if valores_base else 0
    limite = max(float(p["valor_alto_min"]), media_base * float(p["desvio_valor_min"]))
    for t in transacoes:
        valor = float(t.get("valor", 0))
        if valor >= limite:
            detalhe = f"Transação {t.get('id', '?')} de R$ {valor:.2f} excede o limite configurado (R$ {limite:.2f})."
            registrar("valor", str(t["de"]), detalhe)
            registrar("valor", str(t["para"]), detalhe)

    saida = []
    for ident, item in resultados.items():
        pontos = min(100, int(item["pontos"]))
        nivel = "Alta" if pontos >= 60 else "Moderada" if pontos >= 30 else "Baixa" if pontos > 0 else "Sem indícios"
        saida.append({**item, "pontos": pontos, "nivel": nivel,
                      "mensagem": ("Indícios para priorizar a verificação humana."
                                   if pontos else "Nenhuma regra configurada foi acionada.")})
    saida.sort(key=lambda x: (-x["pontos"], x["conta"]))
    return {
        "parametros": p,
        "parametros_info": PARAMETROS_INFO,
        "pesos_regras": PESOS_REGRAS,
        "contas": saida,
        "regras_acionadas": sum(bool(x["evidencias"]) for x in saida),
        "aviso": "Pontuações e padrões são indicadores auxiliares; não detectam nem comprovam fraude.",
    }


# Alias explícito para facilitar integração com serviços e testes.
calcular_risco = avaliar_risco
