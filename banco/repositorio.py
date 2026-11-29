"""Repositório de simulações, cenários, casos e cache do NEXO."""
from __future__ import annotations

import json
import zlib
from datetime import datetime
import db

LIMITE_SIMULACOES = 200

def _agora():
    return datetime.utcnow().isoformat(timespec="seconds")

def listar_transacoes_simuladas(usuario_id: int) -> list[dict]:
    with db.conectar() as c:
        linhas = c.execute(
            """SELECT id_transacao, conta_origem, conta_destino, valor, data, hora, tipo_transacao
               FROM simulacao_transacoes WHERE usuario_id = ? ORDER BY criado_em, id_transacao""",
            (usuario_id,),
        ).fetchall()
    return [{"id_transacao": x["id_transacao"], "conta_origem": x["conta_origem"],
             "conta_destino": x["conta_destino"], "valor": str(x["valor"]),
             "data": str(x["data"]), "hora": str(x["hora"])[:5],
             "tipo_transacao": x["tipo_transacao"]} for x in linhas]

def proximo_id_simulacao(usuario_id: int) -> str:
    linhas = listar_transacoes_simuladas(usuario_id)
    usados = {x["id_transacao"] for x in linhas}
    numero = 1
    while f"S{numero:04d}" in usados:
        numero += 1
    return f"S{numero:04d}"

def adicionar_transacao_simulada(usuario_id: int, transacao: dict) -> None:
    with db.conectar() as c:
        qtd = c.execute("SELECT COUNT(*) AS total FROM simulacao_transacoes WHERE usuario_id = ?",
                        (usuario_id,)).fetchone()["total"]
        if int(qtd) >= LIMITE_SIMULACOES:
            raise ValueError(f"Limite de {LIMITE_SIMULACOES} transações simuladas por usuário atingido.")
        c.execute(
            """INSERT INTO simulacao_transacoes
               (usuario_id, id_transacao, conta_origem, conta_destino, valor, data, hora, tipo_transacao, criado_em)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (usuario_id, transacao["id_transacao"], transacao["conta_origem"],
             transacao["conta_destino"], transacao["valor"], transacao["data"],
             transacao["hora"], transacao["tipo_transacao"], _agora()),
        )

def substituir_simulacoes(usuario_id: int, transacoes: list[dict]) -> None:
    if len(transacoes) > LIMITE_SIMULACOES:
        raise ValueError(f"Limite de {LIMITE_SIMULACOES} transações simuladas por usuário atingido.")
    agora = _agora()
    with db.conectar() as c:
        c.execute("DELETE FROM simulacao_transacoes WHERE usuario_id = ?", (usuario_id,))
        for t in transacoes:
            c.execute(
                """INSERT INTO simulacao_transacoes
                   (usuario_id, id_transacao, conta_origem, conta_destino, valor, data, hora, tipo_transacao, criado_em)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (usuario_id, t["id_transacao"], t["conta_origem"], t["conta_destino"],
                 t["valor"], t["data"], t["hora"], t["tipo_transacao"], agora),
            )


def remover_transacao_simulada(usuario_id: int, ident: str) -> bool:
    with db.conectar() as c:
        cur = c.execute("DELETE FROM simulacao_transacoes WHERE usuario_id = ? AND id_transacao = ?",
                  (usuario_id, ident))
        return cur.rowcount > 0

def limpar_simulacoes(usuario_id: int) -> None:
    with db.conectar() as c:
        c.execute("DELETE FROM simulacao_transacoes WHERE usuario_id = ?", (usuario_id,))

def salvar_cenario(usuario_id: int, nome: str, payload: dict) -> int:
    nome = str(nome or "").strip()
    if not nome or len(nome) > 120:
        raise ValueError("O nome do cenário deve ter de 1 a 120 caracteres.")
    texto = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    with db.conectar() as c:
        cur = c.execute("INSERT INTO cenarios (usuario_id, nome, payload_json, criado_em) VALUES (?, ?, ?, ?)",
                        (usuario_id, nome, texto, _agora()))
        return int(getattr(cur, "lastrowid", 0) or 0)

def listar_cenarios(usuario_id: int) -> list[dict]:
    with db.conectar() as c:
        linhas = c.execute("SELECT id, nome, criado_em FROM cenarios WHERE usuario_id = ? ORDER BY id DESC",
                           (usuario_id,)).fetchall()
    return [dict(x) for x in linhas]

def buscar_cenario(usuario_id: int, cenario_id: int) -> dict | None:
    with db.conectar() as c:
        linha = c.execute("SELECT id, nome, payload_json, criado_em FROM cenarios WHERE usuario_id = ? AND id = ?",
                          (usuario_id, cenario_id)).fetchone()
    if not linha:
        return None
    return {"id": linha["id"], "nome": linha["nome"],
            "payload": json.loads(linha["payload_json"]), "criado_em": linha["criado_em"]}

def excluir_cenario(usuario_id: int, cenario_id: int) -> bool:
    with db.conectar() as c:
        cur = c.execute("DELETE FROM cenarios WHERE usuario_id = ? AND id = ?", (usuario_id, cenario_id))
        return cur.rowcount > 0

def registrar_caso(conta_id: str, situacao: str, comentario: str, usuario: str) -> None:
    if len(str(comentario or "").strip()) < 5:
        raise ValueError("O comentário precisa ter pelo menos 5 caracteres.")
    agora = _agora()
    with db.conectar() as c:
        c.execute("DELETE FROM casos WHERE conta_id = ?", (conta_id,))
        c.execute("INSERT INTO casos (conta_id, situacao, atualizado_por, atualizado_em) VALUES (?, ?, ?, ?)",
                  (conta_id, situacao, usuario, agora))
        c.execute("INSERT INTO casos_historico (conta_id, situacao, comentario, usuario, criado_em) VALUES (?, ?, ?, ?, ?)",
                  (conta_id, situacao, comentario.strip(), usuario, agora))

def historico_caso(conta_id: str) -> list[dict]:
    with db.conectar() as c:
        linhas = c.execute("SELECT situacao, comentario, usuario, criado_em FROM casos_historico WHERE conta_id = ? ORDER BY id DESC",
                           (conta_id,)).fetchall()
    return [dict(x) for x in linhas]

def obter_cache(assinatura: str) -> dict | None:
    with db.conectar() as c:
        linha = c.execute("SELECT resultado FROM analises_cache WHERE assinatura = ?", (assinatura,)).fetchone()
    if not linha:
        return None
    return json.loads(zlib.decompress(linha["resultado"]).decode("utf-8"))

def salvar_cache(assinatura: str, resultado: dict) -> None:
    conteudo = zlib.compress(json.dumps(resultado, ensure_ascii=False, allow_nan=False).encode("utf-8"), level=6)
    agora = _agora()
    with db.conectar() as c:
        c.execute("DELETE FROM analises_cache WHERE assinatura = ?", (assinatura,))
        c.execute("INSERT INTO analises_cache (assinatura, resultado, criado_em) VALUES (?, ?, ?)",
                  (assinatura, conteudo, agora))

def listar_casos() -> list[dict]:
    with db.conectar() as c:
        linhas = c.execute("SELECT conta_id, situacao, atualizado_por, atualizado_em FROM casos ORDER BY atualizado_em DESC").fetchall()
    return [dict(x) for x in linhas]

def obter_caso(conta_id: str) -> dict | None:
    with db.conectar() as c:
        linha = c.execute("SELECT conta_id, situacao, atualizado_por, atualizado_em FROM casos WHERE conta_id = ?",
                          (conta_id,)).fetchone()
    return dict(linha) if linha else None

def carregar_parametros_risco() -> dict:
    with db.conectar() as c:
        linhas = c.execute("SELECT chave, valor FROM parametros_risco").fetchall()
    return {x["chave"]: json.loads(x["valor"]) for x in linhas}

def salvar_parametros_risco(parametros: dict) -> None:
    agora = _agora()
    with db.conectar() as c:
        for chave, valor in parametros.items():
            c.execute("DELETE FROM parametros_risco WHERE chave = ?", (chave,))
            c.execute("INSERT INTO parametros_risco (chave, valor, atualizado_em) VALUES (?, ?, ?)",
                      (chave, json.dumps(valor, ensure_ascii=False), agora))

def carregar_regras_modalidade() -> dict:
    with db.conectar() as c:
        linhas = c.execute("SELECT regra, acao FROM regras_modalidade").fetchall()
    return {x["regra"]: {"acao": x["acao"]} for x in linhas}

def salvar_regra_modalidade(regra: str, acao: str) -> None:
    agora = _agora()
    with db.conectar() as c:
        c.execute("DELETE FROM regras_modalidade WHERE regra = ?", (regra,))
        c.execute("INSERT INTO regras_modalidade (regra, acao, atualizado_em) VALUES (?, ?, ?)",
                  (regra, acao, agora))

def carregar_preferencias(usuario_id: int) -> dict:
    with db.conectar() as c:
        linhas = c.execute("SELECT chave, valor FROM preferencias WHERE usuario_id = ?", (usuario_id,)).fetchall()
    return {x["chave"]: json.loads(x["valor"]) for x in linhas}

def salvar_preferencias(usuario_id: int, preferencias: dict) -> None:
    with db.conectar() as c:
        for chave, valor in preferencias.items():
            c.execute("DELETE FROM preferencias WHERE usuario_id = ? AND chave = ?", (usuario_id, chave))
            c.execute("INSERT INTO preferencias (usuario_id, chave, valor) VALUES (?, ?, ?)",
                      (usuario_id, chave, json.dumps(valor, ensure_ascii=False)))

def carregar_base_importada():
    with db.conectar() as c:
        contas = c.execute("SELECT id_conta, tipo_titular, data_abertura FROM contas_importadas ORDER BY id_conta").fetchall()
        transacoes = c.execute(
            """SELECT id_transacao, conta_origem, conta_destino, valor, data, hora, tipo_transacao
               FROM transacoes_importadas ORDER BY id_transacao"""
        ).fetchall()
    if not contas:
        return None
    contas = [dict(x) for x in contas]
    transacoes = [{"id_transacao": x["id_transacao"], "conta_origem": x["conta_origem"],
                   "conta_destino": x["conta_destino"], "valor": str(x["valor"]),
                   "data": str(x["data"]), "hora": str(x["hora"])[:5],
                   "tipo_transacao": x["tipo_transacao"]} for x in transacoes]
    return contas, transacoes

def substituir_base(contas: list[dict], transacoes: list[dict], usuario_id: int, nome_arquivo: str) -> None:
    """Substitui a base importada e limpa artefatos derivados em uma transação."""
    agora = _agora()
    with db.conectar() as c:
        for tabela in ("contas_importadas", "transacoes_importadas", "simulacao_transacoes",
                       "simulacoes", "cenarios", "casos", "casos_historico", "analises_cache"):
            c.execute(f"DELETE FROM {tabela}")
        for conta in contas:
            c.execute(
                "INSERT INTO contas_importadas (id_conta, tipo_titular, data_abertura) VALUES (?, ?, ?)",
                (conta["id_conta"], conta["tipo_titular"], conta["data_abertura"]),
            )
        for tx in transacoes:
            c.execute(
                """INSERT INTO transacoes_importadas
                   (id_transacao, conta_origem, conta_destino, valor, data, hora, tipo_transacao)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (tx["id"], tx["de"], tx["para"], f"{tx['valor']:.2f}", tx["data"], tx["hora"], tx["tipo"]),
            )
        c.execute(
            """INSERT INTO historico_importacoes
               (nome_arquivo, usuario_id, quantidade_contas, quantidade_transacoes, criado_em)
               VALUES (?, ?, ?, ?, ?)""",
            (str(nome_arquivo)[:255], usuario_id, len(contas), len(transacoes), agora),
        )

def limpar_base_importada() -> None:
    with db.conectar() as c:
        for tabela in ("contas_importadas", "transacoes_importadas", "simulacao_transacoes",
                       "simulacoes", "cenarios", "casos", "casos_historico", "analises_cache"):
            c.execute(f"DELETE FROM {tabela}")

def historico_importacoes() -> list[dict]:
    with db.conectar() as c:
        linhas = c.execute(
            """SELECT id, nome_arquivo, quantidade_contas, quantidade_transacoes, criado_em
               FROM historico_importacoes ORDER BY id DESC LIMIT 50"""
        ).fetchall()
    return [dict(x) for x in linhas]
