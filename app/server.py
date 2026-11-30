"""NEXO — simulador web com login.

Executar: python app.py  →  abrir http://127.0.0.1:5000
Usa as funções do main.py; os CSVs originais nunca são alterados.
Transações simuladas são persistidas separadamente por usuário; a base oficial não é alterada.
Usuários, cargos e recuperação de senha: auth.py (SQLite) + envio_email.py (SMTP).
"""

import json
import hashlib
import math
import os
import secrets
import threading
from datetime import date, datetime, timedelta
from functools import wraps
from pathlib import Path

from flask import (Flask, Response, jsonify, redirect, render_template, request,
                   session, url_for, send_file)

import auth
import envio_email
import db
from banco.migracoes import migrar
from banco import repositorio, backup as modulo_backup
import main
from . import google_oidc
from nucleo.risco import avaliar_risco, validar_parametros, PARAMETROS_PADRAO, PARAMETROS_INFO
from nucleo.comparacao import comparar, compacto
from nucleo.relatorio import relatorio_analise, relatorio_comparacao
from nucleo.bancario import (atribuir_instituicoes, avaliar_transacao,
                             validar_regras, REGRAS_PADRAO)
from nucleo.importacao import prever_importacao, modelo_xlsx, LIMITE_BYTES
from nucleo.configuracao import carregar_configuracao

PASTA = Path(__file__).resolve().parents[1]


def chave_secreta():
    """Usa segredo do ambiente ou persiste uma chave local fora do código."""
    configuracao = carregar_configuracao(PASTA)
    segredo = configuracao.get("NEXO_SECRET_KEY", "").strip()
    if segredo:
        if len(segredo) < 32:
            raise RuntimeError("NEXO_SECRET_KEY precisa ter ao menos 32 caracteres.")
        return segredo
    arquivo = PASTA / "dados" / ".chave_secreta"
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    if not arquivo.exists():
        arquivo.write_text(secrets.token_hex(32), encoding="utf-8")
    return arquivo.read_text().strip()


def url_base():
    cfg = carregar_configuracao(PASTA)
    base = cfg.get("NEXO_URL_BASE") or cfg.get("URL_BASE") or request.host_url
    return base.strip().rstrip("/")


app = Flask(__name__, template_folder=str(PASTA / "templates"), static_folder=str(PASTA / "static"))
cookie_seguro = carregar_configuracao(PASTA).get("NEXO_COOKIE_SECURE", "").strip().lower() in {"1", "true", "yes", "on"}
app.config.update(MAX_CONTENT_LENGTH=LIMITE_BYTES + 65536, SECRET_KEY=chave_secreta(), SESSION_COOKIE_HTTPONLY=True,
                  SESSION_COOKIE_SECURE=cookie_seguro, SESSION_COOKIE_SAMESITE="Lax",
                  PERMANENT_SESSION_LIFETIME=timedelta(hours=8))
trava = threading.Lock()

BASE_IMPORTADA = False
try:
    auth.iniciar_banco()
    migrar()
    BASE_CONTAS, BASE_TRANSACOES = main.carregar_dados()
    base_importada = repositorio.carregar_base_importada()
    if base_importada:
        BASE_CONTAS, BASE_TRANSACOES = main.validar_dados(*base_importada)
        BASE_IMPORTADA = True
except (db.ErroBanco, ValueError, RuntimeError) as erro_inicial:
    raise SystemExit(f"\n[ERRO] Não foi possível carregar a base ({db.descricao()}): {erro_inicial}\n"
                     "Rode: python diagnostico.py") from erro_inicial
def fonte_base_padrao():
    """Identifica a planilha/CSV que alimenta a análise no modo local."""
    if db.usando_mysql():
        return db.descricao()
    if main.PLANILHA_PADRAO.is_file():
        return f"Planilha Excel ({main.PLANILHA_PADRAO.name}) · {db.descricao()}"
    return f"CSVs locais · {db.descricao()}"


FONTE_DADOS = f"Base importada · {db.descricao()}" if BASE_IMPORTADA else fonte_base_padrao()
parametros_risco = validar_parametros(repositorio.carregar_parametros_risco())
regras_bancarias = validar_regras(repositorio.carregar_regras_modalidade())


def linha_csv(t):
    return {"id_transacao": t["id"], "conta_origem": t["de"], "conta_destino": t["para"],
            "valor": f"{t['centavos'] / 100:.2f}", "data": t["data"], "hora": t["hora"],
            "tipo_transacao": t["tipo"]}


def simuladas_usuario():
    """Retorna somente as transações simuladas do usuário autenticado."""
    uid = session.get("uid")
    return repositorio.listar_transacoes_simuladas(uid) if uid else []


def todas_transacoes(simuladas=None):
    """Base original + simulações do usuário atual, revalidadas juntas."""
    linhas = [linha_csv(t) for t in BASE_TRANSACOES] + list(simuladas if simuladas is not None else simuladas_usuario())
    return main.validar_dados(BASE_CONTAS, linhas)


def resultados(dias=0):
    simuladas = simuladas_usuario()
    contas, transacoes = todas_transacoes(simuladas)
    referencia = max(date.fromisoformat(t["data"]) for t in transacoes)
    if dias:
        inicio = referencia - timedelta(days=dias - 1)
        transacoes = [t for t in transacoes if date.fromisoformat(t["data"]) >= inicio]
    assinatura_payload = {
        "base_contas": BASE_CONTAS,
        "transacoes": transacoes,
        "periodo_dias": dias,
        "parametros_risco": parametros_risco,
        "versao_motor": main.VERSAO_MOTOR,
    }
    assinatura = hashlib.sha256(json.dumps(
        assinatura_payload, ensure_ascii=False, sort_keys=True, allow_nan=False
    ).encode("utf-8")).hexdigest()
    dados = repositorio.obter_cache(assinatura)
    if dados is None:
        dados = main.calcular(contas, transacoes)
    ids_simulados = {s["id_transacao"] for s in simuladas}
    for t in dados["transacoes"]:
        t["simulada"] = t["id"] in ids_simulados
    dados["versao_motor"] = main.VERSAO_MOTOR
    dados["simulacao"] = {
        "periodo_dias": dias, "data_referencia": referencia.isoformat(),
        "transacoes_simuladas": len(simuladas),
        "lista_simuladas": [dict(s) for s in simuladas],
        "total_base_original": len(BASE_TRANSACOES),
        "tipos_transacao": sorted({t["tipo"] for t in BASE_TRANSACOES}),
        "pesos": main.PESOS,
        "fonte_dados": FONTE_DADOS, "mysql": db.usando_mysql(),
        "limiares": {"analise": main.LIMIAR_ANALISE, "alta": main.LIMIAR_ALTA},
    }
    repositorio.salvar_cache(assinatura, dados)
    return dados


def dias_param():
    try:
        return max(0, int(request.args.get("dias", 0)))
    except ValueError:
        return 0


def resumo_contas(dados):
    return {c["id"]: {"score": c["score"], "status": c["status"], "ranking": c["ranking"],
                      "com": c["com"], "degree": c["degree"]} for c in dados["contas"]}

def filtros_transacoes(linhas, args):
    """Aplica filtros validados à lista de transações sem alterar a base original."""
    inicio_txt = args.get("inicio") or args.get("start")
    fim_txt = args.get("fim") or args.get("end")
    tipo_txt = args.get("tipos") or args.get("types")
    valor_min_txt = args.get("min") or args.get("valor_min")
    valor_max_txt = args.get("max") or args.get("valor_max")
    try:
        inicio = date.fromisoformat(inicio_txt) if inicio_txt else None
        fim = date.fromisoformat(fim_txt) if fim_txt else None
        dias = max(0, int(args.get("dias", 0) or 0))
        minimo = float(str(valor_min_txt).replace(",", ".")) if valor_min_txt not in (None, "") else None
        maximo = float(str(valor_max_txt).replace(",", ".")) if valor_max_txt not in (None, "") else None
    except (TypeError, ValueError):
        raise ValueError("Filtros inválidos: use datas AAAA-MM-DD e valores numéricos.")
    if inicio and fim and inicio > fim:
        raise ValueError("A data inicial não pode ser posterior à data final.")
    if any(v is not None and not math.isfinite(v) for v in (minimo, maximo)):
        raise ValueError("Os valores mínimo e máximo precisam ser números finitos.")
    if (minimo is not None and minimo < 0) or (maximo is not None and maximo < 0):
        raise ValueError("Os valores mínimo e máximo não podem ser negativos.")
    if minimo is not None and maximo is not None and minimo > maximo:
        raise ValueError("O valor mínimo não pode ser maior que o máximo.")
    tipos = {x.strip().casefold() for x in tipo_txt.split(",") if x.strip()} if tipo_txt else set()
    referencia = max((date.fromisoformat(t["data"]) for t in linhas), default=None)
    if dias and referencia:
        limite_dias = referencia - timedelta(days=dias - 1)
        inicio = max(inicio, limite_dias) if inicio else limite_dias
    resultado = []
    for t in linhas:
        data_tx = date.fromisoformat(t["data"])
        valor = float(t["valor"])
        tipo = str(t.get("tipo", t.get("tipo_transacao", ""))).casefold()
        if inicio and data_tx < inicio: continue
        if fim and data_tx > fim: continue
        if tipos and tipo not in tipos: continue
        if minimo is not None and valor < minimo: continue
        if maximo is not None and valor > maximo: continue
        resultado.append(dict(t))
    return resultado


def resultados_com_filtros(args):
    """Recalcula a análise sobre o recorte selecionado, mantendo todas as contas."""
    simuladas = simuladas_usuario()
    linhas = [linha_csv(t) for t in BASE_TRANSACOES] + simuladas
    filtradas = filtros_transacoes(linhas, args)
    contas, transacoes = main.validar_dados(BASE_CONTAS, filtradas)
    dados = main.calcular(contas, transacoes)
    ids_simulados = {s["id_transacao"] for s in simuladas}
    for t in dados["transacoes"]:
        t["simulada"] = t["id"] in ids_simulados
    dados["filtros"] = {
        "dias": max(0, int(args.get("dias", 0) or 0)),
        "inicio": args.get("inicio") or args.get("start"),
        "fim": args.get("fim") or args.get("end"),
        "tipos": args.get("tipos") or args.get("types"),
        "min": args.get("min") or args.get("valor_min"),
        "max": args.get("max") or args.get("valor_max"),
        "transacoes_encontradas": len(filtradas),
    }
    return dados




# ---------------------------------------------------------------- sessão e permissões

def usuario_atual():
    """Relê usuário e versão da sessão a cada pedido."""
    uid = session.get("uid")
    usuario = auth.publico(auth.buscar_por_id(uid)) if uid else None
    if usuario and not usuario["ativo"]:
        session.clear()
        return None
    if usuario and session.get("versao") != auth.versao_sessao(uid):
        session.clear()
        return None
    return usuario


def exige(permissao):
    def decorador(funcao):
        @wraps(funcao)
        def interna(*args, **kwargs):
            usuario = usuario_atual()
            if usuario is None:
                return jsonify({"erro": "Sessão expirada. Faça login novamente."}), 401
            if not auth.tem_permissao(usuario, permissao):
                auth.registrar("acesso_negado", None, f"{usuario['nome']} → {request.path}", request.remote_addr)
                return jsonify({"erro": f"O cargo {usuario['cargo_nome']} não tem permissão para esta ação."}), 403
            return funcao(*args, **kwargs)
        return interna
    return decorador


@app.errorhandler(413)
def arquivo_grande(_erro):
    return jsonify({"erro": "A requisição excede o limite permitido para upload."}), 413


@app.before_request
def protecao_csrf():
    # Pedidos que alteram dados precisam deste cabeçalho, que só o nosso JavaScript envia.
    if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("X-Requested-With") != "NEXO":
        return jsonify({"erro": "Requisição inválida."}), 400


def iniciar_sessao(usuario):
    session.clear()
    session.permanent = True
    session["uid"] = usuario["id"]
    session["versao"] = auth.versao_sessao(usuario["id"])


def corpo():
    return request.get_json(silent=True) or {}


def erro_auth(erro, status=400):
    return jsonify({"erro": str(erro)}), status


# ---------------------------------------------------------------- páginas

@app.get("/health")
def health():
    """Verificação pública simples para confirmar que o processo web está ativo."""
    return jsonify({"status": "ok", "servico": "nexo"})


@app.get("/")
def index():
    """Página pública de apresentação do NEXO."""
    return render_template("inicio.html")


@app.get("/app")
def aplicacao():
    """Área de análise protegida por autenticação."""
    if usuario_atual() is None:
        return redirect(url_for("pagina_login"))
    return render_template("index.html")


@app.get("/cadastro")
def pagina_cadastro():
    if usuario_atual() is not None:
        return redirect(url_for("aplicacao"))
    try:
        google_disponivel = bool(google_oidc.configuracao(PASTA))
    except google_oidc.GoogleOIDCError:
        google_disponivel = False
    return render_template("login.html", google_disponivel=google_disponivel)


@app.get("/login")
def pagina_login():
    if usuario_atual() is not None:
        return redirect(url_for("aplicacao"))
    try:
        google_disponivel = bool(google_oidc.configuracao(PASTA))
    except google_oidc.GoogleOIDCError:
        google_disponivel = False
    return render_template("login.html", google_disponivel=google_disponivel)


@app.get("/redefinir")
def pagina_redefinir():
    return render_template("login.html")


@app.get("/favicon.ico")
def favicon():
    return "", 204


# ---------------------------------------------------------------- autenticação

@app.post("/auth/verificar")
def auth_verificar():
    dados=corpo()
    identificador=str(dados.get("login") or dados.get("documento") or "").strip()
    if "@" in identificador:
        linha=auth.buscar_por_email(identificador)
        if linha is None:
            return jsonify({"cadastrado":False,"tipo":"E-mail","documento":identificador,
                            "email_confirmado":None})
        if not linha["ativo"]:
            return erro_auth("Usuário desativado. Procure o administrador.",403)
        return jsonify({"cadastrado":True,"tipo":"E-mail",
                        "documento":linha["email"],
                        "email_confirmado":bool(linha["email_confirmado"])})
    try:
        r=auth.existe_cadastro(identificador)
    except auth.ErroAuth as erro:
        return erro_auth(erro)
    if r["cadastrado"] and not r["ativo"]:
        return erro_auth("Usuário desativado. Procure o administrador.",403)
    return jsonify({"cadastrado":r["cadastrado"],"tipo":r["tipo"],
                    "email_confirmado":r["email_confirmado"],
                    "documento":auth.mascarar(r["documento"])})

@app.post("/auth/entrar")
def auth_entrar():
    dados = corpo()
    try:
        usuario = auth.autenticar(dados.get("login") or dados.get("documento"), dados.get("senha"), request.remote_addr)
    except auth.ErroAuth as erro:
        return erro_auth(erro, 401)
    iniciar_sessao(usuario)
    return jsonify({"usuario": usuario})


@app.post("/auth/cadastrar")
def auth_cadastrar():
    d = corpo()
    try:
        usuario = auth.cadastrar(
            d.get("documento"), d.get("nome"), d.get("email"),
            d.get("senha", ""), d.get("confirmacao", ""), email_confirmado=False
        )
        token = auth.criar_token_confirmacao(usuario["id"])
        link = f"{url_base()}/confirmar?token={token}"
        envio_email.enviar_confirmacao(
            usuario["email"], usuario["nome"], link, auth.VALIDADE_CONFIRMACAO_HORAS
        )
    except auth.ErroAuth as erro:
        return erro_auth(erro, 429 if "Aguarde" in str(erro) else 400)
    except envio_email.ErroEmail as erro:
        auth.registrar("email_confirmacao_falhou", usuario["documento"], str(erro), request.remote_addr)
        return erro_auth("Cadastro criado, mas o e-mail não pôde ser enviado. Use a opção de reenviar confirmação.", 503)
    auth.registrar("cadastro_pendente_confirmacao", usuario["documento"], usuario["cargo"], request.remote_addr)
    return jsonify({"confirmacao_pendente": True,
                    "email": auth.mascarar_email(usuario["email"]),
                    "validade_horas": auth.VALIDADE_CONFIRMACAO_HORAS}), 201


@app.post("/auth/reenviar-confirmacao")
def auth_reenviar_confirmacao():
    d = corpo()
    try:
        linha, token = auth.criar_token_confirmacao_documento(d.get("documento"))
        if linha is not None and token:
            link = f"{url_base()}/confirmar?token={token}"
            envio_email.enviar_confirmacao(
                linha["email"], linha["nome"], link, auth.VALIDADE_CONFIRMACAO_HORAS
            )
            auth.registrar("confirmacao_reenviada", linha["documento"], ip=request.remote_addr)
    except auth.ErroAuth as erro:
        return erro_auth(erro, 429 if "Aguarde" in str(erro) else 400)
    except envio_email.ErroEmail as erro:
        auth.registrar("email_confirmacao_falhou", linha["documento"], str(erro), request.remote_addr)
        return erro_auth("Não foi possível enviar o e-mail de confirmação.", 503)
    return jsonify({"ok": True, "mensagem": "Se houver cadastro pendente, um novo link será enviado."})


@app.get("/confirmar")
def pagina_confirmar():
    return render_template("confirmar.html")


@app.post("/auth/confirmar")
def auth_confirmar():
    d = corpo()
    try:
        usuario = auth.confirmar_email(d.get("token"), request.remote_addr)
    except auth.ErroAuth as erro:
        return erro_auth(erro, 400)
    iniciar_sessao(usuario)
    return jsonify({"usuario": usuario})


@app.post("/auth/esqueci")
def auth_esqueci():
    try:
        linha, token = auth.criar_token_recuperacao(corpo().get("documento"))
        if linha is None:
            return erro_auth("E-mail ou CPF/CNPJ não cadastrado, ou usuário desativado.", 404)
        link = f"{url_base()}/redefinir?token={token}"
        envio_email.enviar_recuperacao(linha["email"], linha["nome"], link, auth.VALIDADE_TOKEN_MINUTOS)
    except auth.ErroAuth as erro:
        return erro_auth(erro, 429 if "Aguarde" in str(erro) else 400)
    except envio_email.ErroEmail as erro:
        auth.registrar("email_falhou", linha["documento"], str(erro), request.remote_addr)
        return erro_auth(erro, 503)
    auth.registrar("recuperacao_solicitada", linha["documento"], ip=request.remote_addr)
    return jsonify({"email": auth.mascarar_email(linha["email"]),
                    "validade_minutos": auth.VALIDADE_TOKEN_MINUTOS})


@app.get("/auth/token")
def auth_token():
    try:
        usuario = auth.verificar_token(request.args.get("token"))
    except auth.ErroAuth as erro:
        return erro_auth(erro)
    return jsonify({"nome": usuario["nome"], "documento": usuario["documento"]})


@app.post("/auth/redefinir")
def auth_redefinir():
    d = corpo()
    try:
        auth.redefinir_senha(d.get("token"), d.get("senha", ""), d.get("confirmacao", ""), request.remote_addr)
    except auth.ErroAuth as erro:
        return erro_auth(erro)
    session.clear()
    return jsonify({"ok": True})


@app.post("/auth/alterar-senha")
def auth_alterar_senha():
    usuario = usuario_atual()
    if usuario is None:
        return erro_auth("Sessão expirada. Faça login novamente.", 401)
    d = corpo()
    try:
        atualizado = auth.alterar_senha(
            usuario["id"], d.get("senha_atual", ""), d.get("nova_senha", ""),
            d.get("confirmacao", ""), request.remote_addr
        )
    except auth.ErroAuth as erro:
        return erro_auth(erro)
    session.clear()
    session.permanent = True
    session["uid"] = atualizado["id"]
    session["versao"] = auth.versao_sessao(atualizado["id"])
    return jsonify({"ok": True})


@app.post("/auth/encerrar-sessoes")
def auth_encerrar_sessoes():
    usuario = usuario_atual()
    if usuario is None:
        return erro_auth("Sessão expirada. Faça login novamente.", 401)
    nova_versao = auth.invalidar_sessoes(usuario["id"])
    session["versao"] = nova_versao
    auth.registrar("sessoes_encerradas", usuario["documento"], ip=request.remote_addr)
    return jsonify({"ok": True})


@app.post("/auth/sair")
def auth_sair():
    usuario = usuario_atual()
    if usuario:
        auth.registrar("logout", None, usuario["nome"], request.remote_addr)
    session.clear()
    return jsonify({"ok": True})


@app.get("/auth/eu")
@exige("consultar")
def auth_eu():
    return jsonify({"usuario": usuario_atual(), "cargos": auth.CARGOS,
                    "permissoes": {p: sorted(c) for p, c in auth.PERMISSOES.items()}})


def email_admin_inicial():
    configuracao = carregar_configuracao(PASTA)
    valor = str(configuracao.get("NEXO_ADMIN_EMAIL", "")).strip().lower()
    try:
        return auth.validar_email(valor) if valor else ""
    except auth.ErroAuth:
        return ""


def hash_codigo_admin(codigo):
    return hashlib.sha256((app.config["SECRET_KEY"] + str(codigo or "")).encode("utf-8")).hexdigest()


@app.get("/auth/estado-administracao")
@exige("consultar")
def auth_estado_administracao():
    eu = usuario_atual()
    destino = email_admin_inicial()
    email_correspondente = bool(eu and destino
                                 and eu.get("email", "").casefold() == destino.casefold())
    email_compativel = bool(email_correspondente and eu.get("email_confirmado"))
    cfg = carregar_configuracao(PASTA)
    smtp_configurado = all(str(cfg.get(chave, "")).strip()
                           for chave in ("SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD"))
    administrador_ativo = auth.contar_administradores_ativos() > 0
    # O e-mail proprietário pode reivindicar sua própria conta mesmo se outro
    # administrador já existir. A autorização é confirmada por código enviado
    # exclusivamente ao endereço definido pelo operador em NEXO_ADMIN_EMAIL.
    disponivel = bool(eu and eu.get("cargo") != "administrador" and eu.get("ativo"))
    return jsonify({"administrador_ativo": administrador_ativo, "bootstrap_disponivel": disponivel,
                    "email_configurado": bool(destino), "email_correspondente": email_correspondente,
                    "email_compativel": email_compativel, "smtp_configurado": smtp_configurado,
                    "administrador_atual": bool(eu and eu.get("cargo") == "administrador")})


@app.post("/auth/solicitar-codigo-primeiro-administrador")
@exige("consultar")
def auth_solicitar_codigo_primeiro_administrador():
    eu = usuario_atual()
    if eu is None:
        return erro_auth("Faça login novamente.", 401)
    if eu.get("cargo") == "administrador" and eu.get("ativo"):
        return erro_auth("Esta conta já possui acesso de administrador.", 409)
    destino = email_admin_inicial()
    if not destino:
        return erro_auth("Configure NEXO_ADMIN_EMAIL na Square Cloud para receber o código.", 503)
    if str(eu.get("email", "")).casefold() != destino.casefold() or not eu.get("email_confirmado"):
        return erro_auth("Entre com a conta cujo e-mail é o Gmail administrativo configurado e confirme esse endereço antes de ativar o administrador.", 403)
    agora_ts = int(datetime.now().timestamp())
    ultimo_envio = int(session.get("admin_bootstrap_enviado_em", 0) or 0)
    if agora_ts - ultimo_envio < 60:
        return erro_auth("Aguarde 1 minuto antes de solicitar outro código.", 429)
    codigo = f"{secrets.randbelow(100000000):08d}"
    session["admin_bootstrap_hash"] = hash_codigo_admin(codigo)
    session["admin_bootstrap_expira"] = agora_ts + 600
    session["admin_bootstrap_uid"] = eu["id"]
    session["admin_bootstrap_enviado_em"] = agora_ts
    session["admin_bootstrap_tentativas"] = 0
    try:
        envio_email.enviar_codigo_admin(destino, eu["nome"], codigo, 10)
    except envio_email.ErroEmail as erro:
        for chave in ("admin_bootstrap_hash", "admin_bootstrap_expira", "admin_bootstrap_uid"):
            session.pop(chave, None)
        auth.registrar("admin_bootstrap_email_falhou", eu["documento"], str(erro), request.remote_addr)
        # A mensagem contém somente a resposta técnica do servidor SMTP; nunca
        # inclui nem registra a senha de aplicativo configurada.
        return erro_auth(f"Falha no envio do código por SMTP: {erro}", 503)
    auth.registrar("admin_bootstrap_codigo_enviado", eu["documento"],
                   "Código enviado ao e-mail administrativo configurado", request.remote_addr)
    nome, dominio = destino.split("@", 1)
    return jsonify({"ok": True, "email": nome[:1] + "***@" + dominio, "validade_minutos": 10})


@app.post("/auth/ativar-primeiro-administrador")
@exige("consultar")
def auth_ativar_primeiro_administrador():
    eu = usuario_atual()
    if eu is None:
        return erro_auth("Faça login novamente.", 401)
    codigo = str(corpo().get("codigo") or "").strip()
    if len(codigo) != 8 or not codigo.isdigit():
        return erro_auth("Informe o código de 8 dígitos enviado ao Gmail.", 400)
    if session.get("admin_bootstrap_uid") != eu["id"]:
        return erro_auth("Solicite um novo código de ativação.", 403)
    if int(session.get("admin_bootstrap_expira", 0) or 0) < int(datetime.now().timestamp()):
        return erro_auth("O código expirou. Solicite outro.", 410)
    esperado = str(session.get("admin_bootstrap_hash") or "")
    if not esperado or not secrets.compare_digest(esperado, hash_codigo_admin(codigo)):
        tentativas = int(session.get("admin_bootstrap_tentativas", 0) or 0) + 1
        session["admin_bootstrap_tentativas"] = tentativas
        if tentativas >= 5:
            for chave in ("admin_bootstrap_hash", "admin_bootstrap_expira", "admin_bootstrap_uid", "admin_bootstrap_tentativas"):
                session.pop(chave, None)
        auth.registrar("admin_bootstrap_negado", eu["documento"], "Código inválido", request.remote_addr)
        return erro_auth("Código incorreto. Confira o e-mail e tente novamente.", 403)
    destino = email_admin_inicial()
    if (not destino or str(eu.get("email", "")).casefold() != destino.casefold()
            or not eu.get("email_confirmado")):
        return erro_auth("A conta não corresponde mais ao Gmail administrativo confirmado.", 403)
    if eu.get("cargo") == "administrador" and eu.get("ativo"):
        return erro_auth("Esta conta já possui acesso de administrador.", 409)
    with trava:
        usuario = auth.alterar_usuario(eu["id"], cargo="administrador", ativo=True,
                                       por="ativação do administrador proprietário por código de e-mail")
        auth.registrar("admin_bootstrap_concluido", usuario["documento"],
                       "Conta do proprietário promovida a administrador após validação de código por e-mail", request.remote_addr)
    for chave in ("admin_bootstrap_hash", "admin_bootstrap_expira", "admin_bootstrap_uid", "admin_bootstrap_tentativas"):
        session.pop(chave, None)
    return jsonify({"usuario": usuario, "mensagem": "Perfil de administrador ativado."})


# ---------------------------------------------------------------- administração

@app.get("/api/usuarios")
@exige("gerenciar_usuarios")
def api_usuarios():
    return jsonify({"usuarios": auth.listar_usuarios(), "cargos": auth.CARGOS})


@app.patch("/api/usuarios/<int:uid>")
@exige("gerenciar_usuarios")
def api_alterar_usuario(uid):
    d = corpo()
    eu = usuario_atual()
    if uid == eu["id"] and ("cargo" in d or d.get("ativo") is False):
        return erro_auth("Você não pode alterar o próprio cargo nem se desativar.")
    try:
        usuario = auth.alterar_usuario(uid, d.get("cargo"), d.get("ativo"), por=eu["nome"])
    except auth.ErroAuth as erro:
        return erro_auth(erro)
    return jsonify({"usuario": usuario})


@app.get("/api/auditoria")
@exige("ver_auditoria")
def api_auditoria():
    return jsonify({"eventos": auth.listar_auditoria()})




# ---------------------------------------------------------------- login Google (OpenID Connect + PKCE)

@app.get("/auth/google")
def auth_google():
    try:
        cfg = google_oidc.configuracao(PASTA)
        redirect_uri = cfg["redirect_uri"] or url_for("auth_google_retorno", _external=True)
        state = secrets.token_urlsafe(32)
        nonce = secrets.token_urlsafe(32)
        verifier = secrets.token_urlsafe(48)
        session["google_oauth"] = {
            "state": state, "nonce": nonce, "verifier": verifier,
            "redirect_uri": redirect_uri,
        }
        return redirect(google_oidc.url_autorizacao(
            cfg["client_id"], redirect_uri, state, nonce, verifier
        ))
    except google_oidc.GoogleOIDCError as erro:
        return erro_auth(erro, 503)


@app.get("/auth/google/retorno")
def auth_google_retorno():
    fluxo = session.pop("google_oauth", None)
    if not fluxo or not secrets.compare_digest(
        str(request.args.get("state", "")), str(fluxo.get("state", ""))
    ):
        return erro_auth("Sessão de autenticação Google inválida. Tente novamente.", 400)
    if request.args.get("error"):
        return erro_auth("O acesso pelo Google foi cancelado ou recusado.", 400)
    try:
        cfg = google_oidc.configuracao(PASTA)
        token = google_oidc.trocar_codigo(
            request.args.get("code", ""), fluxo["verifier"], cfg, fluxo["redirect_uri"]
        )
        identidade = google_oidc.validar_id_token(token, cfg["client_id"], fluxo["nonce"])
        with db.conectar() as c:
            vinculada = c.execute(
                "SELECT usuario_id FROM identidades_google WHERE sub = ?",
                (identidade["sub"],)
            ).fetchone()
            if vinculada:
                linha = c.execute("SELECT * FROM usuarios WHERE id = ?",
                                  (vinculada["usuario_id"],)).fetchone()
                if linha is None or not linha["ativo"]:
                    return erro_auth("A conta vinculada está desativada.", 403)
                c.execute("UPDATE identidades_google SET email = ? WHERE sub = ?",
                          (identidade["email"], identidade["sub"]))
                usuario = auth.publico(linha)
            else:
                linha = c.execute("SELECT * FROM usuarios WHERE email = ?",
                                  (identidade["email"],)).fetchone()
                if linha:
                    if not linha["ativo"]:
                        return erro_auth("A conta vinculada está desativada.", 403)
                    c.execute("UPDATE usuarios SET email_confirmado = 1 WHERE id = ?", (linha["id"],))
                    c.execute(
                        "INSERT INTO identidades_google (usuario_id, sub, email, criado_em) VALUES (?, ?, ?, ?)",
                        (linha["id"], identidade["sub"], identidade["email"],
                         datetime.now().replace(microsecond=0).isoformat())
                    )
                    linha = c.execute("SELECT * FROM usuarios WHERE id = ?", (linha["id"],)).fetchone()
                    usuario = auth.publico(linha)
                else:
                    session["google_pendente"] = identidade
                    return redirect(url_for("auth_google_pendente"))
        iniciar_sessao(usuario)
        auth.registrar("login_google", usuario["documento"], ip=request.remote_addr)
        return redirect(url_for("aplicacao"))
    except google_oidc.GoogleOIDCError as erro:
        auth.registrar("login_google_falhou", None, str(erro), request.remote_addr)
        return erro_auth(erro, 400)
    except Exception:
        auth.registrar("login_google_falhou", None, "Falha interna no vínculo Google.", request.remote_addr)
        return erro_auth("Não foi possível concluir o login Google. Tente novamente.", 503)


@app.get("/auth/google/pendente")
def auth_google_pendente():
    identidade = session.get("google_pendente")
    if not identidade:
        return redirect(url_for("pagina_login"))
    return render_template("google_pendente.html", email=identidade["email"], nome=identidade["nome"])


@app.post("/auth/google/concluir")
def auth_google_concluir():
    identidade = session.get("google_pendente")
    if not identidade:
        return erro_auth("Não há um cadastro Google pendente.", 400)
    d = corpo()
    try:
        with db.conectar() as c:
            vinculada = c.execute("SELECT usuario_id FROM identidades_google WHERE sub = ?",
                                  (identidade["sub"],)).fetchone()
            existente = None
            if vinculada:
                linha = c.execute("SELECT * FROM usuarios WHERE id = ?",
                                  (vinculada["usuario_id"],)).fetchone()
                if linha is None or not linha["ativo"]:
                    raise ValueError("A conta vinculada está desativada.")
                usuario = auth.publico(linha)
            else:
                existente = c.execute("SELECT * FROM usuarios WHERE email = ?",
                                      (identidade["email"],)).fetchone()
                if existente and not existente["ativo"]:
                    raise ValueError("Já existe uma conta desativada com este e-mail.")
                usuario = auth.publico(existente) if existente else None

        if not vinculada:
            if usuario is None:
                senha_aleatoria = secrets.token_urlsafe(40)
                usuario = auth.cadastrar(
                    d.get("documento"), d.get("nome") or identidade["nome"],
                    identidade["email"], senha_aleatoria, senha_aleatoria
                )
            with db.conectar() as c:
                c.execute(
                    "INSERT INTO identidades_google (usuario_id, sub, email, criado_em) VALUES (?, ?, ?, ?)",
                    (usuario["id"], identidade["sub"], identidade["email"],
                     datetime.now().replace(microsecond=0).isoformat())
                )
        session.pop("google_pendente", None)
        iniciar_sessao(usuario)
        auth.registrar("cadastro_google", usuario["documento"], ip=request.remote_addr)
        return jsonify({"usuario": usuario}), 201
    except (ValueError, auth.ErroAuth) as erro:
        return erro_auth(erro, 400)
    except db.ErroIntegridade:
        return erro_auth("Esta identidade Google já está vinculada a outra conta.", 409)



# ---------------------------------------------------------------- backups administrativos

@app.get("/api/backups")
@exige("gerenciar_usuarios")
def api_listar_backups():
    return jsonify({"backups": modulo_backup.listar_backups()})


@app.post("/api/backups")
@exige("gerenciar_usuarios")
def api_criar_backup():
    try:
        arquivo = modulo_backup.criar_backup()
    except (db.ErroBanco, OSError) as erro:
        return erro_auth(f"Não foi possível criar o backup: {erro}", 503)
    auth.registrar("backup_criado", None, arquivo.name, request.remote_addr)
    return jsonify({"ok": True, "nome": arquivo.name, "tamanho_bytes": arquivo.stat().st_size}), 201


@app.get("/api/backups/<nome>")
@exige("gerenciar_usuarios")
def api_baixar_backup(nome):
    try:
        arquivo = modulo_backup.obter_backup(nome)
    except ValueError as erro:
        return erro_auth(erro, 400)
    except FileNotFoundError as erro:
        return erro_auth(erro, 404)
    tipo = "application/sql" if arquivo.suffix == ".sql" else "application/octet-stream"
    return send_file(arquivo, mimetype=tipo, as_attachment=True, download_name=arquivo.name)


# ---------------------------------------------------------------- convites de acesso

def _convite_valido(c, token=None, email=None, codigo=None):
    if token:
        token_hash = hashlib.sha256(str(token).encode("utf-8")).hexdigest()
        convite = c.execute("SELECT * FROM convites WHERE token_hash = ? AND usado_em IS NULL",
                            (token_hash,)).fetchone()
    else:
        email_validado = auth.validar_email(email)
        codigo = str(codigo or "").strip()
        if len(codigo) != 8 or not codigo.isdigit():
            raise ValueError("Informe o código de 8 dígitos enviado por e-mail.")
        token_hash = hashlib.sha256((app.config["SECRET_KEY"] + codigo).encode("utf-8")).hexdigest()
        convite = c.execute("SELECT * FROM convites WHERE token_hash = ? AND email = ? AND usado_em IS NULL",
                            (token_hash, email_validado)).fetchone()
    if convite is None:
        raise ValueError("Convite inválido, expirado ou já utilizado.")
    try:
        expira = datetime.fromisoformat(str(convite["expira_em"]))
    except (TypeError, ValueError):
        raise ValueError("A validade deste convite não pôde ser confirmada.")
    if expira <= datetime.now():
        raise ValueError("Este convite expirou. Solicite outro ao administrador.")
    return convite


@app.get("/api/convites")
@exige("gerenciar_usuarios")
def api_listar_convites():
    with db.conectar() as c:
        linhas = c.execute("SELECT id, email, cargo, expira_em, criado_por, criado_em, usado_em "
                           "FROM convites ORDER BY id DESC").fetchall()
    return jsonify({"convites": [dict(x) for x in linhas]})


@app.post("/api/convites")
@exige("gerenciar_usuarios")
def api_criar_convite():
    d = corpo()
    try:
        email = auth.validar_email(d.get("email"))
        cargo = str(d.get("cargo", "visualizador")).strip().lower()
        if cargo not in auth.CARGOS:
            raise ValueError("Cargo inválido para o convite.")
        codigo = f"{secrets.randbelow(100000000):08d}"
        agora = datetime.now().replace(microsecond=0)
        expira = agora + timedelta(days=7)
        token_hash = hashlib.sha256((app.config["SECRET_KEY"] + codigo).encode("utf-8")).hexdigest()
        usuario = usuario_atual()
        with db.conectar() as c:
            if c.execute("SELECT id FROM usuarios WHERE email = ? AND ativo = 1", (email,)).fetchone():
                raise ValueError("Já existe um usuário ativo com este e-mail.")
            if c.execute("SELECT id FROM convites WHERE email = ? AND usado_em IS NULL AND expira_em > ?",
                         (email, agora.isoformat())).fetchone():
                raise ValueError("Já existe um convite pendente para este e-mail.")
            c.execute("INSERT INTO convites (email, cargo, token_hash, expira_em, criado_por, criado_em) "
                      "VALUES (?, ?, ?, ?, ?, ?)",
                      (email, cargo, token_hash, expira.isoformat(), usuario["email"], agora.isoformat()))
        link = f"{url_base()}/convite"
        texto = (f"Você foi convidado para acessar o NEXO — Ponto de Conexão.\n"
                 f"E-mail: {email}\nCargo inicial: {auth.CARGOS[cargo]}\n"
                 f"Seu código de acesso é: {codigo}\n"
                 f"Este código expira em 7 dias e só pode ser utilizado uma vez.\n\n"
                 f"Acesse {link}, informe seu e-mail e o código recebido para concluir o cadastro.\n")
        try:
            envio_email.enviar(email, "NEXO — Convite de acesso", texto)
        except envio_email.ErroEmail:
            with db.conectar() as c:
                c.execute("DELETE FROM convites WHERE token_hash = ?", (token_hash,))
            auth.registrar("convite_email_falhou", None, email, request.remote_addr)
            return erro_auth("Não foi possível enviar o convite. Confira a configuração de e-mail.", 503)
        auth.registrar("convite_criado", None, f"{email} · {cargo}", request.remote_addr)
        return jsonify({"ok": True, "email": email, "cargo": cargo, "expira_em": expira.isoformat()}), 201
    except (ValueError, auth.ErroAuth) as erro:
        return erro_auth(erro)


@app.delete("/api/convites/<int:convite_id>")
@exige("gerenciar_usuarios")
def api_excluir_convite(convite_id):
    with db.conectar() as c:
        cur = c.execute("DELETE FROM convites WHERE id = ? AND usado_em IS NULL", (convite_id,))
    if not cur.rowcount:
        return erro_auth("Convite pendente não encontrado.", 404)
    auth.registrar("convite_revogado", None, str(convite_id), request.remote_addr)
    return jsonify({"revogado": convite_id})


@app.get("/convite")
def pagina_convite():
    return render_template("convite.html")


def limite_tentativas_convite():
    desde = (datetime.now() - timedelta(minutes=15)).isoformat()
    with db.conectar() as c:
        linha = c.execute("SELECT COUNT(*) AS total FROM auditoria WHERE evento = ? AND ip = ? AND data >= ?",
                          ("convite_codigo_negado", request.remote_addr, desde)).fetchone()
    total = linha["total"] if linha is not None else 0
    return int(total or 0) >= 10


@app.get("/auth/convite")
def auth_consultar_convite():
    if limite_tentativas_convite():
        return erro_auth("Muitas tentativas. Aguarde 15 minutos e tente novamente.", 429)
    try:
        with db.conectar() as c:
            convite = _convite_valido(c, request.args.get("token"),
                                      request.args.get("email"), request.args.get("codigo"))
        return jsonify({"email": convite["email"], "cargo": convite["cargo"],
                        "cargo_nome": auth.CARGOS[convite["cargo"]], "expira_em": convite["expira_em"]})
    except (ValueError, KeyError) as erro:
        if request.args.get("codigo"):
            auth.registrar("convite_codigo_negado", None, "Código de convite inválido", request.remote_addr)
        return erro_auth(erro, 400)


@app.post("/auth/convite/aceitar")
def auth_aceitar_convite():
    if limite_tentativas_convite():
        return erro_auth("Muitas tentativas. Aguarde 15 minutos e tente novamente.", 429)
    d = corpo()
    try:
        with db.conectar() as c:
            convite = _convite_valido(c, d.get("token"), d.get("email"), d.get("codigo"))
            email, cargo, convite_id = convite["email"], convite["cargo"], convite["id"]
        if str(d.get("email", "")).strip().casefold() != email.casefold():
            raise ValueError("O e-mail informado não corresponde ao convite.")
        usuario = auth.cadastrar(d.get("documento"), d.get("nome"), email,
                                 d.get("senha", ""), d.get("confirmacao", ""), cargo=cargo)
        with db.conectar() as c:
            atualizado = c.execute("UPDATE convites SET usado_em = ? "
                                   "WHERE id = ? AND usado_em IS NULL",
                                   (datetime.now().replace(microsecond=0).isoformat(), convite_id))
            if not atualizado.rowcount:
                raise ValueError("Este convite já foi utilizado.")
        auth.registrar("convite_aceito", usuario["documento"], cargo, request.remote_addr)
        iniciar_sessao(usuario)
        return jsonify({"usuario": usuario}), 201
    except (ValueError, auth.ErroAuth) as erro:
        if d.get("codigo"):
            auth.registrar("convite_codigo_negado", None, "Código de convite inválido", request.remote_addr)
        return erro_auth(erro)


# ---------------------------------------------------------------- análise

@app.get("/api/resultados")
@exige("consultar")
def api_resultados():
    filtros = any(request.args.get(k) for k in ("inicio", "fim", "start", "end", "tipos", "types", "min", "max", "valor_min", "valor_max"))
    try:
        with trava:
            dados = resultados_com_filtros(request.args) if filtros else resultados(dias_param())
            simuladas = simuladas_usuario()
            if "simulacao" not in dados:
                referencia = max(
                    (date.fromisoformat(t["data"]) for t in [*BASE_TRANSACOES, *[
                        {"data": x["data"]} for x in simuladas
                    ]]),
                    default=date.today(),
                )
                dados["versao_motor"] = main.VERSAO_MOTOR
                dados["simulacao"] = {
                    "periodo_dias": dias_param(),
                    "data_referencia": referencia.isoformat(),
                    "transacoes_simuladas": len(simuladas),
                    "lista_simuladas": [dict(x) for x in simuladas],
                    "total_base_original": len(BASE_TRANSACOES),
                    "tipos_transacao": sorted({t["tipo"] for t in BASE_TRANSACOES}),
                    "pesos": main.PESOS,
                    "fonte_dados": FONTE_DADOS,
                    "mysql": db.usando_mysql(),
                    "limiares": {"analise": main.LIMIAR_ANALISE, "alta": main.LIMIAR_ALTA},
                }
            dados["simulacao"]["atualizado_em"] = datetime.now().astimezone().isoformat(timespec="seconds")
            datas_disponiveis = [date.fromisoformat(str(t["data"])[:10]) for t in [*BASE_TRANSACOES, *simuladas]]
            dados["simulacao"]["periodo_disponivel"] = {
                "inicio": min(datas_disponiveis).isoformat() if datas_disponiveis else None,
                "fim": max(datas_disponiveis).isoformat() if datas_disponiveis else None,
                "total_transacoes": len(BASE_TRANSACOES) + len(simuladas),
            }
            dados["risco"] = avaliar_risco(dados, parametros_risco)
            simuladas = simuladas_usuario()
            instituicoes = atribuir_instituicoes(BASE_CONTAS, [
                *BASE_TRANSACOES,
                *[{"de": s["conta_origem"], "para": s["conta_destino"],
                   "tipo": s["tipo_transacao"]} for s in simuladas],
            ])
            dados["bancario"] = {
                "regras": regras_bancarias,
                "instituicoes": instituicoes,
                "aviso": "Instituições fictícias e regras de simulação acadêmica; não representam políticas bancárias reais.",
            }
            dados["base"] = {
                "contas": len(BASE_CONTAS), "transacoes": len(BASE_TRANSACOES),
                "fonte": FONTE_DADOS, "importada": BASE_IMPORTADA,
            }
    except ValueError as erro:
        return erro_auth(erro, 400)
    dados.pop("matrizes", None)  # matrizes n×n são carregadas sob demanda
    return jsonify(dados)


@app.get("/api/matrizes")
@exige("consultar")
def api_matrizes():
    filtros = any(request.args.get(k) for k in ("inicio", "fim", "start", "end", "tipos", "types", "min", "max", "valor_min", "valor_max"))
    try:
        with trava:
            dados = resultados_com_filtros(request.args) if filtros else resultados(dias_param())
    except ValueError as erro:
        return erro_auth(erro, 400)
    return jsonify({"matrizes": dados["matrizes"],
                    "espectral": dados["espectral"],
                    "ordem_contas": dados["matrizes"]["ordem_contas"]})


@app.get("/api/contas")
@exige("consultar")
def api_listar_contas():
    filtros = any(request.args.get(k) for k in ("inicio", "fim", "start", "end", "tipos", "types", "min", "max", "valor_min", "valor_max"))
    try:
        with trava:
            dados = resultados_com_filtros(request.args) if filtros else resultados(dias_param())
    except ValueError as erro:
        return erro_auth(erro, 400)
    contas = dados["contas"]
    busca = request.args.get("q", "").strip().casefold()
    status = request.args.get("status", "").strip().casefold()
    if busca:
        contas = [x for x in contas if busca in str(x["id"]).casefold()]
    if status:
        contas = [x for x in contas if status in str(x["status"]).casefold()]
    try:
        pagina = max(1, int(request.args.get("pagina", 1)))
        limite = min(100, max(1, int(request.args.get("limite", 25))))
    except ValueError:
        return erro_auth("Página e limite precisam ser números inteiros.", 400)
    total = len(contas)
    inicio = (pagina - 1) * limite
    return jsonify({"contas": contas[inicio:inicio + limite], "paginacao": {
        "pagina": pagina, "limite": limite, "total": total,
        "paginas": (total + limite - 1) // limite
    }})


@app.get("/api/contas/<conta>")
@exige("consultar")
def api_detalhe_conta(conta):
    with trava:
        dados = resultados(dias_param())
    detalhe = next((item for item in dados["contas"] if item["id"] == conta), None)
    if detalhe is None:
        return erro_auth("Conta não encontrada na base atual.", 404)
    transacoes = [t for t in dados["transacoes"] if t["de"] == conta or t["para"] == conta]
    conexoes = [a for a in dados["rede"]["arestas"] if a["de"] == conta or a["para"] == conta]
    risco = avaliar_risco(dados, parametros_risco)
    indicador = next((item for item in risco["contas"] if item["conta"] == conta), None)
    return jsonify({
        "conta": detalhe,
        "transacoes": transacoes,
        "conexoes": conexoes,
        "indicadores": indicador,
        "caso": repositorio.obter_caso(conta) if auth.tem_permissao(usuario_atual(), "investigar") else None,
        "aviso": "Indicadores estruturais não comprovam fraude ou irregularidade; servem apenas para priorizar verificação humana.",
    })


@app.get("/api/transacoes")
@exige("consultar")
def api_listar_transacoes():
    try:
        with trava:
            dados = resultados_com_filtros(request.args)
    except ValueError as erro:
        return erro_auth(erro, 400)
    transacoes = dados["transacoes"]
    conta = request.args.get("conta", "").strip().casefold()
    if conta:
        transacoes = [t for t in transacoes if conta in str(t["de"]).casefold()
                      or conta in str(t["para"]).casefold()]
    busca = request.args.get("q", "").strip().casefold()
    if busca:
        transacoes = [t for t in transacoes if busca in str(t["id"]).casefold()]
    try:
        pagina = max(1, int(request.args.get("pagina", 1)))
        limite = min(200, max(1, int(request.args.get("limite", 50))))
    except ValueError:
        return erro_auth("Página e limite precisam ser números inteiros.", 400)
    total = len(transacoes)
    inicio = (pagina - 1) * limite
    return jsonify({"transacoes": transacoes[inicio:inicio + limite], "paginacao": {
        "pagina": pagina, "limite": limite, "total": total,
        "paginas": (total + limite - 1) // limite
    }, "filtros": dados.get("filtros", {})})


@app.post("/api/transacoes/validar")
@exige("simular")
def api_validar_transacao():
    d = corpo()
    base = {
        "conta_origem": str(d.get("de", "")).strip().upper(),
        "conta_destino": str(d.get("para", "")).strip().upper(),
        "valor": str(d.get("valor", "")).replace(",", "."),
        "data": str(d.get("data", "")),
        "hora": str(d.get("hora", "")),
        "tipo_transacao": str(d.get("tipo", "PIX")).strip() or "PIX",
    }
    repetir = d.get("repetir") or {}
    try:
        if not isinstance(repetir, dict):
            raise ValueError("A configuração de repetição precisa ser um objeto.")
        vezes = int(repetir.get("vezes", 1))
        intervalo = int(repetir.get("a_cada_dias", 1))
        if not 1 <= vezes <= 50 or not 1 <= intervalo <= 365:
            raise ValueError("A repetição permite de 1 a 50 transações, com intervalo de 1 a 365 dias.")
        data_inicial = date.fromisoformat(base["data"])
        existentes = [linha_csv(t) for t in BASE_TRANSACOES] + simuladas_usuario()
        instituicoes = atribuir_instituicoes(BASE_CONTAS, [
            *BASE_TRANSACOES,
            *[{"de": s["conta_origem"], "para": s["conta_destino"],
               "tipo": s["tipo_transacao"]} for s in simuladas_usuario()]
        ])
        previsoes = []
        candidatas = []
        for indice in range(vezes):
            candidata = {**base, "id_transacao": f"PREVIA_NEXO_{indice+1:02d}",
                         "data": (data_inicial + timedelta(days=indice * intervalo)).isoformat()}
            _, validadas = main.validar_dados(BASE_CONTAS, existentes + candidatas + [candidata])
            transacao = validadas[-1]
            avaliacao = avaliar_transacao(transacao, BASE_CONTAS, instituicoes, regras_bancarias)
            previsoes.append({"transacao": candidata, "validacao_bancaria": avaliacao})
            candidatas.append(candidata)
        return jsonify({"previsoes": previsoes,
                        "valida": all(p["validacao_bancaria"]["valida"] for p in previsoes),
                        "aviso": "A prévia não grava transações; a confirmação recalcula todas as regras."})
    except (ValueError, KeyError, IndexError) as erro:
        return erro_auth(erro, 400)


@app.post("/api/transacoes")
@exige("simular")
def api_nova_transacao():
    d = corpo()
    with trava:
        antes = resumo_contas(resultados())
        uid = session["uid"]
        adicionadas = []
        try:
            repetir = d.get("repetir") or {}
            if not isinstance(repetir, dict):
                raise ValueError("A configuração de repetição precisa ser um objeto.")
            vezes = int(repetir.get("vezes", 1))
            intervalo = int(repetir.get("a_cada_dias", 1))
            if not 1 <= vezes <= 50 or not 1 <= intervalo <= 365:
                raise ValueError("A repetição permite de 1 a 50 transações, com intervalo de 1 a 365 dias.")
            if len(simuladas_usuario()) + vezes > repositorio.LIMITE_SIMULACOES:
                raise ValueError(f"O limite de {repositorio.LIMITE_SIMULACOES} transações simuladas por usuário seria excedido.")
            data_inicial = date.fromisoformat(str(d.get("data", "")))
            base = {
                "conta_origem": str(d.get("de", "")).strip().upper(),
                "conta_destino": str(d.get("para", "")).strip().upper(),
                "valor": str(d.get("valor", "")).replace(",", "."),
                "hora": str(d.get("hora", "")),
                "tipo_transacao": str(d.get("tipo", "PIX")).strip() or "PIX",
            }
            simuladas = simuladas_usuario()
            instituicoes = atribuir_instituicoes(BASE_CONTAS, BASE_TRANSACOES + [
                {**s, "de": s["conta_origem"], "para": s["conta_destino"],
                 "tipo": s["tipo_transacao"]} for s in simuladas
            ])
            transacoes_novas = []
            for indice in range(vezes):
                nova = {
                    "id_transacao": repositorio.proximo_id_simulacao(uid),
                    **base,
                    "data": (data_inicial + timedelta(days=indice * intervalo)).isoformat(),
                }
                linhas = [linha_csv(t) for t in BASE_TRANSACOES] + simuladas + transacoes_novas + [nova]
                main.validar_dados(BASE_CONTAS, linhas)
                validacao_bancaria = avaliar_transacao(nova, BASE_CONTAS, instituicoes, regras_bancarias)
                if not validacao_bancaria["valida"]:
                    for ident in reversed(adicionadas):
                        repositorio.remover_transacao_simulada(uid, ident)
                    adicionadas.clear()
                    return jsonify({"erro": "Transação bloqueada pelas regras bancárias simuladas.",
                                    "validacao_bancaria": validacao_bancaria}), 400
                repositorio.adicionar_transacao_simulada(uid, nova)
                adicionadas.append(nova["id_transacao"])
                transacoes_novas.append(nova)
            depois = resumo_contas(resultados())
        except (ValueError, KeyError, IndexError) as erro:
            for ident in reversed(adicionadas):
                repositorio.remover_transacao_simulada(uid, ident)
            return erro_auth(erro, 400)
        except Exception:
            for ident in reversed(adicionadas):
                repositorio.remover_transacao_simulada(uid, ident)
            raise
    impacto = []
    for id_conta, novo in depois.items():
        velho = antes[id_conta]
        if (novo["score"] != velho["score"] or novo["status"] != velho["status"]
                or novo["com"] != velho["com"]):
            impacto.append({"id": id_conta, "antes": velho, "depois": novo,
                            "delta_score": round(novo["score"] - velho["score"], 2)})
    impacto.sort(key=lambda x: -abs(x["delta_score"]))
    return jsonify({"transacao": transacoes_novas[0], "transacoes": transacoes_novas,
                    "impacto": impacto, "quantidade": len(transacoes_novas),
                    "validacao_bancaria": validacao_bancaria}), 201


@app.delete("/api/transacoes/<tid>")
@exige("simular")
def api_remover_transacao(tid):
    with trava:
        if repositorio.remover_transacao_simulada(session["uid"], tid):
            return jsonify({"removida": tid})
    return jsonify({"erro": "Somente transações simuladas do usuário atual podem ser removidas."}), 404


@app.post("/api/simulacao/restaurar")
@exige("simular")
def api_restaurar():
    with trava:
        repositorio.limpar_simulacoes(session["uid"])
    return jsonify({"ok": True})


@app.get("/api/comparar")
@exige("relatorios")
def api_comparar():
    cenario_a = request.args.get("a", "base")
    cenario_b = request.args.get("b", "atual")
    base = main.calcular(BASE_CONTAS, BASE_TRANSACOES)
    atual = resultados(dias_param())

    def resolver(ident):
        if ident == "base":
            return base
        if ident in {"atual", "rascunho"}:
            return atual
        if ident.startswith("recorte:"):
            partes=ident.split(":")
            if len(partes)!=3:
                raise ValueError("Recorte inválido. Use recorte:AAAA-MM-DD:AAAA-MM-DD.")
            inicio,fim=partes[1],partes[2]
            try:
                date.fromisoformat(inicio);date.fromisoformat(fim)
            except ValueError as erro:
                raise ValueError("Datas do recorte inválidas.") from erro
            if inicio>fim:
                raise ValueError("A data inicial do recorte não pode ser posterior à final.")
            return resultados_com_filtros({"inicio":inicio,"fim":fim})
        if ident.startswith("cenario:"):
            partes=ident.split(":")
            if len(partes) not in (2,3) or (len(partes)==3 and partes[2]!="base"):
                raise ValueError("Identificador de cenário inválido.")
            numero_texto=partes[1]
            try:
                numero_cenario=int(numero_texto)
            except ValueError as erro:
                raise ValueError("Identificador de cenário inválido.") from erro
            salvo=repositorio.buscar_cenario(session["uid"],numero_cenario)
            if salvo is None:
                raise ValueError("Cenário salvo não encontrado para este usuário.")
            if len(partes)==3:
                return base
            return salvo["payload"]["resultado"]
        else:
            numero_texto=ident
        try:
            numero = int(numero_texto)
        except ValueError:
            raise ValueError("Cenário de comparação inválido.")
        salvo = repositorio.buscar_cenario(session["uid"], numero)
        if salvo is None:
            raise ValueError("Cenário salvo não encontrado para este usuário.")
        return salvo["payload"]["resultado"]

    try:
        dados_a, dados_b = resolver(cenario_a), resolver(cenario_b)
    except (ValueError, KeyError) as erro:
        return erro_auth(erro, 400)
    comparacao = comparar(dados_a, dados_b)
    def pacote_grafo(dados):
        return {
            "contas": dados.get("contas", []),
            "transacoes": dados.get("transacoes", []),
            "rede": dados.get("rede", {"arestas": []}),
            "comunidades": dados.get("comunidades", []),
            "risco": dados.get("risco", {}),
        }
    return jsonify({"comparacao": comparacao, "resumo": compacto(comparacao),
                    "grafo_a": pacote_grafo(dados_a), "grafo_b": pacote_grafo(dados_b),
                    "cenarios": {"a": cenario_a, "b": cenario_b}})


@app.route("/api/cenarios", methods=["GET", "POST"])
@exige("consultar")
def api_cenarios():
    uid = session["uid"]
    if request.method == "GET":
        return jsonify({"cenarios": repositorio.listar_cenarios(uid)})
    if not auth.tem_permissao(usuario_atual(), "simular"):
        return erro_auth("Seu cargo não pode salvar cenários.", 403)
    nome = corpo().get("nome", "")
    with trava:
        dados = resultados()
        payload = {"resultado": dados, "simuladas": simuladas_usuario()}
        try:
            ident = repositorio.salvar_cenario(uid, nome, payload)
        except ValueError as erro:
            return erro_auth(erro)
    return jsonify({"id": ident, "nome": str(nome).strip()}), 201


@app.get("/api/cenarios/<int:cenario_id>")
@exige("consultar")
def api_ver_cenario(cenario_id):
    cenario = repositorio.buscar_cenario(session["uid"], cenario_id)
    if cenario is None:
        return erro_auth("Cenário não encontrado.", 404)
    return jsonify(cenario)


@app.post("/api/cenarios/<int:cenario_id>/restaurar")
@exige("simular")
def api_restaurar_cenario(cenario_id):
    cenario = repositorio.buscar_cenario(session["uid"], cenario_id)
    if cenario is None:
        return erro_auth("Cenário não encontrado.", 404)
    simuladas = cenario["payload"].get("simuladas", [])
    if len(simuladas) > repositorio.LIMITE_SIMULACOES:
        return erro_auth("O cenário excede o limite de transações simuladas.")
    try:
        linhas = [linha_csv(t) for t in BASE_TRANSACOES] + simuladas
        main.validar_dados(BASE_CONTAS, linhas)
        with trava:
            repositorio.substituir_simulacoes(session["uid"], simuladas)
            resultado = resultados()
    except ValueError as erro:
        return erro_auth(erro)
    return jsonify({"ok": True, "resultado": resultado})


@app.delete("/api/cenarios/<int:cenario_id>")
@exige("simular")
def api_excluir_cenario(cenario_id):
    if repositorio.excluir_cenario(session["uid"], cenario_id):
        return jsonify({"excluido": cenario_id})
    return erro_auth("Cenário não encontrado.", 404)


@app.get("/api/risco")
@exige("investigar")
def api_risco():
    filtros = any(request.args.get(k) for k in ("inicio", "fim", "start", "end", "tipos", "types", "min", "max", "valor_min", "valor_max"))
    try:
        with trava:
            dados = resultados_com_filtros(request.args) if filtros else resultados(dias_param())
    except ValueError as erro:
        return erro_auth(erro, 400)
    return jsonify(avaliar_risco(dados, parametros_risco))


@app.route("/api/parametros-risco", methods=["GET", "POST"])
@exige("configurar")
def api_parametros_risco():
    global parametros_risco
    if request.method == "GET":
        return jsonify({"parametros": validar_parametros(parametros_risco),
                        "padrao": PARAMETROS_PADRAO, "info": PARAMETROS_INFO})
    try:
        parametros_risco = validar_parametros({**(parametros_risco or {}), **corpo()})
        repositorio.salvar_parametros_risco(parametros_risco)
    except ValueError as erro:
        return erro_auth(erro)
    return jsonify({"parametros": parametros_risco})


@app.get("/api/modalidades")
@exige("consultar")
def api_modalidades():
    return jsonify({"regras": regras_bancarias, "padrao": REGRAS_PADRAO})


@app.post("/api/modalidades/<regra>")
@exige("administrar_regras")
def api_alterar_modalidade(regra):
    global regras_bancarias
    try:
        atualizada = validar_regras({regra: corpo().get("acao")})
    except ValueError as erro:
        return erro_auth(erro)
    regras_bancarias[regra] = atualizada[regra]
    repositorio.salvar_regra_modalidade(regra, atualizada[regra]["acao"])
    return jsonify({"regra": regra, "configuracao": regras_bancarias[regra]})


@app.get("/api/casos")
@exige("investigar")
def api_casos():
    return jsonify({"casos": repositorio.listar_casos()})


@app.route("/api/casos/<conta>", methods=["GET", "POST"])
@exige("investigar")
def api_caso(conta):
    if not any(c["id_conta"] == conta for c in BASE_CONTAS):
        return erro_auth("Conta não encontrada na base atual.", 404)
    if request.method == "GET":
        dados = resultados()
        detalhe = next((c for c in dados["contas"] if c["id"] == conta), None)
        return jsonify({"conta": detalhe, "caso": repositorio.obter_caso(conta),
                        "historico": repositorio.historico_caso(conta)})
    if not auth.tem_permissao(usuario_atual(), "gerenciar_casos"):
        return erro_auth("Seu cargo pode consultar os casos, mas não alterar seu andamento.", 403)
    d = corpo()
    situacao = str(d.get("situacao", "")).strip()
    comentario = str(d.get("comentario", "")).strip()
    if situacao not in {"pendente", "em_verificacao", "verificado", "encerrado"}:
        return erro_auth("Situação inválida para o caso.")
    if len(comentario) < 5:
        return erro_auth("O comentário precisa ter pelo menos 5 caracteres.")
    usuario = usuario_atual()
    try:
        repositorio.registrar_caso(conta, situacao, comentario, usuario["nome"])
    except ValueError as erro:
        return erro_auth(erro)
    auth.registrar("caso_atualizado", None, f"{conta}: {situacao}", request.remote_addr)
    return jsonify({"caso": repositorio.obter_caso(conta)}), 201


@app.route("/api/preferencias", methods=["GET", "PUT"])
@exige("configurar")
def api_preferencias():
    uid = session["uid"]
    if request.method == "GET":
        return jsonify({"preferencias": repositorio.carregar_preferencias(uid)})
    valores = corpo().get("preferencias", corpo())
    if not isinstance(valores, dict) or len(valores) > 30:
        return erro_auth("Envie um objeto de preferências válido.")
    if any(not str(k).strip() or len(str(k)) > 80 for k in valores):
        return erro_auth("Nome de preferência inválido.")
    repositorio.salvar_preferencias(uid, valores)
    return jsonify({"preferencias": repositorio.carregar_preferencias(uid)})


@app.get("/api/base")
@exige("consultar")
def api_base():
    return jsonify({"contas": len(BASE_CONTAS), "transacoes": len(BASE_TRANSACOES),
                    "fonte": FONTE_DADOS, "importada": BASE_IMPORTADA})


@app.get("/api/importacao/historico")
@exige("importar_base")
def api_importacao_historico():
    return jsonify({"historico": repositorio.historico_importacoes()})


@app.post("/api/importacao/confirmar")
@exige("importar_base")
def api_importacao_confirmar():
    global BASE_CONTAS, BASE_TRANSACOES, BASE_IMPORTADA, FONTE_DADOS
    d = corpo()
    if d.get("aceite") is not True:
        return erro_auth("Confirme explicitamente a substituição da base.")
    contas_raw, transacoes_raw = d.get("contas"), d.get("transacoes")
    if not isinstance(contas_raw, list) or not isinstance(transacoes_raw, list):
        return erro_auth("Contas e transações precisam ser listas.")
    if len(contas_raw) > 300 or len(transacoes_raw) > 300:
        return erro_auth("A importação permite até 300 contas e 300 transações.")
    try:
        contas, transacoes = main.validar_dados(contas_raw, transacoes_raw)
    except (ValueError, KeyError) as erro:
        return erro_auth(erro)
    if not transacoes:
        return erro_auth("A base precisa conter ao menos uma transação.")
    nome = str(d.get("nome_arquivo", "importacao")).strip()[:255]
    uid = session["uid"]
    try:
        with trava:
            repositorio.substituir_base(contas, transacoes, uid, nome)
            BASE_CONTAS, BASE_TRANSACOES = contas, transacoes
            BASE_IMPORTADA = True
            FONTE_DADOS = f"Base importada ({nome}) · {db.descricao()}"
    except Exception as erro:
        return erro_auth("Não foi possível substituir a base. Verifique a configuração do banco.", 500)
    return jsonify({"ok": True, "contas": len(contas), "transacoes": len(transacoes),
                    "fonte": FONTE_DADOS})


@app.post("/api/base/demonstracao")
@exige("importar_base")
def api_base_demonstracao():
    global BASE_CONTAS, BASE_TRANSACOES, BASE_IMPORTADA, FONTE_DADOS
    try:
        with trava:
            repositorio.limpar_base_importada()
            BASE_CONTAS, BASE_TRANSACOES = main.carregar_dados()
            BASE_IMPORTADA = False
            FONTE_DADOS = fonte_base_padrao()
    except Exception as erro:
        return erro_auth(f"Não foi possível restaurar a planilha padrão: {erro}", 500)
    return jsonify({"ok": True, "contas": len(BASE_CONTAS),
                    "transacoes": len(BASE_TRANSACOES), "fonte": FONTE_DADOS})


@app.get("/api/importacao/modelo")
@exige("importar_base")
def api_importacao_modelo():
    try:
        conteudo = modelo_xlsx()
    except ValueError as erro:
        return erro_auth(erro, 503)
    return Response(conteudo,
                    mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": "attachment; filename=modelo_importacao_nexo.xlsx"})


@app.post("/api/importacao/arquivo")
@app.post("/api/importacao/previa")
@exige("importar_base")
def api_importacao_previa():
    arquivo = request.files.get("arquivo")
    if arquivo is None:
        return erro_auth("Envie o arquivo no campo 'arquivo'.")
    try:
        mapeamento = json.loads(request.form.get("mapeamento", "{}"))
        if not isinstance(mapeamento, dict):
            raise ValueError("Mapeamento precisa ser um objeto.")
        mascarar = request.form.get("mascarar", "false").lower() in ("1", "true", "sim", "on")
        previa = prever_importacao(arquivo.filename or "", arquivo.read(), mapeamento, mascarar)
    except (ValueError, json.JSONDecodeError) as erro:
        return erro_auth(erro)
    return jsonify(previa), 200 if previa["valido"] else 422


@app.get("/api/relatorio")
@exige("exportar")
def api_relatorio():
    tipo = request.args.get("tipo", "analise").lower()
    formato = request.args.get("formato", "pdf").lower()
    if tipo not in {"analise", "comparacao"}:
        return erro_auth("Tipo de relatório inválido.", 400)
    if formato not in {"pdf", "xlsx", "csv", "docx", "pptx", "json"}:
        return erro_auth("Formato não suportado.", 400)
    with trava:
        dados = resultados(dias_param())
    risco = avaliar_risco(dados, parametros_risco)
    if tipo == "comparacao":
        base = main.calcular(BASE_CONTAS, BASE_TRANSACOES)
        atual = dados
        def resolver(ident):
            if ident == "base":
                return base
            if ident == "atual":
                return atual
            try:
                numero = int(ident)
            except ValueError:
                raise ValueError("Cenário de comparação inválido.")
            salvo = repositorio.buscar_cenario(session["uid"], numero)
            if salvo is None:
                raise ValueError("Cenário salvo não encontrado para este usuário.")
            return salvo["payload"]["resultado"]
        try:
            a = resolver(request.args.get("a", "base"))
            b = resolver(request.args.get("b", "atual"))
            comparacao = comparar(a, b)
        except (ValueError, KeyError) as erro:
            return erro_auth(erro, 400)
        relatorio = relatorio_comparacao(comparacao)
        if formato == "json":
            return jsonify({"relatorio": relatorio, "comparacao": comparacao})
        try:
            from app.exportacao.comparacao import gerar_comparacao
            conteudo, mime, ext = gerar_comparacao(comparacao, formato)
        except (ValueError, RuntimeError) as erro:
            return erro_auth(erro, 503 if isinstance(erro, RuntimeError) else 400)
        return Response(conteudo, mimetype=mime,
                        headers={"Content-Disposition": f"attachment; filename=nexo_comparacao.{ext}"})
    relatorio = relatorio_analise(dados, risco)
    if formato == "json":
        return jsonify({"relatorio": relatorio, "dados": dados, "risco": risco})
    if formato == "pdf":
        from app.exportacao.pdf import gerar_pdf
        conteudo, mime, ext = gerar_pdf(dados, risco), "application/pdf", "pdf"
    elif formato == "xlsx":
        from app.exportacao.excel import gerar_excel
        conteudo, mime, ext = gerar_excel(dados, risco), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"
    elif formato == "csv":
        from app.exportacao.csv_zip import gerar_csv_zip
        conteudo, mime, ext = gerar_csv_zip(dados, risco), "application/zip", "zip"
    elif formato == "docx":
        from app.exportacao.word import gerar_word
        conteudo, mime, ext = gerar_word(dados, risco), "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "docx"
    else:
        from app.exportacao.powerpoint import gerar_powerpoint
        conteudo, mime, ext = gerar_powerpoint(dados, risco), "application/vnd.openxmlformats-officedocument.presentationml.presentation", "pptx"
    return Response(conteudo, mimetype=mime,
                    headers={"Content-Disposition": f"attachment; filename=nexo_relatorio.{ext}"})


@app.get("/api/exportar")
@exige("exportar")
def api_exportar():
    with trava:
        dados = resultados(dias_param())
    return Response(json.dumps(dados, ensure_ascii=False, indent=2),
                    mimetype="application/json",
                    headers={"Content-Disposition": "attachment; filename=resultados_nexo.json"})


def executar():
    """Inicializa o servidor para execução local ou hospedagem."""
    if auth.contar_administradores_ativos() == 0:
        print("Nenhum administrador cadastrado. Crie um com: python criar_admin.py")
    import socket
    from nucleo.configuracao import carregar_configuracao
    configuracao = carregar_configuracao(PASTA)
    porta_configurada = configuracao.get("PORT") or configuracao.get("NEXO_PORTA")
    try:
        porta = int(porta_configurada or 5000)
    except ValueError as erro:
        raise SystemExit("PORT/NEXO_PORTA precisa ser um número inteiro.") from erro
    if not 1 <= porta <= 65535:
        raise SystemExit("PORT/NEXO_PORTA deve estar entre 1 e 65535.")
    # Em execução local, tenta a próxima porta livre; hospedagens definem PORT.
    if not porta_configurada:
        while porta < 5020:
            with socket.socket() as s:
                if s.connect_ex(("127.0.0.1", porta)) != 0:
                    break
            porta += 1
    print(f"NEXO disponível na porta {porta}")
    app.run(host="0.0.0.0", debug=False, port=porta)


if __name__ == "__main__":
    executar()
