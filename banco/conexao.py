"""Fachada única de conexão, preservando compatibilidade com db.py legado."""
from db import conectar, usando_mysql, descricao, ErroBanco

__all__ = ["conectar", "usando_mysql", "descricao", "ErroBanco"]
