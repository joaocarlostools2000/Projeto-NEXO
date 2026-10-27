"""Teste de integração com o MySQL (Aiven) usando um banco TEMPORÁRIO.

Executar: python testar_mysql.py
Cria o banco 'nexo_teste', migra os dados, testa login/cadastro/recuperação/cargos
e a API do simulador, e apaga o banco no final. O banco real ('nexo') não é tocado.
"""
import os
import re
import subprocess
import sys

os.environ["NEXO_MYSQL_BANCO"] = "nexo_teste"
import db  # noqa: E402

if not db.usando_mysql():
    print("Seção [mysql] do config.ini não preenchida; nada a testar.")
    raise SystemExit(1)

r = subprocess.run([sys.executable, "migrar_mysql.py", "--recriar"], capture_output=True, text=True, env=os.environ)
print(r.stdout[-400:])
assert r.returncode == 0, r.stdout + r.stderr

try:
    import auth
    import main
    contas, transacoes = main.carregar_dados()
    assert (len(contas), len(transacoes)) == (40, 160)
    assert main.carregar_csv() == (contas, transacoes), "MySQL diferente do CSV"

    import app as servidor
    import envio_email
    enviados = []
    envio_email.enviar = lambda destino, assunto, texto, html=None: enviados.append(texto)
    H = {"X-Requested-With": "NEXO"}
    c = servidor.app.test_client()
    doc = "39053344705"
    assert c.post("/auth/verificar", headers=H, json={"documento": doc}).get_json()["cadastrado"] is False
    r = c.post("/auth/cadastrar", headers=H, json={"documento": doc, "nome": "Teste MySQL", "email": "mysql@nexo.test",
                                                   "senha": "Mysql2026", "confirmacao": "Mysql2026"})
    assert r.status_code == 201, r.get_json()
    assert c.post("/auth/cadastrar", headers=H, json={"documento": doc, "nome": "Dup", "email": "d@d.com",
                                                      "senha": "Mysql2026", "confirmacao": "Mysql2026"}).status_code == 400
    assert c.get("/api/resultados").get_json()["dashboard"]["total_transacoes"] == 160
    c.post("/auth/sair", headers=H)
    r = c.post("/auth/entrar", headers=H, json={"documento": doc, "senha": "errada1"})
    assert "Restam 4" in r.get_json()["erro"]
    assert c.post("/auth/esqueci", headers=H, json={"documento": doc}).status_code == 200
    token = re.search(r"token=([\w-]+)", enviados[-1]).group(1)
    assert c.post("/auth/esqueci", headers=H, json={"documento": doc}).status_code == 429
    assert c.post("/auth/redefinir", headers=H, json={"token": token, "senha": "Nova2026x",
                                                      "confirmacao": "Nova2026x"}).status_code == 200
    assert c.post("/auth/entrar", headers=H, json={"documento": doc, "senha": "Nova2026x"}).status_code == 200
    assert c.post("/api/simulacao/restaurar", headers=H).status_code == 403          # visualizador
    uid = auth.buscar_por_documento(doc)["id"]
    auth.alterar_usuario(uid, cargo="analista", por="teste")
    assert c.post("/api/transacoes", headers=H, json={"de": "C001", "para": "C030", "valor": "1000",
                                                      "data": "2026-09-15", "hora": "10:30"}).status_code == 201
    assert c.post("/api/simulacao/restaurar", headers=H).status_code == 200
    eventos = {e["evento"] for e in auth.listar_auditoria()}
    assert {"cadastro", "login_falhou", "recuperacao_solicitada", "senha_redefinida", "login"} <= eventos
    print("TESTES OK: MySQL — migração, dados idênticos ao CSV, login, cadastro, recuperação, cargos e auditoria.")
finally:
    conexao = db.conectar_mysql(com_banco=False)
    with conexao.cursor() as cur:
        cur.execute("DROP DATABASE IF EXISTS nexo_teste")
    conexao.close()
    print("Banco temporário 'nexo_teste' removido.")
