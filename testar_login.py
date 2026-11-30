"""Testes do login, cadastro, recuperação de senha e permissões.

Executar: python testar_login.py
Usa um banco temporário (não toca em dados/nexo.db) e captura o e-mail
em vez de enviá-lo pelo SMTP.
"""
import re
import io
import tempfile
from pathlib import Path
from unittest.mock import patch

import os
os.environ['NEXO_BANCO'] = 'local'   # testes usam CSV + SQLite temporário
import db

db.SQLITE = Path(tempfile.mkdtemp()) / "teste.db"
import auth
import app as servidor  # noqa: E402  (importa depois de trocar o banco)
from app.server import BASE_CONTAS, BASE_TRANSACOES, google_oidc  # noqa: E402
import app.server as server_mod  # noqa: E402
import envio_email      # noqa: E402
from banco import backup as modulo_backup  # noqa: E402

auth.iniciar_banco()
H = {"X-Requested-With": "NEXO"}
enviados = []
envio_email.enviar = lambda destino, assunto, texto, html=None: enviados.append((destino, texto))


def gerar_cpf(base):
    d = [int(x) for x in base]
    for _ in range(2):
        r = sum(v * p for v, p in zip(d, range(len(d) + 1, 1, -1))) % 11
        d.append(0 if r < 2 else 11 - r)
    return "".join(map(str, d))


CPF_ADMIN, CPF_ANA, CPF_VIS = gerar_cpf("529982247"), gerar_cpf("111444777"), gerar_cpf("123456789")
CNPJ = "11222333000181"

# ---- validação de documentos
assert auth.cpf_valido("52998224725") and not auth.cpf_valido("52998224724")
assert auth.cnpj_valido(CNPJ) and not auth.cnpj_valido("11222333000180")
assert not auth.cpf_valido("11111111111")

admin = auth.cadastrar(CPF_ADMIN, "Admin Teste", "admin@nexo.test", "Senha123", "Senha123", cargo="administrador")


def cliente():
    return servidor.app.test_client()

# ---- configuração de produção: segredo estável e URL pública dos e-mails
with patch.object(server_mod, "carregar_configuracao", return_value={"NEXO_SECRET_KEY": "s" * 48}):
    assert server_mod.chave_secreta() == "s" * 48
with patch.object(server_mod, "carregar_configuracao", return_value={"NEXO_URL_BASE": "https://nexo.example/"}):
    with server_mod.app.test_request_context("/", base_url="http://interno.local"):
        assert server_mod.url_base() == "https://nexo.example"


# ---- página protegida sem login → redireciona para /login
c = cliente()
assert c.get("/health").get_json() == {"status": "ok", "servico": "nexo"}
assert c.get("/").status_code == 200  # página pública
assert c.get("/app").status_code == 302 and "/login" in c.get("/app").headers["Location"]
assert c.get("/cadastro").status_code == 200
assert c.get("/api/resultados").status_code == 401
with patch.object(google_oidc, "configuracao", side_effect=google_oidc.GoogleOIDCError("sem credenciais")):
    assert c.get("/auth/google").status_code == 503
assert c.post("/auth/google/concluir", headers=H, json={}).status_code == 400

# ---- sem cabeçalho anti-CSRF o POST é recusado
assert c.post("/auth/verificar", json={"documento": CPF_ANA}).status_code == 400

# ---- 1. CPF/CNPJ inválido e não cadastrado
assert c.post("/auth/verificar", json={"documento": "123"}, headers=H).status_code == 400
r = c.post("/auth/verificar", json={"documento": CNPJ}, headers=H).get_json()
assert r == {"cadastrado": False, "tipo": "CNPJ", "documento": "11.222.333/0001-81", "email_confirmado": None}

# ---- 2. cadastro (sempre Visualizador) com validações
ruim = c.post("/auth/cadastrar", headers=H, json={"documento": CNPJ, "nome": "Empresa X", "email": "x@x.com",
                                                  "senha": "curta", "confirmacao": "curta"})
assert ruim.status_code == 400 and "8 caracteres" in ruim.get_json()["erro"]
r = c.post("/auth/cadastrar", headers=H, json={"documento": "11.222.333/0001-81", "nome": "Empresa X Ltda",
                                               "email": "contato@empresa.test", "senha": "Empresa2026",
                                               "confirmacao": "Empresa2026", "cargo": "administrador"})
assert r.status_code == 201 and r.get_json()["confirmacao_pendente"] is True
assert c.get("/").status_code == 200
assert c.get("/app").status_code == 302
verificacao_pendente = c.post("/auth/verificar", headers=H, json={"documento": CNPJ}).get_json()
assert verificacao_pendente["email_confirmado"] is False
assert c.get("/confirmar").status_code == 200
assert c.post("/auth/reenviar-confirmacao", headers=H, json={"documento": CNPJ}).status_code == 429
assert c.post("/auth/entrar", headers=H, json={"documento": CNPJ, "senha": "Empresa2026"}).status_code == 401
token_confirmacao = re.search(r"/confirmar\?token=([\w-]+)", enviados[-1][1]).group(1)
confirmado = c.post("/auth/confirmar", headers=H, json={"token": token_confirmacao})
assert confirmado.status_code == 200 and confirmado.get_json()["usuario"]["email_confirmado"] is True
assert c.post("/auth/confirmar", headers=H, json={"token": token_confirmacao}).status_code == 400
assert c.get("/app").status_code == 200
dup = c.post("/auth/cadastrar", headers=H, json={"documento": CNPJ, "nome": "Outra", "email": "o@o.com",
                                                 "senha": "Senha123", "confirmacao": "Senha123"})
assert dup.status_code == 400 and "Já existe" in dup.get_json()["erro"]

# ---- 3. permissões do Visualizador
assert c.get("/api/resultados").status_code == 200
assert c.get("/api/risco").status_code == 200
assert c.get("/api/casos").status_code == 200
assert c.get("/api/casos/C001").status_code == 200
assert c.post("/api/casos/C001", headers=H, json={"situacao":"em_verificacao","comentario":"Teste de permissão"}).status_code == 403
assert c.post("/api/casos/C001", headers=H, json={"situacao":"em_verificacao","comentario":"Teste de permissão"}).status_code == 403
assert c.get("/api/exportar").status_code == 403
assert c.post("/api/transacoes", headers=H, json={}).status_code == 403
assert c.get("/api/usuarios").status_code == 403
assert c.get("/api/convites").status_code == 403
assert c.get("/api/backups").status_code == 403
assert c.post("/auth/sair", headers=H).status_code == 200
assert c.get("/api/resultados").status_code == 401

# ---- 4. login: senha errada, bloqueio após 5 tentativas
auth.cadastrar(CPF_VIS, "Visu Bloqueio", "vis@nexo.test", "Senha123", "Senha123")
mensagem_credencial = "E-mail, CPF/CNPJ ou senha inválidos."
for _ in range(5):
    r = c.post("/auth/entrar", headers=H, json={"documento": CPF_VIS, "senha": "errada1"})
    assert r.status_code == 401 and r.get_json()["erro"] == mensagem_credencial
linha_bloqueada = auth.buscar_por_documento(CPF_VIS)
assert linha_bloqueada["bloqueado_ate"] is not None
r = c.post("/auth/entrar", headers=H, json={"documento": CPF_VIS, "senha": "Senha123"})
assert r.status_code == 401 and r.get_json()["erro"] == mensagem_credencial

# ---- 5. esqueci minha senha → e-mail → redefinir (também desbloqueia)
r = c.post("/auth/esqueci", headers=H, json={"documento": CPF_VIS})
assert r.status_code == 200 and r.get_json()["email"] == "vi*@nexo.test"
destino, texto = enviados[-1]
token = re.search(r"token=([\w-]+)", texto).group(1)
assert destino == "vis@nexo.test"
assert c.post("/auth/esqueci", headers=H, json={"documento": CPF_VIS}).status_code == 429  # 1 por minuto
assert c.get(f"/auth/token?token={token}").get_json()["nome"] == "Visu Bloqueio"
assert c.post("/auth/redefinir", headers=H, json={"token": token, "senha": "NovaSenha9",
                                                  "confirmacao": "Outra999"}).status_code == 400
assert c.post("/auth/redefinir", headers=H, json={"token": token, "senha": "NovaSenha9",
                                                  "confirmacao": "NovaSenha9"}).status_code == 200
assert c.post("/auth/redefinir", headers=H, json={"token": token, "senha": "NovaSenha9",
                                                  "confirmacao": "NovaSenha9"}).status_code == 400  # uso único
assert c.post("/auth/entrar", headers=H, json={"documento": CPF_VIS, "senha": "NovaSenha9"}).status_code == 200
c.post("/auth/sair", headers=H)
assert c.post("/auth/entrar", headers=H, json={"login":"vis@nexo.test","senha":"NovaSenha9"}).status_code == 200
assert c.post("/auth/sair", headers=H).status_code == 200
assert c.post("/auth/esqueci", headers=H, json={"documento": CNPJ[:-2] + "00"}).status_code == 400
c.post("/auth/sair", headers=H)

# ---- 6. administrador: promove a Analista, que passa a simular; desativa e o acesso cai na hora
adm = cliente()
assert adm.post("/auth/entrar", headers=H, json={"documento": CPF_ADMIN, "senha": "Senha123"}).status_code == 200
assert adm.get("/api/importacao/modelo").status_code == 200
matrizes = adm.get("/api/matrizes")
assert matrizes.status_code == 200 and "L_simetrica" in matrizes.get_json()["matrizes"]
contas_api = adm.get("/api/contas?pagina=1&limite=5")
assert contas_api.status_code == 200 and len(contas_api.get_json()["contas"]) == 5
assert contas_api.get_json()["paginacao"]["total"] == 40
detalhe_conta = adm.get("/api/contas/C001")
assert detalhe_conta.status_code == 200 and detalhe_conta.get_json()["conta"]["id"] == "C001"
transacoes_api = adm.get("/api/transacoes?pagina=1&limite=10")
assert transacoes_api.status_code == 200 and len(transacoes_api.get_json()["transacoes"]) == 10
recorte = adm.get("/api/transacoes?inicio=2026-11-01&fim=2026-11-30&min=0")
assert recorte.status_code == 200
risco_recortado = adm.get("/api/risco?inicio=2026-11-01&fim=2026-11-30")
assert risco_recortado.status_code == 200 and "contas" in risco_recortado.get_json()
assert adm.get("/api/resultados?inicio=2026-11-01&fim=2026-11-30").status_code == 200
data_disponivel = str(BASE_TRANSACOES[0]["data"])[:10]
resultado_data = adm.get(f"/api/resultados?inicio={data_disponivel}&fim={data_disponivel}")
assert resultado_data.status_code == 200
resultado_data_json = resultado_data.get_json()
assert resultado_data_json["simulacao"]["periodo_disponivel"]["inicio"] <= data_disponivel
assert resultado_data_json["simulacao"]["periodo_disponivel"]["fim"] >= data_disponivel
assert all(t["data"] == data_disponivel for t in resultado_data_json["transacoes"])
assert adm.get("/api/transacoes?inicio=2026-12-31&fim=2026-01-01").status_code == 400
origem = BASE_CONTAS[0]["id_conta"]
destino = BASE_CONTAS[1]["id_conta"]
validacao = adm.post("/api/transacoes/validar", headers=H, json={
    "de": origem, "para": destino, "valor": "25,50",
    "data": "2026-11-02", "hora": "10:30", "tipo": "PIX"
})
assert validacao.status_code == 200 and validacao.get_json()["valida"] is True
validacao_repetida = adm.post("/api/transacoes/validar", headers=H, json={
    "de": origem, "para": destino, "valor": "25.50",
    "data": "2026-11-02", "hora": "10:30", "tipo": "PIX",
    "repetir": {"vezes": 3, "a_cada_dias": 2}
})
assert validacao_repetida.status_code == 200
assert len(validacao_repetida.get_json()["previsoes"]) == 3
repetidas = adm.post("/api/transacoes", headers=H, json={
    "de": origem, "para": destino, "valor": "25.50",
    "data": "2026-11-02", "hora": "10:30", "tipo": "PIX",
    "repetir": {"vezes": 3, "a_cada_dias": 2}
})
assert repetidas.status_code == 201 and repetidas.get_json()["quantidade"] == 3
for tx in repetidas.get_json()["transacoes"]:
    assert adm.delete("/api/transacoes/" + tx["id_transacao"], headers=H).status_code == 200
cenario_salvo = adm.post("/api/cenarios", headers=H, json={"nome":"Teste de comparação"})
assert cenario_salvo.status_code == 201
cenario_id = cenario_salvo.get_json()["id"]
assert adm.get(f"/api/comparar?a=cenario:{cenario_id}&b=cenario:{cenario_id}:base").status_code == 200
assert adm.get("/api/comparar?a=recorte:2026-08-01:2026-09-15&b=rascunho").status_code == 200
csv_importacao = ("id_transacao,conta_origem,conta_destino,valor,data,hora,tipo_transacao\n"
                  "I001,origem,destino,250.00,2026-11-02,10:30,PIX\n").encode()
upload = adm.post("/api/importacao/previa", headers=H,
                  data={"arquivo": (io.BytesIO(csv_importacao), "transacoes.csv"), "mascarar": "true"},
                  content_type="multipart/form-data")
assert upload.status_code == 200 and upload.get_json()["mascarado"]
previa = upload.get_json()
confirmacao = adm.post("/api/importacao/confirmar", headers=H, json={
    "aceite": True, "nome_arquivo": "transacoes.csv",
    "contas": previa["contas"], "transacoes": previa["transacoes"]
})
assert confirmacao.status_code == 200 and confirmacao.get_json()["transacoes"] == 1
assert adm.get("/api/base").get_json()["importada"] is True
demo = adm.post("/api/base/demonstracao", headers=H)
assert demo.status_code == 200 and demo.get_json()["contas"] == 40 and demo.get_json()["transacoes"] == 160
ana = auth.cadastrar(CPF_ANA, "Ana Analista", "ana@nexo.test", "Senha123", "Senha123")
u = cliente()
u.post("/auth/entrar", headers=H, json={"documento": CPF_ANA, "senha": "Senha123"})
assert u.post("/api/simulacao/restaurar", headers=H).status_code == 403
assert adm.patch(f"/api/usuarios/{ana['id']}", headers=H, json={"cargo": "analista"}).status_code == 200
assert u.post("/api/simulacao/restaurar", headers=H).status_code == 200      # vale sem novo login
assert u.get("/api/importacao/modelo").status_code == 403
assert u.get("/api/auditoria").status_code == 403
assert adm.patch(f"/api/usuarios/{ana['id']}", headers=H, json={"cargo": "auditor"}).status_code == 200
assert u.get("/api/auditoria").status_code == 200 and u.get("/api/exportar").status_code == 200
assert u.post("/api/simulacao/restaurar", headers=H).status_code == 403
assert adm.patch(f"/api/usuarios/{ana['id']}", headers=H, json={"ativo": False}).status_code == 200
assert u.get("/api/resultados").status_code == 401
assert adm.patch(f"/api/usuarios/{admin['id']}", headers=H, json={"cargo": "analista"}).status_code == 400
assert adm.get("/api/usuarios").status_code == 200
# ---- backup local protegido por permissão administrativa
pasta_backup_teste = Path(tempfile.mkdtemp()) / "backups"
modulo_backup.PASTA_BACKUPS = pasta_backup_teste
assert c.get("/api/backups").status_code == 401
criado_backup = adm.post("/api/backups", headers=H, json={})
assert criado_backup.status_code == 201
nome_backup = criado_backup.get_json()["nome"]
assert nome_backup.endswith(".db")
assert adm.get("/api/backups").get_json()["backups"][0]["nome"] == nome_backup
download_backup = adm.get(f"/api/backups/{nome_backup}")
assert download_backup.status_code == 200 and len(download_backup.data) > 100
assert adm.get("/api/backups/nome-invalido.db").status_code == 400

# ---- 8. convites administrativos: envio, cargo atribuído, uso único e revogação
convite = adm.post("/api/convites", headers=H, json={
    "email": "convidado@nexo.test", "cargo": "auditor"
})
assert convite.status_code == 201
texto_convite = enviados[-1][1]
codigo_convite = re.search(r"código de acesso é: (\d{8})", texto_convite).group(1)
consulta_convite = adm.get(f"/auth/convite?email=convidado@nexo.test&codigo={codigo_convite}")
assert consulta_convite.status_code == 200 and consulta_convite.get_json()["cargo"] == "auditor"
convidado_client = cliente()
assert convidado_client.post("/auth/convite/aceitar", headers=H, json={
    "codigo": codigo_convite, "email": "email-errado@nexo.test",
    "documento": gerar_cpf("987654321"), "nome": "Tentativa Inválida",
    "senha": "Auditor123", "confirmacao": "Auditor123"
}).status_code == 400
aceite = convidado_client.post("/auth/convite/aceitar", headers=H, json={
    "codigo": codigo_convite, "email": "convidado@nexo.test",
    "documento": gerar_cpf("987654321"), "nome": "Convidado Auditor",
    "senha": "Auditor123", "confirmacao": "Auditor123"
})
assert aceite.status_code == 201 and aceite.get_json()["usuario"]["cargo"] == "auditor"
assert adm.post("/auth/convite/aceitar", headers=H, json={
    "codigo": codigo_convite, "email": "convidado@nexo.test",
    "documento": gerar_cpf("123123123"), "nome": "Outro Convidado",
    "senha": "Auditor123", "confirmacao": "Auditor123"
}).status_code == 400
pendente = adm.post("/api/convites", headers=H, json={
    "email": "revogar@nexo.test", "cargo": "visualizador"
})
assert pendente.status_code == 201
lista_convites = adm.get("/api/convites").get_json()["convites"]
id_pendente = next(x["id"] for x in lista_convites if x["email"] == "revogar@nexo.test")
assert adm.delete(f"/api/convites/{id_pendente}", headers=H).status_code == 200
assert adm.get("/api/convites").status_code == 200

eventos = {e["evento"] for e in adm.get("/api/auditoria").get_json()["eventos"]}
assert {"login", "login_falhou", "cadastro_pendente_confirmacao", "email_confirmado", "recuperacao_solicitada", "senha_redefinida",
        "usuario_alterado", "acesso_negado"} <= eventos

# ---- senha nunca fica em texto puro no banco
with auth.conectar() as con:
    assert all(not l["senha_hash"].startswith("Senha") for l in con.execute("SELECT senha_hash FROM usuarios").fetchall())

# ---- 7. versão de sessão: encerrar sessões antigas e trocar senha com segurança
adm2 = cliente()
assert adm2.post("/auth/entrar", headers=H, json={"documento": CPF_ADMIN, "senha": "Senha123"}).status_code == 200
assert adm.post("/auth/encerrar-sessoes", headers=H).status_code == 200
assert adm.get("/api/resultados").status_code == 200  # sessão atual permanece válida
assert adm2.get("/api/resultados").status_code == 401  # sessão paralela foi invalidada
assert adm2.post("/auth/entrar", headers=H, json={"documento": CPF_ADMIN, "senha": "Senha123"}).status_code == 200
troca = adm.post("/auth/alterar-senha", headers=H, json={
    "senha_atual": "Senha123", "nova_senha": "NovaSenha10", "confirmacao": "NovaSenha10"
})
assert troca.status_code == 200
assert adm.get("/api/resultados").status_code == 200
assert adm2.get("/api/resultados").status_code == 401
assert adm2.post("/auth/entrar", headers=H, json={"documento": CPF_ADMIN, "senha": "Senha123"}).status_code == 401

# ---- 9. reivindicação segura do administrador proprietário, mesmo com outro admin ativo
bootstrap_user = auth.cadastrar(gerar_cpf("987654320"), "Responsável NEXO", "bootstrap@nexo.test",
                               "Bootstrap123", "Bootstrap123", email_confirmado=True)
bootstrap_client = cliente()
assert bootstrap_client.post("/auth/entrar", headers=H, json={
    "documento": bootstrap_user["documento"], "senha": "Bootstrap123"
}).status_code == 200
with patch.dict(os.environ, {
    "NEXO_ADMIN_EMAIL": "bootstrap@nexo.test",
    "SMTP_HOST": "smtp.nexo.test", "SMTP_PORT": "587",
    "SMTP_USER": "bootstrap@nexo.test", "SMTP_PASSWORD": "senha-app-teste"
}):
    estado_bootstrap = bootstrap_client.get("/auth/estado-administracao").get_json()
    assert estado_bootstrap["bootstrap_disponivel"] and estado_bootstrap["email_configurado"]
    assert estado_bootstrap["email_compativel"] and estado_bootstrap["smtp_configurado"]
    assert estado_bootstrap["administrador_ativo"] is True  # outro administrador já existe
    envio_codigo = bootstrap_client.post("/auth/solicitar-codigo-primeiro-administrador", headers=H, json={})
    assert envio_codigo.status_code == 200
    codigo_admin = re.search(r"código de segurança é: (\d{8})", enviados[-1][1]).group(1)
    codigo_errado = "00000000" if codigo_admin != "00000000" else "00000001"
    assert bootstrap_client.post("/auth/ativar-primeiro-administrador", headers=H,
                                 json={"codigo": codigo_errado}).status_code == 403
    ativacao = bootstrap_client.post("/auth/ativar-primeiro-administrador", headers=H,
                                     json={"codigo": codigo_admin})
    assert ativacao.status_code == 200 and ativacao.get_json()["usuario"]["cargo"] == "administrador"
    estado_final = bootstrap_client.get("/auth/estado-administracao").get_json()
    assert estado_final["bootstrap_disponivel"] is False
    assert estado_final["administrador_atual"] is True
    assert auth.buscar_por_id(admin["id"])["cargo"] == "administrador"  # admin anterior preservado

print("TESTES OK: login, recuperação, permissões, auditoria, filtros de data e reivindicação segura do administrador proprietário.")
