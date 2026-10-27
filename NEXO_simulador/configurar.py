"""NEXO — assistente de configuração do banco (Aiven) e do e-mail.

Executar: python configurar.py
Faz as perguntas, cria/atualiza o config.ini, copia o ca.pem para dados/
e testa a conexão. Nenhum arquivo precisa ser editado à mão.
"""

import configparser
import shutil
from getpass import getpass
from pathlib import Path

PASTA = Path(__file__).resolve().parent
CONFIG = PASTA / "config.ini"
CA_DESTINO = PASTA / "dados" / "ca.pem"


def perguntar(texto, atual=""):
    sufixo = f" [{atual}]" if atual else ""
    resposta = input(f"{texto}{sufixo}: ").strip()
    return resposta or atual


def achar_ca():
    """Procura o ca.pem baixado do Aiven nas pastas mais comuns."""
    pastas = [PASTA, PASTA / "dados", Path.home() / "Downloads", Path.home() / "Transferências",
              Path.home() / "Desktop", Path.home() / "Área de Trabalho"]
    for pasta in pastas:
        if pasta.exists():
            for arquivo in sorted(pasta.glob("ca*.pem"), key=lambda a: a.stat().st_mtime, reverse=True):
                return arquivo
    return None


cfg = configparser.ConfigParser()
if CONFIG.exists():
    cfg.read(CONFIG, encoding="utf-8")
for secao in ("app", "mysql", "smtp"):
    if not cfg.has_section(secao):
        cfg.add_section(secao)
cfg["app"].setdefault("url_base", "http://127.0.0.1:5000")

print("=== NEXO — configuração ===")
print("Aperte Enter para manter o valor mostrado entre [colchetes].\n")

# ---------------------------------------------------------------- MySQL / Aiven
if perguntar("Configurar o banco MySQL do Aiven? (s/n)", "s").lower().startswith("s"):
    m = cfg["mysql"]
    print("\nNo console do Aiven: seu serviço MySQL → Overview → Connection information")
    m["host"] = perguntar("Host (ex.: mysql-nexo-xxxx.l.aivencloud.com)", m.get("host", ""))
    m["porta"] = perguntar("Port (número, NÃO é 3306)", m.get("porta", ""))
    m["usuario"] = perguntar("User", m.get("usuario", "avnadmin"))
    senha = getpass("Password (não aparece enquanto digita; Enter mantém a atual): ")
    if senha:
        m["senha"] = senha
    m["banco"] = perguntar("Nome do banco a criar", m.get("banco", "nexo"))

    ca = achar_ca()
    if ca and ca.resolve() != CA_DESTINO.resolve():
        if perguntar(f"Encontrei o certificado {ca}. Usar este? (s/n)", "s").lower().startswith("s"):
            CA_DESTINO.parent.mkdir(exist_ok=True)
            shutil.copy(ca, CA_DESTINO)
    while not CA_DESTINO.exists():
        caminho = perguntar("Caminho do 'CA certificate' baixado do Aiven (arraste o arquivo para esta janela)")
        caminho = Path(caminho.strip('"').strip("'"))
        if caminho.is_file():
            shutil.copy(caminho, CA_DESTINO)
        else:
            print("  Arquivo não encontrado. No Aiven: Overview → CA certificate → Download.")
    m["ssl_ca"] = "dados/ca.pem"
    print(f"  Certificado salvo em {CA_DESTINO}")

# ---------------------------------------------------------------- e-mail
if perguntar("\nConfigurar o e-mail de recuperação de senha agora? (s/n)", "n").lower().startswith("s"):
    s = cfg["smtp"]
    print("Para Gmail: use uma 'senha de app' (https://myaccount.google.com/apppasswords)")
    s["host"] = perguntar("Servidor SMTP", s.get("host", "smtp.gmail.com"))
    s["porta"] = perguntar("Porta", s.get("porta", "587"))
    s["seguranca"] = perguntar("Segurança (starttls/ssl/nenhuma)", s.get("seguranca", "starttls"))
    s["usuario"] = perguntar("E-mail remetente", s.get("usuario", ""))
    senha = getpass("Senha de app do e-mail (não aparece; Enter mantém): ")
    if senha:
        s["senha"] = senha
    s["remetente"] = f"NEXO <{s['usuario']}>"

with CONFIG.open("w", encoding="utf-8") as arquivo:
    arquivo.write("; Gerado por configurar.py. NÃO envie este arquivo para o GitHub (contém senhas).\n")
    cfg.write(arquivo)
print(f"\nconfig.ini salvo em {CONFIG}")

# ---------------------------------------------------------------- teste
if cfg["mysql"].get("host"):
    print("\nTestando a conexão com o Aiven...")
    try:
        import db
        conexao = db.conectar_mysql(com_banco=False)
        with conexao.cursor() as cur:
            cur.execute("SELECT VERSION() AS v")
            versao = cur.fetchone()["v"]
        conexao.close()
        print(f"  Conectado! MySQL {versao}")
        if perguntar("Criar o banco e exportar as 40 contas / 160 transações agora? (s/n)", "s").lower().startswith("s"):
            import subprocess
            import sys
            subprocess.run([sys.executable, str(PASTA / "migrar_mysql.py")], check=False)
    except Exception as erro:  # noqa: BLE001 — mostrar qualquer falha ao usuário
        print(f"  [ERRO] {erro}")
        print("  Rode 'python configurar.py' de novo e confira os dados no console do Aiven.")
