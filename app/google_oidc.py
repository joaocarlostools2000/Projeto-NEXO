"""Google OpenID Connect com Authorization Code + PKCE (S256).

A validação do ID token é feita localmente com a chave pública RSA publicada
pelo Google. Nenhum token, segredo ou chave privada é persistido pelo módulo.
"""
from __future__ import annotations

import base64
import json
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa


class GoogleOIDCError(ValueError):
    """Erro seguro de configuração ou validação do login Google."""


def _b64url(texto: str) -> bytes:
    return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


def configuracao(raiz=None):
    from nucleo.configuracao import carregar_configuracao
    cfg = carregar_configuracao(raiz)
    client_id = str(cfg.get("GOOGLE_CLIENT_ID", "")).strip()
    client_secret = str(cfg.get("GOOGLE_CLIENT_SECRET", "")).strip()
    if not client_id or not client_secret:
        raise GoogleOIDCError("Login Google indisponível: configure GOOGLE_CLIENT_ID e GOOGLE_CLIENT_SECRET.")
    return {
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": str(cfg.get("GOOGLE_REDIRECT_URI", "")).strip(),
    }


def url_autorizacao(client_id, redirect_uri, state, nonce, verifier):
    import hashlib
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "nonce": nonce,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "prompt": "select_account",
    }
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params)


def _json_http(url, dados=None):
    corpo = urlencode(dados).encode("utf-8") if dados is not None else None
    req = Request(url, data=corpo, headers={"Content-Type": "application/x-www-form-urlencoded"} if corpo else {})
    try:
        with urlopen(req, timeout=12) as resposta:
            return json.loads(resposta.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, ValueError, OSError) as erro:
        raise GoogleOIDCError("Não foi possível concluir a comunicação segura com o Google.") from erro


def trocar_codigo(code, verifier, cfg, redirect_uri):
    resposta = _json_http("https://oauth2.googleapis.com/token", {
        "code": code,
        "client_id": cfg["client_id"],
        "client_secret": cfg["client_secret"],
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
        "code_verifier": verifier,
    })
    token = resposta.get("id_token")
    if not token:
        raise GoogleOIDCError("O Google não retornou um token de identidade válido.")
    return token


def validar_id_token(token, client_id, nonce):
    partes = str(token).split(".")
    if len(partes) != 3:
        raise GoogleOIDCError("Token de identidade malformado.")
    try:
        cabecalho = json.loads(_b64url(partes[0]))
        claims = json.loads(_b64url(partes[1]))
        assinatura = _b64url(partes[2])
    except (ValueError, TypeError) as erro:
        raise GoogleOIDCError("Token de identidade malformado.") from erro
    if not isinstance(cabecalho, dict) or not isinstance(claims, dict):
        raise GoogleOIDCError("Estrutura do token de identidade inválida.")
    if cabecalho.get("alg") != "RS256" or not cabecalho.get("kid"):
        raise GoogleOIDCError("Algoritmo de assinatura do token não aceito.")
    jwks = _json_http("https://www.googleapis.com/oauth2/v3/certs")
    chave = next((k for k in jwks.get("keys", []) if k.get("kid") == cabecalho["kid"]), None)
    if not chave or chave.get("kty") != "RSA":
        raise GoogleOIDCError("Chave pública de assinatura do Google não encontrada.")
    try:
        publico = rsa.RSAPublicNumbers(
            int.from_bytes(_b64url(chave["e"]), "big"),
            int.from_bytes(_b64url(chave["n"]), "big"),
        ).public_key()
        publico.verify(assinatura, (partes[0] + "." + partes[1]).encode("ascii"),
                       padding.PKCS1v15(), hashes.SHA256())
    except Exception as erro:
        raise GoogleOIDCError("A assinatura do token do Google não é válida.") from erro

    agora = int(time.time())
    emissor = claims.get("iss")
    audiencia = claims.get("aud")
    audiencias = audiencia if isinstance(audiencia, list) else [audiencia]
    if emissor not in ("https://accounts.google.com", "accounts.google.com"):
        raise GoogleOIDCError("Emissor do token não reconhecido.")
    if client_id not in audiencias:
        raise GoogleOIDCError("O token não foi emitido para esta aplicação.")
    if len(audiencias) > 1 and claims.get("azp") != client_id:
        raise GoogleOIDCError("Parte autorizada do token não corresponde à aplicação.")
    if not isinstance(claims.get("exp"), (int, float)) or claims["exp"] <= agora:
        raise GoogleOIDCError("O token de identidade expirou.")
    if claims.get("nbf") is not None and claims["nbf"] > agora:
        raise GoogleOIDCError("O token de identidade ainda não é válido.")
    if claims.get("iat", agora + 1) > agora + 60:
        raise GoogleOIDCError("Data de emissão do token inválida.")
    if claims.get("nonce") != nonce:
        raise GoogleOIDCError("A validação de segurança da sessão falhou.")
    email = str(claims.get("email", "")).strip().lower()
    if claims.get("email_verified") is not True or "@" not in email:
        raise GoogleOIDCError("O Google não confirmou o endereço de e-mail.")
    if not claims.get("sub"):
        raise GoogleOIDCError("Identificador Google ausente.")
    return {
        "sub": str(claims["sub"]),
        "email": email,
        "nome": str(claims.get("name") or email.split("@", 1)[0])[:160],
    }
