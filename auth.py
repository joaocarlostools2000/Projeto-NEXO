"""NEXO — autenticação: usuários, cargos e recuperação de senha.

Banco: MySQL (Aiven) se configurado no config.ini, senão SQLite em dados/nexo.db.
A conexão e os esquemas de cada banco ficam em db.py.
"""

import hashlib
import re
import secrets
from datetime import datetime, timedelta
from pathlib import Path

from werkzeug.security import check_password_hash, generate_password_hash

import db
from db import conectar

PASTA = Path(__file__).resolve().parent

MAX_TENTATIVAS = 5
BLOQUEIO_MINUTOS = 15
VALIDADE_TOKEN_MINUTOS = 30

CARGOS = {
    "administrador": "Administrador",
    "analista": "Analista",
    "auditor": "Auditor",
    "visualizador": "Visualizador",
}
CARGO_PADRAO = "visualizador"

# Permissão → cargos que a possuem. A interface e a API usam a mesma tabela.
PERMISSOES = {
    "consultar":          {"administrador", "analista", "auditor", "visualizador"},
    "relatorios":         {"administrador", "analista", "auditor"},
    "exportar":           {"administrador", "analista", "auditor"},
    "simular":            {"administrador", "analista"},
    "configurar":         {"administrador", "analista"},
    "ver_auditoria":      {"administrador", "auditor"},
    "investigar":         {"administrador", "analista", "auditor", "visualizador"},
    "gerenciar_casos":    {"administrador", "analista", "auditor"},
    "administrar_regras": {"administrador"},
    "importar_base":      {"administrador"},
    "gerenciar_usuarios": {"administrador"},
}

ESQUEMA = """
CREATE TABLE IF NOT EXISTS usuarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    documento TEXT NOT NULL UNIQUE,          -- só dígitos (11 = CPF, 14 = CNPJ)
    tipo_documento TEXT NOT NULL CHECK (tipo_documento IN ('CPF', 'CNPJ')),
    nome TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    senha_hash TEXT NOT NULL,
    cargo TEXT NOT NULL DEFAULT 'visualizador',
    ativo INTEGER NOT NULL DEFAULT 1,
    tentativas_falhas INTEGER NOT NULL DEFAULT 0,
    bloqueado_ate TEXT,
    criado_em TEXT NOT NULL,
    ultimo_login TEXT
);
CREATE TABLE IF NOT EXISTS tokens_recuperacao (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario_id INTEGER NOT NULL REFERENCES usuarios(id),
    token_hash TEXT NOT NULL UNIQUE,         -- guardamos só o hash do token
    expira_em TEXT NOT NULL,
    usado INTEGER NOT NULL DEFAULT 0,
    criado_em TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS auditoria (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    data TEXT NOT NULL,
    evento TEXT NOT NULL,
    documento TEXT,
    detalhe TEXT,
    ip TEXT
);
"""


class ErroAuth(ValueError):
    """Erro de regra de negócio, com mensagem pronta para o usuário."""


def agora():
    return datetime.now().replace(microsecond=0)


def para_data(valor):
    """DATETIME do MySQL chega como datetime; o SQLite guarda texto ISO."""
    if valor is None or isinstance(valor, datetime):
        return valor
    return datetime.fromisoformat(str(valor))


def para_texto(valor):
    return para_data(valor).isoformat() if valor else None


def iniciar_banco():
    with conectar() as c:
        c.executar_script(db.ESQUEMA_AUTH_MYSQL if db.usando_mysql() else ESQUEMA)


def registrar(evento, documento=None, detalhe=None, ip=None):
    with conectar() as c:
        c.execute("INSERT INTO auditoria (data, evento, documento, detalhe, ip) VALUES (?, ?, ?, ?, ?)",
                  (agora().isoformat(), evento, documento, detalhe, ip))


# ---------------------------------------------------------------- documentos

def somente_digitos(texto):
    return re.sub(r"\D", "", str(texto or ""))


def _digito(numeros, pesos):
    resto = sum(int(n) * p for n, p in zip(numeros, pesos)) % 11
    return "0" if resto < 2 else str(11 - resto)


def cpf_valido(cpf):
    if len(cpf) != 11 or cpf == cpf[0] * 11:
        return False
    d1 = _digito(cpf[:9], range(10, 1, -1))
    d2 = _digito(cpf[:9] + d1, range(11, 1, -1))
    return cpf[-2:] == d1 + d2


def cnpj_valido(cnpj):
    if len(cnpj) != 14 or cnpj == cnpj[0] * 14:
        return False
    pesos1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    d1 = _digito(cnpj[:12], pesos1)
    d2 = _digito(cnpj[:12] + d1, [6] + pesos1)
    return cnpj[-2:] == d1 + d2


def validar_documento(texto):
    """Retorna (documento_só_dígitos, 'CPF' | 'CNPJ') ou lança ErroAuth."""
    doc = somente_digitos(texto)
    if len(doc) == 11 and cpf_valido(doc):
        return doc, "CPF"
    if len(doc) == 14 and cnpj_valido(doc):
        return doc, "CNPJ"
    raise ErroAuth("Informe um CPF (11 dígitos) ou CNPJ (14 dígitos) válido.")


def mascarar(doc):
    if len(doc) == 11:
        return f"{doc[:3]}.{doc[3:6]}.{doc[6:9]}-{doc[9:]}"
    return f"{doc[:2]}.{doc[2:5]}.{doc[5:8]}/{doc[8:12]}-{doc[12:]}"


# ---------------------------------------------------------------- senha / e-mail

def validar_senha(senha):
    if len(senha) < 8 or not re.search(r"[A-Za-z]", senha) or not re.search(r"\d", senha):
        raise ErroAuth("A senha precisa ter ao menos 8 caracteres, com letras e números.")


def validar_email(email):
    email = str(email or "").strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ErroAuth("Informe um e-mail válido.")
    return email


def mascarar_email(email):
    nome, dominio = email.split("@", 1)
    return f"{nome[:2]}{'*' * max(len(nome) - 2, 1)}@{dominio}"


# ---------------------------------------------------------------- usuários

def publico(linha):
    """Dados do usuário que podem ir para a interface (sem hash de senha)."""
    if linha is None:
        return None
    cargo = linha["cargo"]
    return {
        "id": linha["id"], "documento": mascarar(linha["documento"]),
        "tipo_documento": linha["tipo_documento"], "nome": linha["nome"],
        "email": linha["email"], "email_confirmado": bool(linha["email_confirmado"]),
        "cargo": cargo, "cargo_nome": CARGOS[cargo],
        "ativo": bool(linha["ativo"]), "criado_em": para_texto(linha["criado_em"]),
        "ultimo_login": para_texto(linha["ultimo_login"]),
        "permissoes": sorted(p for p, cargos in PERMISSOES.items() if cargo in cargos),
    }


def buscar_por_documento(doc):
    with conectar() as c:
        return c.execute("SELECT * FROM usuarios WHERE documento = ?", (doc,)).fetchone()


def buscar_por_id(uid):
    with conectar() as c:
        return c.execute("SELECT * FROM usuarios WHERE id = ?", (uid,)).fetchone()

def buscar_por_email(email):
    """Busca e-mail sem diferenciar maiúsculas/minúsculas."""
    with conectar() as c:
        return c.execute("SELECT * FROM usuarios WHERE LOWER(email) = LOWER(?)",
                         (str(email or "").strip(),)).fetchone()


def existe_cadastro(texto_documento):
    doc, tipo = validar_documento(texto_documento)
    linha = buscar_por_documento(doc)
    return {"documento": doc, "tipo": tipo, "cadastrado": linha is not None,
            "ativo": bool(linha["ativo"]) if linha else None,
            "email_confirmado": bool(linha["email_confirmado"]) if linha else None}


def cadastrar(documento, nome, email, senha, confirmacao, cargo=CARGO_PADRAO,
              email_confirmado=True):
    doc, tipo = validar_documento(documento)
    nome = str(nome or "").strip()
    if len(nome) < 3:
        raise ErroAuth("Informe o nome completo ou a razão social.")
    email = validar_email(email)
    if senha != confirmacao:
        raise ErroAuth("A confirmação não confere com a senha.")
    validar_senha(senha)
    if cargo not in CARGOS:
        raise ErroAuth("Cargo inválido.")
    try:
        with conectar() as c:
            cursor = c.execute(
                "INSERT INTO usuarios (documento, tipo_documento, nome, email, senha_hash, cargo, criado_em, email_confirmado) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (doc, tipo, nome, email, generate_password_hash(senha), cargo,
                 agora().isoformat(), int(bool(email_confirmado)))
            )
            uid = cursor.lastrowid
    except db.ErroIntegridade as erro:
        campo = "e-mail" if "email" in str(erro) else "CPF/CNPJ"
        raise ErroAuth(f"Já existe um cadastro com este {campo}.") from erro
    return publico(buscar_por_id(uid))


def autenticar(documento, senha, ip=None):
    identificador = str(documento or "").strip()
    if "@" in identificador:
        linha = buscar_por_email(identificador)
        doc = linha["documento"] if linha else identificador.lower()
    else:
        doc, _ = validar_documento(identificador)
        linha = buscar_por_documento(doc)
    if linha is None:
        raise ErroAuth("E-mail, CPF/CNPJ ou senha inválidos.")
    doc = linha["documento"]
    if not linha["ativo"]:
        registrar("login_negado_inativo", doc, ip=ip)
        raise ErroAuth("Usuário desativado. Procure o administrador.")
    if not linha["email_confirmado"]:
        raise ErroAuth("Confirme seu e-mail antes de entrar. Você pode solicitar um novo link.")
    if linha["bloqueado_ate"] and para_data(linha["bloqueado_ate"]) > agora():
        raise ErroAuth(f"Muitas tentativas incorretas. Acesso bloqueado até "
                       f"{para_data(linha['bloqueado_ate']):%H:%M}.")
    if not check_password_hash(linha["senha_hash"], senha or ""):
        falhas = linha["tentativas_falhas"] + 1
        bloqueio = (agora() + timedelta(minutes=BLOQUEIO_MINUTOS)).isoformat() if falhas >= MAX_TENTATIVAS else None
        with conectar() as c:
            c.execute("UPDATE usuarios SET tentativas_falhas = ?, bloqueado_ate = ? WHERE id = ?",
                      (0 if bloqueio else falhas, bloqueio, linha["id"]))
        registrar("login_falhou", doc, f"tentativa {falhas}" + (" (bloqueado)" if bloqueio else ""), ip)
        if bloqueio:
            raise ErroAuth(f"Senha incorreta. Acesso bloqueado por {BLOQUEIO_MINUTOS} minutos.")
        raise ErroAuth(f"Senha incorreta. Restam {MAX_TENTATIVAS - falhas} tentativa(s).")
    with conectar() as c:
        c.execute("UPDATE usuarios SET tentativas_falhas = 0, bloqueado_ate = NULL, ultimo_login = ? WHERE id = ?",
                  (agora().isoformat(), linha["id"]))
    registrar("login", doc, ip=ip)
    return publico(buscar_por_id(linha["id"]))


def tem_permissao(usuario, permissao):
    return usuario is not None and usuario["cargo"] in PERMISSOES[permissao]


# ---------------------------------------------------------------- confirmação de e-mail

VALIDADE_CONFIRMACAO_HORAS = 24


def criar_token_confirmacao(usuario_id):
    """Cria token de uso único, armazenando apenas seu hash."""
    linha = buscar_por_id(usuario_id)
    if linha is None or not linha["ativo"] or linha["email_confirmado"]:
        return None
    token = secrets.token_urlsafe(32)
    with conectar() as c:
        ultimo = c.execute(
            "SELECT MAX(criado_em) AS ultimo FROM tokens_confirmacao WHERE usuario_id = ?",
            (usuario_id,)
        ).fetchone()["ultimo"]
        if ultimo and para_data(ultimo) > agora() - timedelta(seconds=60):
            raise ErroAuth("Um e-mail de confirmação acabou de ser enviado. Aguarde 1 minuto.")
        c.execute("UPDATE tokens_confirmacao SET usado = 1 WHERE usuario_id = ? AND usado = 0",
                  (usuario_id,))
        c.execute(
            "INSERT INTO tokens_confirmacao (usuario_id, token_hash, expira_em, criado_em) VALUES (?, ?, ?, ?)",
            (usuario_id, _hash_token(token),
             (agora() + timedelta(hours=VALIDADE_CONFIRMACAO_HORAS)).isoformat(),
             agora().isoformat())
        )
    return token


def criar_token_confirmacao_documento(documento):
    doc, _ = validar_documento(documento)
    linha = buscar_por_documento(doc)
    if linha is None or not linha["ativo"] or linha["email_confirmado"]:
        return None, None
    return linha, criar_token_confirmacao(linha["id"])


def _token_confirmacao_valido(c, token):
    linha = c.execute("SELECT * FROM tokens_confirmacao WHERE token_hash = ?",
                      (_hash_token(token or ""),)).fetchone()
    if linha is None or linha["usado"] or para_data(linha["expira_em"]) < agora():
        raise ErroAuth("Link de confirmação inválido ou expirado. Solicite um novo.")
    return linha


def verificar_token_confirmacao(token):
    with conectar() as c:
        registro = _token_confirmacao_valido(c, token)
        usuario = c.execute("SELECT * FROM usuarios WHERE id = ?", (registro["usuario_id"],)).fetchone()
        if usuario is None or not usuario["ativo"]:
            raise ErroAuth("Cadastro não encontrado ou desativado.")
        return publico(usuario)


def confirmar_email(token, ip=None):
    with conectar() as c:
        registro = _token_confirmacao_valido(c, token)
        usuario = c.execute("SELECT * FROM usuarios WHERE id = ?",
                            (registro["usuario_id"],)).fetchone()
        if usuario is None or not usuario["ativo"]:
            raise ErroAuth("Cadastro não encontrado ou desativado.")
        c.execute("UPDATE usuarios SET email_confirmado = 1 WHERE id = ?",
                  (registro["usuario_id"],))
        c.execute("UPDATE tokens_confirmacao SET usado = 1 WHERE id = ?", (registro["id"],))
        usuario = c.execute("SELECT * FROM usuarios WHERE id = ?",
                            (registro["usuario_id"],)).fetchone()
    registrar("email_confirmado", usuario["documento"], ip=ip)
    return publico(usuario)


# ---------------------------------------------------------------- recuperação

def _hash_token(token):
    return hashlib.sha256(token.encode()).hexdigest()


def criar_token_recuperacao(documento):
    """Retorna (usuario, token) ou (None, None) se não houver cadastro ativo."""
    identificador=str(documento or "").strip()
    if "@" in identificador:
        linha=buscar_por_email(identificador)
    else:
        doc, _ = validar_documento(identificador)
        linha = buscar_por_documento(doc)
    if linha is None or not linha["ativo"]:
        return None, None
    token = secrets.token_urlsafe(32)
    with conectar() as c:
        ultimo = c.execute("SELECT MAX(criado_em) AS ultimo FROM tokens_recuperacao WHERE usuario_id = ?",
                           (linha["id"],)).fetchone()["ultimo"]
        if ultimo and para_data(ultimo) > agora() - timedelta(seconds=60):
            raise ErroAuth("Um e-mail acabou de ser enviado. Aguarde 1 minuto para pedir outro.")
        # um pedido novo invalida os anteriores
        c.execute("UPDATE tokens_recuperacao SET usado = 1 WHERE usuario_id = ? AND usado = 0", (linha["id"],))
        c.execute("INSERT INTO tokens_recuperacao (usuario_id, token_hash, expira_em, criado_em) VALUES (?, ?, ?, ?)",
                  (linha["id"], _hash_token(token),
                   (agora() + timedelta(minutes=VALIDADE_TOKEN_MINUTOS)).isoformat(), agora().isoformat()))
    return linha, token


def _token_valido(c, token):
    linha = c.execute("SELECT * FROM tokens_recuperacao WHERE token_hash = ?", (_hash_token(token or ""),)).fetchone()
    if linha is None or linha["usado"] or para_data(linha["expira_em"]) < agora():
        raise ErroAuth("Link de recuperação inválido ou expirado. Solicite um novo.")
    return linha


def verificar_token(token):
    with conectar() as c:
        return publico(buscar_por_id(_token_valido(c, token)["usuario_id"]))


def redefinir_senha(token, senha, confirmacao, ip=None):
    if senha != confirmacao:
        raise ErroAuth("A confirmação não confere com a senha.")
    validar_senha(senha)
    with conectar() as c:
        registro = _token_valido(c, token)
        c.execute("UPDATE usuarios SET senha_hash = ?, tentativas_falhas = 0, bloqueado_ate = NULL WHERE id = ?",
                  (generate_password_hash(senha), registro["usuario_id"]))
        c.execute("UPDATE tokens_recuperacao SET usado = 1 WHERE id = ?", (registro["id"],))
    usuario = buscar_por_id(registro["usuario_id"])
    invalidar_sessoes(registro["usuario_id"])
    registrar("senha_redefinida", usuario["documento"], ip=ip)
    return publico(usuario)


def versao_sessao(usuario_id):
    """Versão monotônica usada para invalidar sessões antigas."""
    with conectar() as c:
        linha = c.execute("SELECT versao FROM versoes_sessao WHERE usuario_id = ?", (usuario_id,)).fetchone()
        if linha is None:
            c.execute("INSERT INTO versoes_sessao (usuario_id, versao) VALUES (?, 0)", (usuario_id,))
            return 0
        return int(linha["versao"])


def invalidar_sessoes(usuario_id):
    """Invalida todos os cookies emitidos antes desta alteração."""
    with conectar() as c:
        linha = c.execute("SELECT versao FROM versoes_sessao WHERE usuario_id = ?", (usuario_id,)).fetchone()
        if linha is None:
            c.execute("INSERT INTO versoes_sessao (usuario_id, versao) VALUES (?, 1)", (usuario_id,))
            return 1
        nova = int(linha["versao"]) + 1
        c.execute("UPDATE versoes_sessao SET versao = ? WHERE usuario_id = ?", (nova, usuario_id))
        return nova


def alterar_senha(usuario_id, senha_atual, nova_senha, confirmacao, ip=None):
    linha = buscar_por_id(usuario_id)
    if linha is None or not check_password_hash(linha["senha_hash"], senha_atual or ""):
        raise ErroAuth("Senha atual inválida.")
    if nova_senha != confirmacao:
        raise ErroAuth("A confirmação não confere com a nova senha.")
    validar_senha(nova_senha)
    with conectar() as c:
        c.execute("UPDATE usuarios SET senha_hash = ? WHERE id = ?",
                  (generate_password_hash(nova_senha), usuario_id))
    invalidar_sessoes(usuario_id)
    registrar("senha_alterada", linha["documento"], ip=ip)
    return publico(buscar_por_id(usuario_id))


# ---------------------------------------------------------------- administração

def listar_usuarios():
    with conectar() as c:
        return [publico(l) for l in c.execute("SELECT * FROM usuarios ORDER BY nome").fetchall()]


def contar_administradores_ativos():
    with conectar() as c:
        return c.execute("SELECT COUNT(*) AS n FROM usuarios WHERE cargo = 'administrador' AND ativo = 1").fetchone()["n"]


def alterar_usuario(uid, cargo=None, ativo=None, por=None):
    linha = buscar_por_id(uid)
    if linha is None:
        raise ErroAuth("Usuário não encontrado.")
    novo_cargo = cargo if cargo is not None else linha["cargo"]
    novo_ativo = int(ativo) if ativo is not None else linha["ativo"]
    if novo_cargo not in CARGOS:
        raise ErroAuth("Cargo inválido.")
    perde_admin = linha["cargo"] == "administrador" and linha["ativo"] and (novo_cargo != "administrador" or not novo_ativo)
    if perde_admin and contar_administradores_ativos() <= 1:
        raise ErroAuth("O sistema precisa de pelo menos um administrador ativo.")
    with conectar() as c:
        c.execute("UPDATE usuarios SET cargo = ?, ativo = ? WHERE id = ?", (novo_cargo, novo_ativo, uid))
    registrar("usuario_alterado", linha["documento"], f"cargo={novo_cargo} ativo={novo_ativo} por={por}")
    return publico(buscar_por_id(uid))


def listar_auditoria(limite=200):
    with conectar() as c:
        linhas = c.execute("SELECT * FROM auditoria ORDER BY id DESC LIMIT ?", (limite,)).fetchall()
    return [{**dict(l), "data": para_texto(l["data"]),
             "documento": mascarar(l["documento"]) if l["documento"] else None} for l in linhas]
