"""Importação controlada de planilhas e CSV para o NEXO.

O módulo trabalha em memória, limita o tamanho e a quantidade de registros e
não grava nada no banco. A confirmação definitiva pertence à camada de serviço.
"""
from __future__ import annotations

import csv
import io
import re
import unicodedata
from datetime import date, datetime, time
from typing import Any

from nucleo.analise import validar_dados

LIMITE_BYTES = 2 * 1024 * 1024
LIMITE_CONTAS = 300
LIMITE_TRANSACOES = 300
LIMITE_PREVIA = 50
MAX_ID = 40

CAMPOS = {
    "id_conta": ("id conta", "conta", "account id", "account", "codigo conta"),
    "tipo_titular": ("tipo titular", "titular", "tipo pessoa", "tipo conta", "holder type"),
    "data_abertura": ("data abertura", "abertura", "data cadastro", "opening date"),
    "id_transacao": ("id transacao", "transacao", "transaction id", "id"),
    "conta_origem": ("conta origem", "origem", "conta debitada", "from", "source"),
    "conta_destino": ("conta destino", "destino", "conta creditada", "to", "target"),
    "valor": ("valor", "valor transacao", "amount", "value"),
    "data": ("data", "data transacao", "date", "transaction date"),
    "hora": ("hora", "horario", "time", "transaction time"),
    "tipo_transacao": ("tipo transacao", "modalidade", "tipo", "transaction type"),
}

def _normalizar(texto: Any) -> str:
    bruto = unicodedata.normalize("NFKD", str(texto or ""))
    sem_acento = "".join(c for c in bruto if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", sem_acento.casefold()).strip()

def sugerir_mapeamento(cabecalhos: list[str]) -> dict[str, str | None]:
    """Sugere correspondência entre cabeçalhos do arquivo e campos do NEXO."""
    normalizados = {_normalizar(c): str(c) for c in cabecalhos}
    sugestao = {}
    for campo, aliases in CAMPOS.items():
        opcoes = [_normalizar(campo), *(_normalizar(a) for a in aliases)]
        sugestao[campo] = next((normalizados[x] for x in opcoes if x in normalizados), None)
    return sugestao

def _texto(valor: Any) -> str:
    if valor is None:
        return ""
    if isinstance(valor, (datetime, date)):
        return valor.isoformat()
    if isinstance(valor, time):
        return valor.strftime("%H:%M")
    return str(valor).strip()

def _ler_xlsx(conteudo: bytes):
    try:
        from openpyxl import load_workbook
    except ImportError as erro:
        raise ValueError("Para importar XLSX, instale openpyxl.") from erro
    try:
        wb = load_workbook(io.BytesIO(conteudo), read_only=True, data_only=True)
    except Exception as erro:
        raise ValueError("Arquivo XLSX inválido ou corrompido.") from erro
    abas = {_normalizar(nome): wb[nome] for nome in wb.sheetnames}
    aba_contas = abas.get("contas")
    aba_tx = abas.get("transacoes") or abas.get("transacoes bancarias")
    if aba_tx is None:
        wb.close()
        raise ValueError("A planilha precisa ter uma aba chamada 'Transacoes'.")
    def extrair(aba):
        linhas = aba.iter_rows(values_only=True)
        cab = next(linhas, ())
        cabecalhos = [_texto(x) for x in cab]
        return cabecalhos, [dict(zip(cabecalhos, linha)) for linha in linhas if any(x is not None for x in linha)]
    contas = extrair(aba_contas) if aba_contas else ([], [])
    tx = extrair(aba_tx)
    wb.close()
    return contas, tx

def _ler_csv(conteudo: bytes):
    try:
        texto = conteudo.decode("utf-8-sig")
    except UnicodeDecodeError as erro:
        raise ValueError("CSV precisa estar codificado em UTF-8.") from erro
    leitor = csv.DictReader(io.StringIO(texto), delimiter=";")
    if not leitor.fieldnames or len(leitor.fieldnames) == 1:
        leitor = csv.DictReader(io.StringIO(texto), delimiter=",")
    if not leitor.fieldnames:
        raise ValueError("CSV sem cabeçalho.")
    cabecalhos = list(leitor.fieldnames)
    linhas = list(leitor)
    return ([], []), (cabecalhos, linhas)

def _selecionar(linha: dict, campo: str, mapa: dict, obrigatorio: bool = True) -> str:
    coluna = mapa.get(campo)
    valor = _texto(linha.get(coluna)) if coluna else ""
    if obrigatorio and not valor:
        raise ValueError(f"Campo obrigatório ausente: {campo}.")
    return valor

def _conta_id(valor: str):
    if not valor or len(valor) > MAX_ID:
        raise ValueError(f"ID de conta deve ter de 1 a {MAX_ID} caracteres.")
    return valor

def prever_importacao(
    nome_arquivo: str,
    conteudo: bytes,
    mapeamento: dict | None = None,
    mascarar: bool = False,
) -> dict[str, Any]:
    """Lê e valida o arquivo sem persistir; devolve até 50 linhas de prévia."""
    if not isinstance(conteudo, (bytes, bytearray)) or not conteudo:
        raise ValueError("Selecione um arquivo válido.")
    if len(conteudo) > LIMITE_BYTES:
        raise ValueError("O arquivo excede o limite de 2 MB.")
    extensao = str(nome_arquivo).lower().rsplit(".", 1)[-1] if "." in str(nome_arquivo) else ""
    if extensao == "xlsx":
        (cab_contas, linhas_contas), (cab_tx, linhas_tx) = _ler_xlsx(bytes(conteudo))
    elif extensao == "csv":
        (cab_contas, linhas_contas), (cab_tx, linhas_tx) = _ler_csv(bytes(conteudo))
    else:
        raise ValueError("Formato não suportado. Envie .xlsx ou .csv.")

    mapa = {**sugerir_mapeamento(cab_tx), **(mapeamento or {})}
    mapa_contas = sugerir_mapeamento(cab_contas)
    mapa_contas.update({k: v for k, v in (mapeamento or {}).items() if k in {"id_conta", "tipo_titular", "data_abertura"}})

    contas, erros_contas = [], []
    ids_contas_vistos = set()
    for numero, linha in enumerate(linhas_contas, start=2):
        try:
            ident = _conta_id(_selecionar(linha, "id_conta", mapa_contas))
            if ident in ids_contas_vistos:
                raise ValueError(f"ID de conta duplicado: {ident}.")
            tipo = _selecionar(linha, "tipo_titular", mapa_contas)
            abertura = _selecionar(linha, "data_abertura", mapa_contas)
            date.fromisoformat(abertura[:10])
            contas.append({"id_conta": ident, "tipo_titular": tipo, "data_abertura": abertura[:10]})
            ids_contas_vistos.add(ident)
        except ValueError as erro:
            erros_contas.append({"linha": numero, "erro": str(erro)})

    if not contas:
        ids = set()
        for linha in linhas_tx:
            for campo in ("conta_origem", "conta_destino"):
                coluna = mapa.get(campo)
                valor = _texto(linha.get(coluna)) if coluna else ""
                if valor:
                    ids.add(valor)
        contas = [{"id_conta": ident, "tipo_titular": "Não informado", "data_abertura": "1970-01-01"}
                  for ident in sorted(ids)]

    transacoes, erros_tx = [], []
    vistos = set()
    for numero, linha in enumerate(linhas_tx, start=2):
        try:
            tx = {
                "id_transacao": _selecionar(linha, "id_transacao", mapa),
                "conta_origem": _selecionar(linha, "conta_origem", mapa),
                "conta_destino": _selecionar(linha, "conta_destino", mapa),
                "valor": _selecionar(linha, "valor", mapa),
                "data": _selecionar(linha, "data", mapa)[:10],
                "hora": _selecionar(linha, "hora", mapa),
                "tipo_transacao": _selecionar(linha, "tipo_transacao", mapa),
            }
            if "T" in tx["hora"]:
                tx["hora"] = datetime.fromisoformat(tx["hora"]).strftime("%H:%M")
            if len(tx["id_transacao"]) > MAX_ID:
                raise ValueError(f"ID de transação excede {MAX_ID} caracteres.")
            if tx["id_transacao"] in vistos:
                raise ValueError(f"ID de transação duplicado: {tx['id_transacao']}.")
            vistos.add(tx["id_transacao"])
            validar_dados(contas, [tx])
            transacoes.append(tx)
        except (ValueError, KeyError) as erro:
            erros_tx.append({"linha": numero, "erro": str(erro)})

    if len(contas) > LIMITE_CONTAS:
        raise ValueError(f"Limite de {LIMITE_CONTAS} contas excedido.")
    if len(linhas_tx) > LIMITE_TRANSACOES:
        raise ValueError(f"Limite de {LIMITE_TRANSACOES} transações excedido.")
    if not contas:
        erros_contas.append({"linha": 0, "erro": "Nenhuma conta foi identificada."})

    if mascarar and contas:
        mapa_ids = {c["id_conta"]: f"C{i:03d}" for i, c in enumerate(sorted(contas, key=lambda x: x["id_conta"]), 1)}
        mapa_tx = {t["id_transacao"]: f"T{i:04d}" for i, t in enumerate(transacoes, 1)}
        contas = [{**c, "id_conta": mapa_ids[c["id_conta"]]} for c in contas]
        transacoes = [{**t, "id_transacao": mapa_tx[t["id_transacao"]],
                       "conta_origem": mapa_ids[t["conta_origem"]],
                       "conta_destino": mapa_ids[t["conta_destino"]]} for t in transacoes]

    return {
        "valido": not erros_contas and not erros_tx and bool(contas) and bool(transacoes),
        "contas": contas,
        "transacoes": transacoes,
        "erros_contas": erros_contas,
        "erros_transacoes": erros_tx,
        "previa": transacoes[:LIMITE_PREVIA],
        "mapeamento_sugerido": {"contas": mapa_contas, "transacoes": mapa},
        "cabecalhos": {"contas": cab_contas, "transacoes": cab_tx},
        "resumo": {"contas": len(contas), "transacoes": len(transacoes),
                   "erros_contas": len(erros_contas), "erros_transacoes": len(erros_tx),
                   "linhas_na_previa": min(len(transacoes), LIMITE_PREVIA)},
        "mascarado": bool(mascarar),
        "aviso": "A importação exige revisão humana antes da substituição da base.",
    }

def modelo_xlsx() -> bytes:
    """Gera modelo XLSX com as duas abas esperadas."""
    try:
        from openpyxl import Workbook
    except ImportError as erro:
        raise ValueError("Para gerar o modelo XLSX, instale openpyxl.") from erro
    wb = Workbook()
    contas = wb.active
    contas.title = "Contas"
    contas.append(["id_conta", "tipo_titular", "data_abertura"])
    contas.append(["C001", "Pessoa Física", "2024-01-15"])
    contas.append(["C002", "Pessoa Jurídica", "2024-02-01"])
    tx = wb.create_sheet("Transacoes")
    tx.append(["id_transacao", "conta_origem", "conta_destino", "valor", "data", "hora", "tipo_transacao"])
    tx.append(["T0001", "C001", "C002", "150.00", "2026-01-15", "10:30", "PIX"])
    saida = io.BytesIO()
    wb.save(saida)
    wb.close()
    return saida.getvalue()
