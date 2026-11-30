"""NEXO — envio de e-mail (SMTP real) para recuperação de senha.

Configuração em config.ini, seção [smtp] (copie de config.exemplo.ini).
Testar: python envio_email.py destino@exemplo.com
"""

import configparser
import html as html_lib
import smtplib
import ssl
import sys
from email.message import EmailMessage
from pathlib import Path

PASTA = Path(__file__).resolve().parent
CONFIG = PASTA / "config.ini"


class ErroEmail(RuntimeError):
    pass


def configuracao():
    from nucleo.configuracao import carregar_configuracao
    valores = carregar_configuracao(PASTA)
    cfg = configparser.ConfigParser()
    cfg.read(CONFIG, encoding="utf-8")
    ini = cfg["smtp"] if cfg.has_section("smtp") else {}

    def obter(chave_env, chave_ini, padrao=""):
        valor = valores.get(chave_env)
        if valor is not None and str(valor).strip():
            return str(valor).strip()
        return ini.get(chave_ini, padrao).strip()

    host = obter("SMTP_HOST", "host")
    if not host:
        raise ErroEmail("Envio de e-mail não configurado. Preencha SMTP_HOST no .env ou a seção [smtp] do config.ini.")
    try:
        porta = int(obter("SMTP_PORT", "porta", "587"))
    except ValueError as erro:
        raise ErroEmail("SMTP_PORT precisa ser um número inteiro.") from erro
    if not 1 <= porta <= 65535:
        raise ErroEmail("SMTP_PORT deve estar entre 1 e 65535.")
    usuario = obter("SMTP_USER", "usuario")
    return {
        "host": host,
        "porta": porta,
        "seguranca": obter("SMTP_SECURITY", "seguranca", "starttls").lower(),
        "usuario": usuario,
        "senha": obter("SMTP_PASSWORD", "senha"),
        "remetente": obter("SMTP_FROM", "remetente") or usuario,
    }

def enviar(destino, assunto, texto, html=None):
    c = configuracao()
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = c["remetente"], destino, assunto
    msg.set_content(texto)
    if html:
        msg.add_alternative(html, subtype="html")
    contexto = ssl.create_default_context()
    try:
        if c["seguranca"] == "ssl":
            servidor = smtplib.SMTP_SSL(c["host"], c["porta"], context=contexto, timeout=20)
        else:
            servidor = smtplib.SMTP(c["host"], c["porta"], timeout=20)
        with servidor:
            if c["seguranca"] == "starttls":
                servidor.starttls(context=contexto)
            if c["usuario"]:
                servidor.login(c["usuario"], c["senha"])
            servidor.send_message(msg)
    except (smtplib.SMTPException, OSError) as erro:
        raise ErroEmail(f"Falha ao enviar e-mail: {erro}") from erro


def enviar_recuperacao(destino, nome, link, validade_minutos):
    texto = (f"Olá, {nome}.\n\nRecebemos um pedido para redefinir sua senha no NEXO.\n"
             f"Acesse o link abaixo (válido por {validade_minutos} minutos e de uso único):\n\n{link}\n\n"
             "Se você não fez este pedido, ignore este e-mail: sua senha atual continua válida.\n\n"
             "NEXO — Ponto de Conexão")
    nome_html, link_html = html_lib.escape(nome), html_lib.escape(link, quote=True)
    html = f"""<div style="font-family:Arial,sans-serif;max-width:520px;color:#16202E">
      <div style="background:#0B1F3A;color:#fff;padding:18px 22px;border-radius:10px 10px 0 0;font-size:20px;letter-spacing:.14em;font-weight:700">NEXO</div>
      <div style="border:1px solid #E1E7EF;border-top:0;padding:22px;border-radius:0 0 10px 10px">
        <p>Olá, <b>{nome_html}</b>.</p>
        <p>Recebemos um pedido para redefinir sua senha no NEXO.</p>
        <p style="text-align:center;margin:26px 0"><a href="{link_html}" style="background:#1B5FA8;color:#fff;padding:12px 22px;border-radius:8px;text-decoration:none;font-weight:600">Redefinir minha senha</a></p>
        <p style="font-size:13px;color:#4A5A6E">O link vale por {validade_minutos} minutos e só pode ser usado uma vez.
        Se você não fez este pedido, ignore este e-mail: sua senha atual continua válida.</p>
      </div></div>"""
    enviar(destino, "NEXO — Redefinição de senha", texto, html)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Uso: python envio_email.py destino@exemplo.com")
        raise SystemExit(1)
    try:
        enviar(sys.argv[1], "NEXO — teste de e-mail", "Configuração SMTP do NEXO funcionando.")
        print("E-mail de teste enviado para", sys.argv[1])
    except ErroEmail as erro:
        print(erro)
        raise SystemExit(1) from erro


def enviar_confirmacao(destino, nome, link, validade_horas=24):
    """Envia o link de confirmação de endereço de e-mail."""
    nome_html = html_lib.escape(nome)
    link_html = html_lib.escape(link, quote=True)
    texto = (f"Olá, {nome}.\n\nConfirme seu endereço de e-mail para ativar seu acesso ao NEXO.\n"
             f"O link é válido por {validade_horas} horas e pode ser usado uma única vez:\n\n"
             f"{link}\n\nSe você não solicitou o cadastro, ignore esta mensagem.")
    html = f"""<div style="font-family:Arial,sans-serif;max-width:520px;color:#16202E">
      <div style="background:#0B1F3A;color:#fff;padding:18px 22px;border-radius:10px 10px 0 0;font-size:20px;letter-spacing:.14em;font-weight:700">NEXO</div>
      <div style="border:1px solid #E1E7EF;border-top:0;padding:22px;border-radius:0 0 10px 10px">
        <p>Olá, <b>{nome_html}</b>.</p>
        <p>Confirme seu endereço de e-mail para ativar seu acesso ao NEXO.</p>
        <p style="text-align:center;margin:26px 0"><a href="{link_html}" style="background:#1B5FA8;color:#fff;padding:12px 22px;border-radius:8px;text-decoration:none;font-weight:600">Confirmar e-mail</a></p>
        <p style="font-size:13px;color:#4A5A6E">O link vale por {validade_horas} horas e só pode ser usado uma vez.</p>
      </div></div>"""
    enviar(destino, "NEXO — Confirme seu e-mail", texto, html)


def enviar_codigo_admin(destino, nome, codigo, validade_minutos=10):
    """Envia o código de uso único para ativar o primeiro administrador."""
    nome_html = html_lib.escape(nome)
    texto = (f"Olá, {nome}.\\n\\nFoi solicitada a ativação do primeiro administrador do NEXO.\\n"
             f"Seu código de segurança é: {codigo}\\n"
             f"Ele expira em {validade_minutos} minutos e só funciona na sessão que solicitou o envio.\\n\\n"
             "Se você não solicitou essa ativação, ignore esta mensagem.\\nNEXO — Ponto de Conexão")
    html = f"""<div style="font-family:Arial,sans-serif;max-width:520px;color:#16202E">
      <div style="background:#0B1F3A;color:#fff;padding:18px 22px;border-radius:10px 10px 0 0;font-size:20px;letter-spacing:.14em;font-weight:700">NEXO</div>
      <div style="border:1px solid #E1E7EF;border-top:0;padding:22px;border-radius:0 0 10px 10px">
        <p>Olá, <b>{nome_html}</b>.</p><p>Foi solicitada a ativação do primeiro administrador do NEXO.</p>
        <p style="font-size:28px;font-weight:700;letter-spacing:8px;text-align:center;background:#F1F5F9;padding:18px;border-radius:8px">{codigo}</p>
        <p style="font-size:13px;color:#4A5A6E">O código expira em {validade_minutos} minutos e só funciona na sessão que solicitou o envio. Se não reconhece a solicitação, ignore esta mensagem.</p>
      </div></div>"""
    enviar(destino, "NEXO — Código de ativação do administrador", texto, html)


def enviar_codigo_convite(destino, codigo, cargo, validade_dias=7):
    """Envia um código individual para concluir um convite de acesso."""
    cargo_html = html_lib.escape(cargo)
    texto = (f"Você recebeu um convite para acessar o NEXO — Ponto de Conexão.\\n"
             f"Cargo concedido: {cargo}\\nCódigo: {codigo}\\n"
             f"O código expira em {validade_dias} dias e só pode ser utilizado uma vez.\\n"
             "Acesse a página de convite do NEXO e informe seu e-mail e este código.")
    html = f"""<div style="font-family:Arial,sans-serif;max-width:520px;color:#16202E">
      <div style="background:#0B1F3A;color:#fff;padding:18px 22px;border-radius:10px 10px 0 0;font-size:20px;letter-spacing:.14em;font-weight:700">NEXO</div>
      <div style="border:1px solid #E1E7EF;border-top:0;padding:22px;border-radius:0 0 10px 10px">
        <p>Você recebeu um convite para acessar o NEXO.</p><p>Cargo inicial: <b>{cargo_html}</b></p>
        <p style="font-size:28px;font-weight:700;letter-spacing:8px;text-align:center;background:#F1F5F9;padding:18px;border-radius:8px">{codigo}</p>
        <p style="font-size:13px;color:#4A5A6E">Código válido por {validade_dias} dias e de uso único. Informe-o junto ao seu e-mail na página de convite.</p>
      </div></div>"""
    enviar(destino, "NEXO — Código do convite de acesso", texto, html)
