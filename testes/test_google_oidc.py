"""Testes locais do OpenID Connect Google: PKCE e validação criptográfica."""
import base64
import hashlib
import json
import time
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

import app.google_oidc as google_oidc


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def b64int(valor):
    return b64(valor.to_bytes((valor.bit_length() + 7) // 8, "big"))


class TestGoogleOIDC(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        pub = cls.chave.public_key().public_numbers()
        cls.jwk = {"kty": "RSA", "kid": "teste-kid", "alg": "RS256",
                   "n": b64int(pub.n), "e": b64int(pub.e)}

    def token(self, **alteracoes):
        claims = {
            "iss": "https://accounts.google.com",
            "aud": "nexo-client-id",
            "sub": "google-sub-123",
            "email": "pessoa@example.test",
            "email_verified": True,
            "name": "Pessoa Teste",
            "nonce": "nonce-correto",
            "iat": int(time.time()),
            "exp": int(time.time()) + 300,
        }
        claims.update(alteracoes)
        header = {"alg": "RS256", "kid": "teste-kid", "typ": "JWT"}
        cab = b64(json.dumps(header, separators=(",", ":")).encode())
        corpo = b64(json.dumps(claims, separators=(",", ":")).encode())
        assinado = f"{cab}.{corpo}".encode("ascii")
        assinatura = self.chave.sign(assinado, padding.PKCS1v15(), hashes.SHA256())
        return f"{cab}.{corpo}.{b64(assinatura)}"

    def validar_com_jwks_mockado(self, token, nonce="nonce-correto"):
        with patch.object(google_oidc, "_json_http", return_value={"keys": [self.jwk]}):
            return google_oidc.validar_id_token(token, "nexo-client-id", nonce)

    def test_validacao_assinatura_claims_e_email(self):
        identidade = self.validar_com_jwks_mockado(self.token())
        self.assertEqual(identidade["sub"], "google-sub-123")
        self.assertEqual(identidade["email"], "pessoa@example.test")
        self.assertEqual(identidade["nome"], "Pessoa Teste")

    def test_nonce_incorreto_e_rejeitado(self):
        with self.assertRaises(google_oidc.GoogleOIDCError):
            self.validar_com_jwks_mockado(self.token(), nonce="outro-nonce")

    def test_token_expirado_e_rejeitado(self):
        with self.assertRaises(google_oidc.GoogleOIDCError):
            self.validar_com_jwks_mockado(self.token(exp=int(time.time()) - 1))

    def test_email_nao_verificado_e_rejeitado(self):
        with self.assertRaises(google_oidc.GoogleOIDCError):
            self.validar_com_jwks_mockado(self.token(email_verified=False))

    def test_audiencia_incorreta_e_rejeitada(self):
        with self.assertRaises(google_oidc.GoogleOIDCError):
            self.validar_com_jwks_mockado(self.token(aud="outro-client-id"))

    def test_pkce_usa_s256(self):
        verifier = "verificador-de-teste-com-entropia-suficiente"
        url = google_oidc.url_autorizacao(
            "nexo-client-id", "https://nexo.example/auth/google/retorno",
            "estado", "nonce", verifier
        )
        params = parse_qs(urlparse(url).query)
        esperado = b64(hashlib.sha256(verifier.encode("ascii")).digest())
        self.assertEqual(params["code_challenge_method"], ["S256"])
        self.assertEqual(params["code_challenge"], [esperado])
        self.assertEqual(params["state"], ["estado"])
        self.assertEqual(params["nonce"], ["nonce"])


if __name__ == "__main__":
    unittest.main()
