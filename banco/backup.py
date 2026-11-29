"""Rotinas de backup do NEXO para SQLite local ou MySQL."""
from __future__ import annotations

import sqlite3
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
import re

import db

RAIZ = Path(__file__).resolve().parents[1]
PASTA_BACKUPS = RAIZ / "dados" / "backups"
PADRAO_NOME = re.compile(r"^nexo_backup_\d{8}_\d{6}_\d{6}\.(?:db|sql)$")


def _nome_agora(extensao: str) -> str:
    return "nexo_backup_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f") + "." + extensao


def _sql_literal(valor) -> str:
    if valor is None:
        return "NULL"
    if isinstance(valor, bool):
        return "1" if valor else "0"
    if isinstance(valor, (int, float, Decimal)):
        return str(valor)
    if isinstance(valor, (datetime, date, time)):
        valor = valor.isoformat()
    if isinstance(valor, (bytes, bytearray, memoryview)):
        return "X'" + bytes(valor).hex() + "'"
    texto = str(valor)
    texto = (texto.replace("\\", "\\\\").replace("\0", "\\0")
             .replace("\n", "\\n").replace("\r", "\\r")
             .replace("\x1a", "\\Z").replace("'", "\\'"))
    return "'" + texto + "'"


def _backup_sqlite(destino: Path) -> None:
    origem = sqlite3.connect(db.SQLITE, timeout=20)
    copia = sqlite3.connect(destino)
    try:
        origem.backup(copia)
    finally:
        copia.close()
        origem.close()


def _backup_mysql(destino: Path) -> None:
    conexao = db.conectar_mysql()
    try:
        cursor = conexao.cursor()
        cursor.execute("START TRANSACTION WITH CONSISTENT SNAPSHOT")
        cursor.execute("SHOW TABLES")
        tabelas = [next(iter(linha.values())) for linha in cursor.fetchall()]
        partes = [
            "-- NEXO MySQL backup",
            "SET FOREIGN_KEY_CHECKS=0;",
            "SET NAMES utf8mb4;",
        ]
        for tabela in tabelas:
            nome = str(tabela).replace("`", "``")
            cursor.execute(f"SHOW CREATE TABLE `{nome}`")
            definicao = cursor.fetchone()
            criacao = next(v for k, v in definicao.items() if str(k).lower().startswith('create'))
            partes.extend([f"DROP TABLE IF EXISTS `{nome}`;", criacao + ";"])
            cursor.execute(f"SELECT * FROM `{nome}`")
            colunas = [desc[0] for desc in cursor.description]
            colunas_sql = ", ".join("`" + str(c).replace("`", "``") + "`" for c in colunas)
            for linha in cursor.fetchall():
                valores = ", ".join(_sql_literal(v) for v in linha.values())
                partes.append(f"INSERT INTO `{nome}` ({colunas_sql}) VALUES ({valores});")
        partes.append("SET FOREIGN_KEY_CHECKS=1;")
        destino.write_text("\n".join(partes) + "\n", encoding="utf-8")
    finally:
        conexao.close()


def criar_backup(diretorio: str | Path | None = None) -> Path:
    """Cria uma cópia consistente e retorna o caminho final."""
    pasta = Path(diretorio) if diretorio else PASTA_BACKUPS
    pasta.mkdir(parents=True, exist_ok=True)
    mysql = db.usando_mysql()
    nome = _nome_agora("sql" if mysql else "db")
    destino = pasta / nome
    if mysql:
        _backup_mysql(destino)
    else:
        if not Path(db.SQLITE).is_file():
            raise db.ErroBanco("Banco SQLite ainda não foi criado.")
        _backup_sqlite(destino)
    return destino


def listar_backups(diretorio: str | Path | None = None) -> list[dict]:
    pasta = Path(diretorio) if diretorio else PASTA_BACKUPS
    if not pasta.exists():
        return []
    itens = []
    for arquivo in pasta.iterdir():
        if arquivo.is_file() and PADRAO_NOME.fullmatch(arquivo.name):
            stat = arquivo.stat()
            itens.append({"nome": arquivo.name, "tamanho_bytes": stat.st_size,
                          "criado_em": datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="seconds")})
    return sorted(itens, key=lambda x: x["nome"], reverse=True)


def obter_backup(nome: str, diretorio: str | Path | None = None) -> Path:
    if not PADRAO_NOME.fullmatch(str(nome)) or Path(nome).name != nome:
        raise ValueError("Nome de backup inválido.")
    pasta = Path(diretorio) if diretorio else PASTA_BACKUPS
    arquivo = pasta / nome
    if not arquivo.is_file():
        raise FileNotFoundError("Backup não encontrado.")
    return arquivo
