# Auditoria autenticada do NEXO com Playwright

Este teste abre o NEXO publicado, autentica uma conta de auditoria e percorre as áreas disponíveis ao cargo **Administrador**. Ele verifica a presença das páginas, a navegação, erros JavaScript e respostas HTTP 5xx.

## Preparação única

1. Crie uma conta exclusiva para testes no NEXO. Não use sua conta pessoal.
2. Atribua a essa conta o cargo **Administrador** pelo painel de usuários do NEXO.
3. No GitHub, abra **Settings → Secrets and variables → Actions → New repository secret**.
4. Cadastre:
   - `NEXO_E2E_LOGIN`: e-mail ou CPF/CNPJ da conta de testes.
   - `NEXO_E2E_PASSWORD`: senha dessa conta de testes.

Não coloque credenciais em arquivos, commits, mensagens ou no código do teste. O workflow não imprime os valores dos Secrets.

## Executar

1. Abra a aba **Actions** do repositório.
2. Selecione **Auditoria E2E do NEXO**.
3. Clique em **Run workflow** e confirme.

O resultado aparece no próprio GitHub Actions, com a lista de abas verificadas ou o erro encontrado.

## Execução local (opcional)

Instale as dependências de `requirements-e2e.txt`, instale o Chromium do Playwright e defina as variáveis `NEXO_BASE_URL`, `NEXO_E2E_LOGIN` e `NEXO_E2E_PASSWORD` no ambiente local antes de executar:

```bash
python -m pip install -r requirements.txt -r requirements-e2e.txt
python -m playwright install chromium
pytest -v -s tests/e2e/test_nexo_ui.py
```

## Segurança e limites

- O teste só navega pelas páginas e faz requisições de leitura depois do login; não cria transações, não importa arquivos, não altera regras e não muda usuários.
- O próprio login atualiza o último acesso e registra um evento de autenticação na auditoria do NEXO.
- Use uma conta de testes com cargo Administrador para validar todas as áreas. A senha fica armazenada somente nos Secrets do GitHub.
- O teste não salva cookies, tokens, estado de sessão, screenshots ou vídeos como artefatos.
- Este é um teste de navegação e carregamento. Não substitui testes funcionais específicos de cada botão ou validação matemática.
