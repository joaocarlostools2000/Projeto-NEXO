"""NEXO — protótipo do backend matemático.

Executar: python main.py
Entrada: MySQL (config.ini [mysql]) ou dados/contas.csv e dados/transacoes.csv.
Saída: saida/resultados_nexo.json
"""

import csv
import json
from collections import Counter, defaultdict
from datetime import date, time
from decimal import Decimal, InvalidOperation
from pathlib import Path

import networkx as nx
import numpy as np

PASTA = Path(__file__).resolve().parent
DADOS = PASTA / "dados"
PLANILHA_PADRAO = DADOS / "NEXO_Base_Transacoes.xlsx"
SAIDA = PASTA / "saida" / "resultados_nexo.json"

# PROPOSTA de teste do guia matemático, NÃO fórmula aprovada pela equipe.
PESOS = {"degree": 0.15, "betweenness": 0.25, "closeness": 0.10,
         "flow": 0.25, "imbalance": 0.25}
# Valores ilustrativos do HTML original, NÃO limites de risco comprovados.
LIMIAR_ANALISE = 45.0
LIMIAR_ALTA = 70.0


def ler_csv(nome):
    with (DADOS / nome).open(encoding="utf-8-sig", newline="") as arquivo:
        return list(csv.DictReader(arquivo))


def carregar_csv():
    return validar_dados(ler_csv("contas.csv"), ler_csv("transacoes.csv"))


def carregar_mysql():
    """Lê as tabelas contas/transacoes do MySQL no mesmo formato dos CSVs."""
    import db
    with db.conectar() as c:
        contas = c.execute("SELECT id_conta, tipo_titular, data_abertura FROM contas ORDER BY id_conta").fetchall()
        linhas = c.execute("SELECT id_transacao, conta_origem, conta_destino, valor, data, hora, tipo_transacao "
                           "FROM transacoes ORDER BY id_transacao").fetchall()
    if not contas:
        raise ValueError("As tabelas do MySQL estão vazias. Rode: python migrar_mysql.py")

    def hora(valor):  # PyMySQL devolve TIME como timedelta
        if hasattr(valor, "total_seconds"):
            minutos = int(valor.total_seconds()) // 60
            return f"{minutos // 60:02d}:{minutos % 60:02d}"
        return str(valor)[:5]

    contas = [{**c, "data_abertura": c["data_abertura"].isoformat()} for c in contas]
    linhas = [{**t, "valor": str(t["valor"]), "data": t["data"].isoformat(), "hora": hora(t["hora"])} for t in linhas]
    return validar_dados(contas, linhas)


def carregar_excel(caminho=None):
    """Carrega e valida a planilha XLSX padrão sem alterar o arquivo original."""
    from nucleo.importacao import prever_importacao

    arquivo = Path(caminho) if caminho else PLANILHA_PADRAO
    if not arquivo.is_file():
        raise FileNotFoundError(f"Planilha de dados não encontrada: {arquivo}")
    previa = prever_importacao(arquivo.name, arquivo.read_bytes())
    if not previa["valido"]:
        erros = previa["erros_contas"] + previa["erros_transacoes"]
        detalhes = "; ".join(f"linha {e['linha']}: {e['erro']}" for e in erros[:5])
        raise ValueError(f"Planilha {arquivo.name} inválida. {detalhes}")
    return validar_dados(previa["contas"], previa["transacoes"])


def carregar_dados():
    """Lê MySQL explicitamente configurado; no modo local prioriza XLSX e usa CSV como fallback."""
    import db
    if db.usando_mysql():
        return carregar_mysql()
    if PLANILHA_PADRAO.is_file():
        return carregar_excel()
    return carregar_csv()


# Motor matemático extraído para um módulo puro. A API pública antiga é mantida.
from nucleo.analise import (
    VERSAO_MOTOR, PESOS, LIMIAR_ANALISE, LIMIAR_ALTA,
    validar_dados, construir_grafos, calcular_matrizes, calcular_metricas,
    descobrir_comunidades, analise_espectral, min_max, score_e_ranking,
    detectar_padroes, calcular,
)

def gerar_resultados():
    dados = calcular(*carregar_dados())
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    with SAIDA.open("w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo, ensure_ascii=False, indent=2, allow_nan=False)
    return dados


if __name__ == "__main__":
    try:
        resultado = gerar_resultados()
        print("NEXO — processamento concluído!")
        print("Contas:", resultado["dashboard"]["total_contas"])
        print("Transações:", resultado["dashboard"]["total_transacoes"])
        print("Comunidades (Louvain):", resultado["dashboard"]["total_comunidades"])
        print("Conta líder do ranking:", resultado["contas"][0]["id"])
        print("Arquivo JSON:", SAIDA)
    except (FileNotFoundError, ValueError) as erro:
        print("Erro no processamento:", erro)
        raise SystemExit(1) from erro
