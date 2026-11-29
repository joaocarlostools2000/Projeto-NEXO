"""Migrações versionadas e idempotentes do banco do NEXO."""
from __future__ import annotations

from datetime import datetime
import db

VERSAO_ESQUEMA = 9

def _criar_tabelas(c, mysql: bool):
    pk = "BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY" if mysql else "INTEGER PRIMARY KEY AUTOINCREMENT"
    texto_longo = "LONGTEXT" if mysql else "TEXT"
    blob = "LONGBLOB" if mysql else "BLOB"

    # M1 — convites e controle complementar de acesso. Usuários, tokens e auditoria
    # existentes continuam sendo criados pelo módulo auth.py legado.
    c.execute(f"""CREATE TABLE IF NOT EXISTS convites (
        id {pk}, email VARCHAR(255) NOT NULL, cargo VARCHAR(40) NOT NULL,
        token_hash VARCHAR(128) NOT NULL UNIQUE, expira_em VARCHAR(40) NOT NULL,
        criado_por VARCHAR(255), criado_em VARCHAR(40) NOT NULL, usado_em VARCHAR(40)
    )""")

    # M2 — simulações persistidas por usuário.
    c.execute(f"""CREATE TABLE IF NOT EXISTS simulacoes (
        id {pk}, usuario_id BIGINT NOT NULL, nome VARCHAR(120) NOT NULL,
        criado_em VARCHAR(40) NOT NULL, atualizado_em VARCHAR(40) NOT NULL
    )""")
    c.execute(f"""CREATE TABLE IF NOT EXISTS simulacao_transacoes (
        usuario_id BIGINT NOT NULL, id_transacao VARCHAR(40) NOT NULL,
        conta_origem VARCHAR(40) NOT NULL, conta_destino VARCHAR(40) NOT NULL,
        valor DECIMAL(18,2) NOT NULL, data VARCHAR(10) NOT NULL,
        hora VARCHAR(8) NOT NULL, tipo_transacao VARCHAR(40) NOT NULL,
        criado_em VARCHAR(40) NOT NULL, PRIMARY KEY (usuario_id, id_transacao)
    )""")

    # M3 — cache matemático compactado e endereçado por assinatura SHA-256.
    c.execute(f"""CREATE TABLE IF NOT EXISTS analises_cache (
        assinatura CHAR(64) PRIMARY KEY, resultado {blob} NOT NULL,
        criado_em VARCHAR(40) NOT NULL
    )""")

    # M4 — invalidação de sessões e identidades externas.
    c.execute(f"""CREATE TABLE IF NOT EXISTS versoes_sessao (
        usuario_id BIGINT PRIMARY KEY, versao INTEGER NOT NULL DEFAULT 0
    )""")
    c.execute(f"""CREATE TABLE IF NOT EXISTS identidades_google (
        id {pk}, usuario_id BIGINT NOT NULL, sub VARCHAR(255) NOT NULL UNIQUE,
        email VARCHAR(255) NOT NULL, criado_em VARCHAR(40) NOT NULL
    )""")

    # M5 — casos de investigação e histórico imutável de alterações.
    c.execute(f"""CREATE TABLE IF NOT EXISTS casos (
        conta_id VARCHAR(40) PRIMARY KEY, situacao VARCHAR(40) NOT NULL,
        atualizado_por VARCHAR(255) NOT NULL, atualizado_em VARCHAR(40) NOT NULL
    )""")
    c.execute(f"""CREATE TABLE IF NOT EXISTS casos_historico (
        id {pk}, conta_id VARCHAR(40) NOT NULL, situacao VARCHAR(40) NOT NULL,
        comentario {texto_longo} NOT NULL, usuario VARCHAR(255) NOT NULL,
        criado_em VARCHAR(40) NOT NULL
    )""")

    # M6 — regras bancárias e cenários salvos.
    c.execute(f"""CREATE TABLE IF NOT EXISTS regras_modalidade (
        regra VARCHAR(80) PRIMARY KEY, acao VARCHAR(20) NOT NULL,
        atualizado_em VARCHAR(40) NOT NULL
    )""")
    c.execute(f"""CREATE TABLE IF NOT EXISTS cenarios (
        id {pk}, usuario_id BIGINT NOT NULL, nome VARCHAR(120) NOT NULL,
        payload_json {texto_longo} NOT NULL, criado_em VARCHAR(40) NOT NULL
    )""")

    # M7 — parâmetros de risco e preferências por usuário.
    c.execute(f"""CREATE TABLE IF NOT EXISTS parametros_risco (
        chave VARCHAR(80) PRIMARY KEY, valor VARCHAR(120) NOT NULL,
        atualizado_em VARCHAR(40) NOT NULL
    )""")
    c.execute(f"""CREATE TABLE IF NOT EXISTS preferencias (
        usuario_id BIGINT NOT NULL, chave VARCHAR(80) NOT NULL,
        valor {texto_longo} NOT NULL, PRIMARY KEY (usuario_id, chave)
    )""")

    # M8 — base importada e histórico de importações.
    c.execute(f"""CREATE TABLE IF NOT EXISTS contas_importadas (
        id_conta VARCHAR(40) PRIMARY KEY, tipo_titular VARCHAR(80) NOT NULL,
        data_abertura VARCHAR(10) NOT NULL
    )""")
    c.execute(f"""CREATE TABLE IF NOT EXISTS transacoes_importadas (
        id_transacao VARCHAR(40) PRIMARY KEY, conta_origem VARCHAR(40) NOT NULL,
        conta_destino VARCHAR(40) NOT NULL, valor DECIMAL(18,2) NOT NULL,
        data VARCHAR(10) NOT NULL, hora VARCHAR(8) NOT NULL,
        tipo_transacao VARCHAR(40) NOT NULL
    )""")
    c.execute(f"""CREATE TABLE IF NOT EXISTS historico_importacoes (
        id {pk}, nome_arquivo VARCHAR(255) NOT NULL, usuario_id BIGINT NOT NULL,
        quantidade_contas INTEGER NOT NULL, quantidade_transacoes INTEGER NOT NULL,
        criado_em VARCHAR(40) NOT NULL
    )""")
    c.execute(f"""CREATE TABLE IF NOT EXISTS mapeamentos_importacao (
        usuario_id BIGINT NOT NULL, nome VARCHAR(120) NOT NULL,
        payload_json {texto_longo} NOT NULL, PRIMARY KEY (usuario_id, nome)
    )""")

def _migrar_email_confirmacao(c, mysql: bool):
    """M9 — confirmação de e-mail para novos cadastros."""
    if mysql:
        coluna = c.execute("SHOW COLUMNS FROM usuarios LIKE 'email_confirmado'").fetchone()
        if coluna is None:
            c.execute("ALTER TABLE usuarios ADD COLUMN email_confirmado TINYINT NOT NULL DEFAULT 1")
    else:
        colunas = c.execute("PRAGMA table_info(usuarios)").fetchall()
        if not any(x["name"] == "email_confirmado" for x in colunas):
            c.execute("ALTER TABLE usuarios ADD COLUMN email_confirmado INTEGER NOT NULL DEFAULT 1")
    pk = "BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY" if mysql else "INTEGER PRIMARY KEY AUTOINCREMENT"
    c.execute(f"""CREATE TABLE IF NOT EXISTS tokens_confirmacao (
        id {pk}, usuario_id BIGINT NOT NULL, token_hash VARCHAR(128) NOT NULL UNIQUE,
        expira_em VARCHAR(40) NOT NULL, usado INTEGER NOT NULL DEFAULT 0,
        criado_em VARCHAR(40) NOT NULL
    )""")


def migrar() -> int:
    """Cria/atualiza o esquema até a versão suportada; não apaga dados."""
    mysql = db.usando_mysql()
    with db.conectar() as c:
        c.execute(f"""CREATE TABLE IF NOT EXISTS versao_esquema (
            id INTEGER PRIMARY KEY, versao INTEGER NOT NULL,
            aplicado_em VARCHAR(40) NOT NULL
        )""")
        linha = c.execute("SELECT versao FROM versao_esquema WHERE id = 1").fetchone()
        versao = int(linha["versao"]) if linha else 0
        if versao > VERSAO_ESQUEMA:
            raise RuntimeError(
                f"O banco está na versão {versao}, mas este código suporta até {VERSAO_ESQUEMA}. "
                "Atualize a aplicação antes de continuar."
            )
        if versao == 0:
            agora = datetime.utcnow().isoformat(timespec="seconds")
            c.execute("INSERT INTO versao_esquema (id, versao, aplicado_em) VALUES (1, 0, ?)", (agora,))
        if versao < VERSAO_ESQUEMA:
            _criar_tabelas(c, mysql)
            if versao < 9:
                _migrar_email_confirmacao(c, mysql)
            agora = datetime.utcnow().isoformat(timespec="seconds")
            c.execute("UPDATE versao_esquema SET versao = ?, aplicado_em = ? WHERE id = 1",
                      (VERSAO_ESQUEMA, agora))
    return VERSAO_ESQUEMA
