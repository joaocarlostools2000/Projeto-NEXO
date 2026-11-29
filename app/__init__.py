"""Aplicação web do NEXO e exports legados para compatibilidade."""
from .server import app, executar, BASE_CONTAS, BASE_TRANSACOES, FONTE_DADOS

__all__ = ["app", "executar", "BASE_CONTAS", "BASE_TRANSACOES", "FONTE_DADOS"]
