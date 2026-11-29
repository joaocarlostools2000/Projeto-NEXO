"""Regras bancárias simuladas e determinísticas do NEXO.

Os bancos são fictícios. As regras são parâmetros acadêmicos de validação de
cenários, não reproduzem políticas reais de instituições financeiras.
"""
from __future__ import annotations

import hashlib
from datetime import date, time
from typing import Any

ACOES = {"bloquear", "alertar", "desligada"}

REGRAS_PADRAO = {
    "pix_24h": {"acao": "desligada", "descricao": "PIX disponível em qualquer horário"},
    "pix_noturno_pf": {"acao": "alertar", "descricao": "PIX noturno envolvendo pessoa física"},
    "ted_dia_util": {"acao": "bloquear", "descricao": "TED apenas em dias úteis"},
    "ted_horario": {"acao": "bloquear", "descricao": "TED dentro da janela bancária simulada"},
    "transferencia_mesma_instituicao": {"acao": "alertar", "descricao": "Transferência entre contas da mesma instituição"},
}

def validar_regras(regras: dict | None = None) -> dict:
    """Valida alterações sem permitir regras desconhecidas ou ações arbitrárias."""
    resultado = {k: dict(v) for k, v in REGRAS_PADRAO.items()}
    for nome, valor in (regras or {}).items():
        if nome not in resultado:
            raise ValueError(f"Regra bancária desconhecida: {nome}")
        acao = valor.get("acao") if isinstance(valor, dict) else valor
        if acao not in ACOES:
            raise ValueError(f"Ação inválida para {nome}. Use bloquear, alertar ou desligada.")
        resultado[nome]["acao"] = acao
    return resultado

def atribuir_instituicoes(contas: list[dict], transacoes: list[dict]) -> dict[str, str]:
    """Atribui bancos A–D de forma reproduzível; pares ligados por Transferência
    ficam na mesma instituição. Componentes são unidos transitivamente.
    """
    ids = sorted(str(c["id_conta"]) for c in contas)
    pai = {ident: ident for ident in ids}

    def raiz(x):
        while pai[x] != x:
            pai[x] = pai[pai[x]]
            x = pai[x]
        return x

    def unir(a, b):
        ra, rb = raiz(a), raiz(b)
        if ra != rb:
            menor, maior = sorted((ra, rb))
            pai[maior] = menor

    for t in transacoes:
        if str(t.get("tipo", t.get("tipo_transacao", ""))).strip().casefold() == "transferência":
            a, b = str(t.get("de", t.get("conta_origem", ""))), str(t.get("para", t.get("conta_destino", "")))
            if a in pai and b in pai:
                unir(a, b)

    componentes: dict[str, list[str]] = {}
    for ident in ids:
        componentes.setdefault(raiz(ident), []).append(ident)

    bancos = {}
    for membros in componentes.values():
        chave = "|".join(sorted(membros)).encode("utf-8")
        banco = "Banco " + "ABCD"[hashlib.sha256(chave).digest()[0] % 4]
        bancos.update({ident: banco for ident in membros})
    return bancos

def avaliar_transacao(
    transacao: dict,
    contas: list[dict],
    instituicoes: dict[str, str],
    regras: dict | None = None,
) -> dict[str, Any]:
    """Avalia uma transação hipotética e devolve regras acionadas e decisão."""
    configuradas = validar_regras(regras)
    mapa_contas = {str(c["id_conta"]): c for c in contas}
    origem = str(transacao.get("de", transacao.get("conta_origem", "")))
    destino = str(transacao.get("para", transacao.get("conta_destino", "")))
    tipo = str(transacao.get("tipo", transacao.get("tipo_transacao", ""))).strip().casefold()
    try:
        data = date.fromisoformat(str(transacao["data"]))
        hora = time.fromisoformat(str(transacao["hora"]))
    except (KeyError, TypeError, ValueError) as erro:
        raise ValueError("Data ou hora da transação inválida.") from erro
    if origem not in mapa_contas or destino not in mapa_contas:
        raise ValueError("Conta de origem ou destino inexistente.")

    acionadas = []
    def registrar(nome, motivo):
        acao = configuradas[nome]["acao"]
        if acao != "desligada":
            acionadas.append({"regra": nome, "acao": acao, "motivo": motivo})

    if tipo == "pix":
        registrar("pix_24h", "PIX pode ser processado 24 horas por dia no cenário simulado.")
        noturno = hora >= time(20, 0) or hora < time(6, 0)
        pf = any("física" in str(mapa_contas[x].get("tipo_titular", "")).casefold()
                 for x in (origem, destino))
        if noturno and pf:
            registrar("pix_noturno_pf", "PIX entre 20:00 e 05:59 envolvendo conta de pessoa física.")
    elif tipo == "ted":
        if data.weekday() >= 5:
            registrar("ted_dia_util", "TED foi informada em sábado ou domingo.")
        if not (time(6, 30) <= hora <= time(17, 0)):
            registrar("ted_horario", "TED fora da janela simulada de 06:30 a 17:00.")
    elif tipo == "transferência":
        if instituicoes.get(origem) == instituicoes.get(destino):
            registrar("transferencia_mesma_instituicao", "As contas pertencem à mesma instituição fictícia.")

    bloqueios = [r for r in acionadas if r["acao"] == "bloquear"]
    alertas = [r for r in acionadas if r["acao"] == "alertar"]
    return {
        "valida": not bloqueios,
        "decisao": "bloquear" if bloqueios else "alertar" if alertas else "permitir",
        "regras_acionadas": acionadas,
        "aviso": "Regras fictícias para simulação acadêmica; não representam política bancária real.",
    }
