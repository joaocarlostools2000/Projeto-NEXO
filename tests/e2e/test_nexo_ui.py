"""Auditoria visual autenticada do NEXO, sem executar ações que alterem dados.

Credenciais devem ser fornecidas por variáveis de ambiente:
NEXO_E2E_LOGIN e NEXO_E2E_PASSWORD.
"""
import os
import re

import pytest
from playwright.sync_api import Page, expect


BASE_URL_PADRAO = "https://nexo-ponto-de-conexao.onrender.com"
PAGINAS_ADMIN = {
    "dashboard",
    "transacoes",
    "rede",
    "contas",
    "risco",
    "simulador",
    "historico",
    "relatorios",
    "arquitetura",
    "config",
    "importacao",
    "usuarios",
    "auditoria",
}


def test_login_e_navegacao_por_todas_as_areas_administrativas(page: Page):
    """Entra com conta de auditoria e percorre as áreas visíveis para Administrador."""
    base_url = os.getenv("NEXO_BASE_URL", BASE_URL_PADRAO).rstrip("/")
    identificador = os.getenv("NEXO_E2E_LOGIN", "").strip()
    senha = os.getenv("NEXO_E2E_PASSWORD", "")

    if not identificador or not senha:
        pytest.fail(
            "Configure NEXO_E2E_LOGIN e NEXO_E2E_PASSWORD nos Secrets do GitHub "
            "ou como variáveis de ambiente locais."
        )

    erros_javascript = []
    erros_servidor = []
    page.on("pageerror", lambda erro: erros_javascript.append(str(erro)))

    def registrar_resposta(response):
        if response.url.startswith(base_url) and response.status >= 500:
            erros_servidor.append(f"HTTP {response.status}: {response.url}")

    page.on("response", registrar_resposta)

    # Login em duas etapas conforme o fluxo real do NEXO.
    page.goto(f"{base_url}/login", wait_until="domcontentloaded")
    expect(page.locator("#docInput")).to_be_visible(timeout=20000)
    page.locator("#docInput").fill(identificador)
    page.locator('#etapa-documento button[type="submit"]').click()

    expect(page.locator("#etapa-senha")).to_be_visible(timeout=20000)
    page.locator("#senhaInput").fill(senha)
    page.locator('#etapa-senha button[type="submit"]').click()

    page.wait_for_url(re.compile(r".*/app/?(?:#.*)?$"), timeout=30000)
    expect(page.locator("#userCargo")).to_contain_text(
        "Administrador", timeout=30000
    )
    expect(page.locator("#sysStatus")).to_contain_text(
        "Backend Python conectado", timeout=30000
    )

    # Confirma que todas as páginas esperadas existem no HTML e percorre as abas.
    visitadas = set()
    for botao in page.locator("#nav button[data-page]").all():
        slug = botao.get_attribute("data-page")
        if not slug or not botao.is_visible():
            continue

        destino = page.locator(f"#page-{slug}")
        expect(destino, f"A aba '{slug}' não possui uma página correspondente.").to_have_count(1)

        botao.click()
        expect(
            destino,
            f"A navegação para a aba '{slug}' não ativou seu conteúdo.",
        ).to_have_class(re.compile(r"\bactive\b"), timeout=10000)
        visitadas.add(slug)

    faltantes = PAGINAS_ADMIN - visitadas
    assert not faltantes, (
        "O perfil Administrador não exibiu ou não permitiu navegar para: "
        + ", ".join(sorted(faltantes))
    )
    assert not erros_javascript, (
        "Erros JavaScript durante a navegação: " + " | ".join(erros_javascript)
    )
    assert not erros_servidor, (
        "Respostas HTTP 5xx durante a navegação: " + " | ".join(erros_servidor)
    )

    print("Áreas verificadas: " + ", ".join(sorted(visitadas)))
