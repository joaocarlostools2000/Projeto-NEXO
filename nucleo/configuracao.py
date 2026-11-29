"""Configuração do NEXO com precedência ambiente > .env > config.ini.

Valores sensíveis devem permanecer fora do repositório. Este módulo não importa
Flask nem conecta ao banco; apenas resolve e valida configurações.
"""
from __future__ import annotations

import configparser
import os
from pathlib import Path
from typing import Mapping

RAIZ = Path(__file__).resolve().parents[1]


def _ler_env(caminho: Path) -> dict[str, str]:
    valores: dict[str, str] = {}
    if not caminho.is_file():
        return valores
    for numero, linha in enumerate(caminho.read_text(encoding="utf-8").splitlines(), 1):
        texto = linha.strip()
        if not texto or texto.startswith("#"):
            continue
        if texto.startswith("export "):
            texto = texto[7:].lstrip()
        if "=" not in texto:
            continue
        chave, valor = texto.split("=", 1)
        chave, valor = chave.strip(), valor.strip()
        if not chave:
            continue
        if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in ("'", '"'):
            valor = valor[1:-1]
        elif " #" in valor:
            valor = valor.split(" #", 1)[0].rstrip()
        valores[chave] = valor
    return valores


def carregar_configuracao(
    raiz: str | Path | None = None,
    ambiente: Mapping[str, str] | None = None,
) -> dict[str, str]:
    """Retorna chaves normalizadas; valores do ambiente sempre têm prioridade."""
    base = Path(raiz).resolve() if raiz else RAIZ
    arquivo = configparser.ConfigParser()
    ini = base / "config.ini"
    if ini.is_file():
        arquivo.read(ini, encoding="utf-8")

    resultado: dict[str, str] = {}
    for secao in arquivo.sections():
        for chave, valor in arquivo.items(secao):
            resultado[chave.upper()] = valor.strip()

    resultado.update({k.upper(): v for k, v in _ler_env(base / ".env").items()})
    fonte_ambiente = ambiente if ambiente is not None else os.environ
    resultado.update({k.upper(): str(v) for k, v in fonte_ambiente.items() if v is not None})
    return resultado


def modo_banco(config: Mapping[str, str] | None = None) -> str:
    """Seleciona SQLite local ou MySQL; NEXO_BANCO=local força SQLite."""
    cfg = config or carregar_configuracao()
    escolha = str(cfg.get("NEXO_BANCO", "")).strip().lower()
    if escolha in {"local", "sqlite"}:
        return "sqlite"
    if escolha in {"mysql", "aiven"}:
        if not str(cfg.get("DB_HOST", cfg.get("HOST", ""))).strip():
            raise ValueError("DB_HOST é obrigatório para usar o banco MySQL.")
        return "mysql"
    return "mysql" if str(cfg.get("DB_HOST", cfg.get("HOST", ""))).strip() else "sqlite"


def configuracao_mysql(config: Mapping[str, str] | None = None) -> dict[str, str]:
    """Extrai opções MySQL sem expor credenciais em mensagens de erro."""
    cfg = config or carregar_configuracao()
    host = str(cfg.get("DB_HOST", cfg.get("HOST", ""))).strip()
    if not host:
        raise ValueError("DB_HOST não foi configurado.")
    obrigatorias = {
        "host": host,
        "user": str(cfg.get("DB_USER", cfg.get("USER", cfg.get("USUARIO", "")))).strip(),
        "password": str(cfg.get("DB_PASSWORD", cfg.get("PASSWORD", cfg.get("SENHA", "")))),
        "database": str(cfg.get("DB_NAME", cfg.get("DATABASE", cfg.get("BANCO", "nexo")))).strip(),
        "port": str(cfg.get("DB_PORT", cfg.get("PORT", cfg.get("PORTA", "3306")))).strip(),
        "ssl_ca": str(cfg.get("DB_SSL_CA", cfg.get("SSL_CA", ""))).strip(),
    }
    if not obrigatorias["user"] or not obrigatorias["password"]:
        raise ValueError("DB_USER e DB_PASSWORD são obrigatórios para o MySQL.")
    try:
        porta = int(obrigatorias["port"])
    except ValueError as erro:
        raise ValueError("DB_PORT precisa ser um número inteiro.") from erro
    if not 1 <= porta <= 65535:
        raise ValueError("DB_PORT deve estar entre 1 e 65535.")
    obrigatorias["port"] = str(porta)
    return obrigatorias
