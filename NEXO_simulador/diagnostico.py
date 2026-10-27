"""NEXO — diagnóstico do ambiente.

Executar: python diagnostico.py
Confere Python, bibliotecas, arquivos, base de dados, banco de usuários,
config.ini e porta. Com --rapido mostra só avisos e erros.
"""

import importlib
from importlib.metadata import PackageNotFoundError, version
import socket
import sys
from pathlib import Path

PASTA = Path(__file__).resolve().parent
RAPIDO = "--rapido" in sys.argv
erros, avisos = [], []


def ok(msg):
    if not RAPIDO:
        print(f"  [OK]    {msg}")


def aviso(msg, como):
    avisos.append(msg)
    print(f"  [AVISO] {msg}\n          → {como}")


def erro(msg, como):
    erros.append(msg)
    print(f"  [ERRO]  {msg}\n          → {como}")


if not RAPIDO:
    print("NEXO — diagnóstico do ambiente\n")

# 1. Python
v = sys.version_info
if v < (3, 10):
    erro(f"Python {v.major}.{v.minor} é antigo demais (networkx/numpy exigem 3.10+).",
         "Instale o Python 3.10 ou mais novo: https://www.python.org/downloads/")
else:
    ok(f"Python {v.major}.{v.minor}.{v.micro} em {sys.executable}")
if sys.prefix == sys.base_prefix:
    aviso("Não está rodando dentro do ambiente virtual .venv.",
          "Use iniciar.bat / iniciar.sh, ou ative o .venv antes de rodar.")

# 2. Bibliotecas
faltando = []
for nome in ("networkx", "numpy", "flask", "werkzeug", "openpyxl", "pymysql"):
    try:
        importlib.import_module(nome)
        ok(f"{nome} {version('PyMySQL' if nome == 'pymysql' else nome)}")
    except (ImportError, PackageNotFoundError):
        faltando.append(nome)
if faltando:
    erro(f"Bibliotecas não instaladas: {', '.join(faltando)}.",
         "python -m pip install -r requirements.txt  (dentro do .venv)")

# 3. Arquivos do projeto (zip extraído por completo?)
necessarios = ["app.py", "main.py", "auth.py", "envio_email.py", "requirements.txt",
               "templates/index.html", "templates/login.html",
               "static/app.js", "static/style.css", "static/login.js", "static/login.css",
               "dados/contas.csv", "dados/transacoes.csv"]
ausentes = [a for a in necessarios if not (PASTA / a).exists()]
if ausentes:
    erro(f"Arquivos ausentes: {', '.join(ausentes)}.",
         "Extraia o .zip inteiro (não rode de dentro do zip) ou baixe de novo do repositório.")
else:
    ok("Todos os arquivos do projeto presentes")

# 4. Base de dados (40 contas / 160 transações)
if not faltando and not any(a.startswith("dados/") for a in ausentes):
    try:
        import main
        contas, transacoes = main.carregar_dados()
        if (len(contas), len(transacoes)) != (40, 160):
            aviso(f"Base com {len(contas)} contas e {len(transacoes)} transações (esperado 40/160).",
                  "Regenere os CSVs: python exportar_excel.py")
        else:
            ok("Base de dados: 40 contas, 160 transações")
    except Exception as e:  # noqa: BLE001 — qualquer falha aqui é útil de mostrar
        erro(f"Erro ao ler a base de dados: {e}",
             "Os CSVs podem ter sido abertos e salvos no Excel com outro formato. Rode: python exportar_excel.py")

# 5. Permissão de escrita (banco de usuários e chave de sessão ficam em dados/)
teste = PASTA / "dados" / ".teste_escrita"
try:
    teste.write_text("ok")
    teste.unlink()
    ok("Permissão de escrita na pasta dados/")
except OSError:
    erro("Sem permissão para gravar na pasta dados/.",
         "Mova o projeto para uma pasta sua (ex.: Documentos) fora de pastas protegidas/sincronizadas.")

# 6. Banco de usuários e administrador
if not faltando:
    try:
        import auth
        auth.iniciar_banco()
        if auth.contar_administradores_ativos() == 0:
            aviso("Nenhum administrador neste computador (o banco de usuários é local).",
                  "python criar_admin.py  — usuários criados em outro PC não vêm junto.")
        else:
            ok(f"Banco de usuários: {len(auth.listar_usuarios())} usuário(s), administrador presente")
    except Exception as e:  # noqa: BLE001
        erro(f"Erro no banco de usuários (dados/nexo.db): {e}",
             "Se o arquivo veio de outro computador e está corrompido, apague dados/nexo.db e rode criar_admin.py.")

# 6b. MySQL (Aiven)
if not faltando:
    try:
        import db
        if db.usando_mysql():
            cfg = db.config_mysql()
            conexao = db.conectar_mysql()
            with conexao.cursor() as cur:
                cur.execute("SHOW SESSION STATUS LIKE 'Ssl_cipher'")
                cifra = (cur.fetchone() or {}).get("Value")
                cur.execute("SELECT (SELECT COUNT(*) FROM contas) AS c, (SELECT COUNT(*) FROM transacoes) AS t")
                n = cur.fetchone()
            conexao.close()
            if not cifra:
                aviso("Conexão com o MySQL sem SSL.", "Preencha ssl_ca = dados/ca.pem (CA certificate do Aiven).")
            ok(f"MySQL {cfg['host']}:{cfg['porta']}/{cfg['banco']} · SSL {cifra} · {n['c']} contas, {n['t']} transações")
        else:
            ok("Modo local (CSV + SQLite). Para usar o Aiven, preencha [mysql] no config.ini")
    except db.ErroBanco as e:
        erro(str(e), "Confira host, porta, usuário, senha e ssl_ca no config.ini [mysql].")
    except Exception as e:  # noqa: BLE001
        erro(f"MySQL conectado, mas as tabelas não existem ou falharam: {e}",
             "Crie o banco e exporte os dados: python migrar_mysql.py")

# 7. config.ini (e-mail)
if not (PASTA / "config.ini").exists():
    aviso("config.ini não existe: o login funciona, mas 'Esqueci minha senha' não envia e-mail.",
          "Copie config.exemplo.ini para config.ini e preencha o [smtp]. Teste: python envio_email.py seu@email.com")
else:
    ok("config.ini encontrado")

# 8. Porta
with socket.socket() as s:
    livre = s.connect_ex(("127.0.0.1", 5000)) != 0
if livre:
    ok("Porta 5000 livre")
else:
    aviso("A porta 5000 já está em uso (outro NEXO aberto, ou o AirPlay no macOS).",
          "O app.py vai usar a próxima porta livre e mostrar o endereço no terminal.")

print()
if erros:
    print(f"{len(erros)} erro(s) impedem o NEXO de rodar. Corrija os itens [ERRO] acima.")
    if RAPIDO:
        input("Pressione Enter para tentar iniciar mesmo assim...")
elif not RAPIDO:
    print("Tudo certo para rodar: python app.py" + (f"  ({len(avisos)} aviso(s))" if avisos else ""))
