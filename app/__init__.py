"""Pacote web NEXO.

Os exports legados são carregados sob demanda para que importar módulos
auxiliares (por exemplo, o validador OpenID Connect) não inicialize o servidor
nem abra conexões com o banco de dados.
"""
from importlib import import_module

__all__ = ["app", "executar", "BASE_CONTAS", "BASE_TRANSACOES", "FONTE_DADOS"]


def __getattr__(nome):
    if nome not in __all__:
        raise AttributeError(f"module {__name__!r} has no attribute {nome!r}")
    servidor = import_module(".server", __name__)
    return getattr(servidor, nome)
