"""Cria (ou promove) um administrador do NEXO.

Executar: python criar_admin.py
Se o CPF/CNPJ já estiver cadastrado, o usuário é promovido a Administrador.
"""

from getpass import getpass

import auth
from banco.migracoes import migrar

auth.iniciar_banco()
migrar()
print("NEXO — criação de administrador\n")
try:
    documento = input("CPF ou CNPJ: ")
    doc, tipo = auth.validar_documento(documento)
    existente = auth.buscar_por_documento(doc)
    if existente:
        usuario = auth.alterar_usuario(existente["id"], cargo="administrador", ativo=True, por="criar_admin.py")
        print(f"\n{usuario['nome']} ({usuario['documento']}) agora é Administrador.")
    else:
        nome = input("Nome completo / razão social: ")
        email = input("E-mail (usado na recuperação de senha): ")
        senha = getpass("Senha (mín. 8, letras e números): ")
        confirmacao = getpass("Confirme a senha: ")
        usuario = auth.cadastrar(doc, nome, email, senha, confirmacao, cargo="administrador")
        auth.registrar("admin_criado", doc, "criar_admin.py")
        print(f"\nAdministrador {usuario['nome']} ({usuario['documento']}) criado.")
except auth.ErroAuth as erro:
    print("Erro:", erro)
    raise SystemExit(1) from erro
