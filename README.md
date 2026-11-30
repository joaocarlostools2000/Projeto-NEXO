# NEXO — Ponto de Conexão · Simulador web (protótipo acadêmico)

Aplicação web em Python para análise estrutural de redes de transações, com motor matemático
em NetworkX/NumPy, interface Flask e persistência SQLite ou MySQL/Aiven. A versão em refatoração
preserva o cálculo legado de grafos, Louvain, análise espectral, centralidades e score, e amplia
o sistema com priorização explicável de verificação humana, simulações, cenários, comparação,
importação de bases e relatórios.

> **Estado da refatoração:** o desenvolvimento acontece na branch `refatoracao/v1.0.1`.
> A branch `main` permanece preservada. Não faça merge antes da aprovação dos testes e da revisão
> final. Indicadores estruturais não detectam nem comprovam fraude; servem apenas para priorizar
> a verificação humana.

## Instalação em 1 clique (computador sem Python)

| Sistema | O que fazer |
|---|---|
| **Windows** | Extraia o zip e dê dois cliques em **`INSTALAR_WINDOWS.bat`** |
| **Linux Mint / Ubuntu** | No terminal, dentro da pasta: `bash instalar_linux.sh` |
| **macOS** | No Terminal, dentro da pasta: `bash instalar_mac.sh` |

O instalador baixa e instala o Python 3.12 só para o seu usuário, sem precisar de
administrador no Windows. Depois ele cria o ambiente, instala as bibliotecas, pede os dados
do administrador (só no primeiro uso) e abre o NEXO no navegador. Da segunda vez em diante,
use `iniciar.bat` ou `iniciar.sh`.

## Como rodar

**Primeira vez — 2 passos de configuração:**

1. **E-mail (confirmação de cadastro e recuperação de senha):** copie `config.exemplo.ini` para `config.ini` e preencha a seção `[smtp]`.
   Para Gmail use uma *senha de app* (https://myaccount.google.com/apppasswords). Teste com
   `python envio_email.py seu@email.com`.
2. **Administrador inicial local:** `python criar_admin.py` (pede CPF/CNPJ, nome, e-mail e senha).

### Acesso do administrador proprietário na Square Cloud

1. Nas variáveis de ambiente, configure `NEXO_ADMIN_EMAIL` com o Gmail confirmado da conta que será a proprietária do NEXO.
2. Configure o SMTP do Gmail: `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, `SMTP_SECURITY=starttls`, `SMTP_USER` com o mesmo Gmail e `SMTP_PASSWORD` com uma senha de app do Google. `SMTP_FROM` pode ser somente o endereço Gmail.
3. Entre no NEXO com a conta cadastrada usando exatamente esse Gmail.
4. Abra **Usuários e cargos**. A área **Acesso administrativo do proprietário** permite solicitar o código de 8 dígitos enviado ao Gmail e ativar o cargo de Administrador.
5. O código expira em 10 minutos, é de uso único e fica vinculado à sessão que o solicitou. A ativação do proprietário também funciona se outro administrador já existir.
6. Depois de ativar, as abas e permissões de administrador são liberadas. Na mesma tela, convide usuários por e-mail, selecione cargos, altere permissões e consulte a matriz de acesso.

A promoção só é autorizada para a conta cujo e-mail confirmado corresponde a `NEXO_ADMIN_EMAIL`, após validar o código enviado para esse endereço. Não use a senha normal do Gmail no SMTP; use uma senha de app.

**Atalho:** dê dois cliques em `iniciar.bat` (Windows) ou execute `./iniciar.sh` (Linux/Mac).
Depois abra **http://127.0.0.1:5000**.

**Manual:**

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    Linux/Mac: source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py          # simulador web → http://127.0.0.1:5000
python testar.py       # testes do backend e da API
python testar_login.py # testes de login, confirmação, recuperação, convites e permissões
python main.py         # (opcional) só gera saida/resultados_nexo.json
```

No Linux Mint o comando pode ser `python3`. Para parar o servidor: `Ctrl+C`.

## Estrutura

```
NEXO/
├── app.py                 Servidor Flask: site, login + API JSON (simulador)
├── app/google_oidc.py     Login Google OIDC com PKCE e validação de token
├── auth.py                Usuários, CPF/CNPJ, senhas, cargos, tokens e auditoria
├── db.py                  Conexão: MySQL/Aiven (SSL) ou SQLite local; esquemas das tabelas
├── banco/backup.py        Backup consistente SQLite/MySQL
├── migrar_mysql.py        Cria o banco no MySQL e exporta contas, transações e usuários
├── testar_mysql.py        Teste de integração no MySQL (banco temporário)
├── envio_email.py         Envio SMTP de confirmação e recuperação de senha
├── criar_admin.py         Cria/promove o administrador
├── config.exemplo.ini     Modelo de configuração (copiar para config.ini)
├── testar_login.py        Testes de login, confirmação, convites, backups e permissões
├── main.py                Backend matemático (grafos, matrizes, Louvain, espectral, score)
├── exportar_excel.py      Exporta o Excel para dados/*.csv
├── testar.py              Testes do backend e da API
├── dados/
│   ├── NEXO_Base_Transacoes.xlsx   base original (não é alterada)
│   ├── contas.csv                  40 contas
│   └── transacoes.csv              160 transações
│   └── nexo.db                     usuários (criado automaticamente)
├── templates/inicio.html  Página pública de apresentação
├── templates/index.html   Aplicação protegida e telas de análise
├── templates/login.html   Login, cadastro, confirmação e recuperação
├── templates/confirmar.html Confirmação do endereço de e-mail
├── templates/convite.html Aceite de convite administrativo
├── templates/google_pendente.html Cadastro inicial via Google
├── static/style.css       Estilos da interface
├── static/app.js          Aplicação web como ES Module
├── app/exportacao/comparacao.py Exportação de comparações em vários formatos
├── static/extra.js        Extensões da interface como ES Module
├── static/js/             Módulos ES: core, api, state, session, filtros, charts, dashboard, transacoes, contas, simulador, config, relatorios, detalhe-conta, administracao, risco, cenarios, importacao, configuracoes-extra, seguranca-conta, arquitetura, rede e grafo
└── prototipo_original.html  Protótipo estático, mantido como referência
```

Se a planilha mudar: `python exportar_excel.py` regenera os CSVs.

O frontend usa ES Modules nativos sem npm/bundler. Os módulos em `static/js/` separam utilitários (`core.js`), cliente HTTP (`api.js`), estado (`state.js`), sessão/permissões (`session.js`), classificação (`filtros.js`), gráficos (`charts.js`), dashboard (`dashboard.js`), tabelas de transações (`transacoes.js`), contas (`contas.js`), simulador (`simulador.js`) configurações (`config.js`), relatórios (`relatorios.js`), detalhe de conta (`detalhe-conta.js`), administração (`administracao.js`), indicadores de risco (`risco.js`), cenários e comparação (`cenarios.js`), importação (`importacao.js`), configurações avançadas e backups (`configuracoes-extra.js`), segurança da conta (`seguranca-conta.js`), arquitetura (`arquitetura.js`), orquestração da tela de rede (`rede.js`) e renderizador interativo (`grafo.js`). `app.js` e `extra.js` concentram a inicialização, roteamento e integração entre módulos.

## Navegação

| Tela | O que mostra |
|---|---|
| Dashboard | KPIs reais, volume diário, distribuição por status, top contas |
| Transações | 160 transações com busca, filtros, paginação e detalhe |
| Rede de transações | Grafo dirigido interativo (arrastar, zoom, cor por status/comunidade), padrões, comunidades Louvain, matrizes 40×40 (A, W, D, L, simétricas) e autovalores |
| Contas em análise | Ranking pelo Score com filtros |
| Detalhe da conta | Métricas, composição do score, entradas/saídas, volume semanal e histórico de verificação humana |
| Simulador | Inserir transação → validação bancária simulada → recálculo e tabela de impacto; simulações persistidas por usuário |
| Indicadores de risco | Dez regras explicáveis, evidências, pontuação configurável e aviso de verificação humana |
| Cenários e comparação | Salvar/restaurar cenários por usuário e comparar análises por membros das comunidades |
| Importação | Prévia de XLSX/CSV, mapeamento de colunas, anonimização e confirmação da troca da base |
| Relatórios | PDF, XLSX, CSV, DOCX, PPTX e JSON, com gráficos e tabelas |
| Arquitetura / Configurações | Fluxo do sistema, parâmetros de risco, preferências e modalidades bancárias fictícias |

O filtro de período (7/15/30 dias/base completa) **recalcula as métricas no backend**
apenas com as transações do período, contado a partir da data mais recente da base.

## Novos módulos da refatoração

- `nucleo/`: motor matemático, regras de risco, regras bancárias fictícias, comparação,
  importação, relatórios estruturados e resolução de configurações.
- `banco/`: conexão unificada, migrações versionadas, repositório, cache por assinatura SHA-256
  e backups.
- `app/`: servidor Flask e exportadores PDF/XLSX/CSV/DOCX/PPTX com importação sob demanda.
- `static/extra.js`: telas complementares de risco, cenários, importação, preferências e
  controles de sessão.
- Matrizes (n × n) são servidas por `/api/matrizes` sob demanda; o retorno padrão de
  `/api/resultados` não precisa carregar essas matrizes.

### Estado da implementação

A branch inclui login Google OIDC com PKCE (opcional), confirmação de e-mail para cadastros
públicos, convites administrativos, backups com acesso restrito e exportação de comparação
em PDF/XLSX/CSV/DOCX/PPTX/JSON. Esses fluxos exigem configuração própria de SMTP e, para
Google, credenciais OAuth do projeto. Os testes automatizados da branch passaram no GitHub Actions;
a validação final da interface, a configuração da conta Square Cloud e o teste do deploy ainda
precisam ser feitos no ambiente de hospedagem.

## Preparação para deploy na Square Cloud

O projeto já contém o manifesto `squarecloud.app`:
- `MAIN=app/__main__.py`
- `START=gunicorn --bind 0.0.0.0:$PORT --workers 1 --threads 4 app.server:app`
- `MEMORY=512`

A aplicação web usa Gunicorn em produção, em vez do servidor de desenvolvimento embutido do Flask. O comando mantém um worker e quatro threads para respeitar o limite de memória inicial; ajuste somente após medir o consumo real.

**Modo recomendado para este protótipo: planilha Excel + SQLite local.** A aplicação carrega automaticamente `dados/NEXO_Base_Transacoes.xlsx` como fonte principal de contas e transações. Se o arquivo não existir, usa os CSVs como fallback. A tela **Importação** permite enviar outro XLSX/CSV, revisar a prévia e confirmar a substituição; a base importada fica persistida no SQLite da aplicação. O botão **Restaurar planilha padrão** descarta a base importada e relê o XLSX que acompanha o projeto.

Para usar esse modo na Square Cloud, configure `NEXO_BANCO=local`. Não configure `DB_HOST` nem outras variáveis `DB_*`; se elas já existirem no painel, mantenha `NEXO_BANCO=local` para forçar SQLite. O SQLite guarda usuários, configurações, histórico e a base importada; a planilha continua sendo a fonte original distribuída com o código.

Antes de publicar, configure no painel da hospedagem as variáveis abaixo (não coloque credenciais no GitHub):

| Variável | Valor / finalidade |
|---|---|
| `NEXO_BANCO` | `local` para planilha Excel + SQLite (recomendado); `mysql` somente se optar por banco externo |
| `DB_HOST`, `DB_PORT` | Opcionais; não são necessários no modo local |
| `DB_USER`, `DB_PASSWORD`, `DB_NAME` | Opcionais; não são necessários no modo local |
| `DB_SSL_CA` | Opcional; não é necessário no modo local |
| `NEXO_SECRET_KEY` | Segredo aleatório estável com pelo menos 32 caracteres |
| `NEXO_URL_BASE` | URL pública HTTPS do NEXO, sem barra no final |
| `NEXO_COOKIE_SECURE` | `true` quando o domínio estiver servindo por HTTPS |
| `PORT` | Porta fornecida pela Square Cloud |

**Persistência:** a documentação atual da Square Cloud informa que o disco da aplicação persiste entre reinicializações e deploys. Mesmo com disco persistente, mantenha backups externos do SQLite (`dados/nexo.db`), pois ele guarda usuários, configurações e bases importadas. Para esta implantação, o Aiven não é necessário. Confirme também que o certificado CA do MySQL está disponível no caminho configurado. A inicialização executa as migrações do esquema; o banco MySQL precisa existir e o usuário precisa ter permissões para criar/alterar tabelas.

Configure também SMTP se for usar confirmação de e-mail, recuperação de senha ou convites. Google OAuth é opcional e exige cadastrar a URL pública de retorno `/auth/google/retorno`.

**Não publique** `.env`, `config.ini`, `ca.pem`, `dados/.chave_secreta` ou qualquer backup. Gere o segredo de sessão fora do repositório e mantenha o mesmo valor entre reinicializações e novas versões. Após o deploy, abra `https://SEU-DOMINIO/health`; a resposta esperada é `{"status":"ok","servico":"nexo"}`. Esse endpoint confirma que o processo web está ativo, mas não substitui a verificação da conexão com o banco. O deploy só deve ser feito depois de os testes do GitHub Actions passarem e de validar a conexão com o banco de produção.

## Fonte de dados por planilha Excel

- **Padrão:** `dados/NEXO_Base_Transacoes.xlsx`, com as abas `Contas` e `Transacoes`. O NEXO lê e valida a planilha ao iniciar; não altera o arquivo original.
- **Atualização pelo site:** em **Importação**, envie um XLSX ou CSV, confira os erros e a prévia e confirme a substituição. A base importada é guardada no SQLite local para continuar disponível após reiniciar a aplicação.
- **Restauração:** o botão **Restaurar planilha padrão** remove a base importada persistida e recarrega o XLSX distribuído com o projeto.
- **Fallback:** se o XLSX padrão não estiver presente, o backend usa `dados/contas.csv` e `dados/transacoes.csv`.
- **Hospedagem:** use `NEXO_BANCO=local` na Square Cloud. O diretório `dados/` precisa permanecer persistente; mantenha backups de `dados/nexo.db` e da planilha original.

O MySQL/Aiven continua disponível como opção avançada, mas não é necessário para o modo acima.

## Banco de dados MySQL no Aiven

### 1. Pegar os dados de conexão no Aiven
No [console.aiven.io](https://console.aiven.io), abra o serviço MySQL (status **Running**) e, na aba
**Overview → Connection information**, copie: **Host**, **Port**, **User** (`avnadmin`) e **Password**.
No mesmo quadro, clique em **CA certificate → Download** e salve o arquivo como **`dados/ca.pem`**.

### 2. Preencher o `config.ini`
**Jeito fácil:** rode `python configurar.py` e responda as perguntas. Ele cria o `config.ini`,
copia o `ca.pem` para `dados/`, testa a conexão e oferece rodar a migração. Ou, à mão:
```ini
[mysql]
host = mysql-nexo-seuprojeto.l.aivencloud.com
porta = 12345            ; o "Port" do Aiven, não é 3306
usuario = avnadmin
senha = (a senha do Aiven)
banco = nexo             ; será criado pelo script
ssl_ca = dados/ca.pem
```

### 3. Criar o banco e exportar os dados
```bash
python migrar_mysql.py
```
O script conecta com SSL, cria o banco `nexo` e as tabelas, envia as **40 contas e 160 transações**
(validadas pelo `main.py`), copia os usuários do SQLite local (as senhas continuam com hash) e confere
contagens e volume. Pode ser executado de novo sem duplicar. Use `--recriar` para recarregar do zero.

### 4. Usar
`python app.py` (ou `iniciar.bat`/`iniciar.sh`). Com o `[mysql]` preenchido, **tudo** vem do Aiven:
dados de análise, login, cadastro, recuperação de senha, cargos e auditoria. O grupo inteiro passa a
compartilhar os mesmos usuários. Cada pessoa só precisa do mesmo `config.ini` e do `ca.pem`, enviados
por um canal privado e **nunca pelo GitHub**.

| Tabela | Conteúdo |
|---|---|
| `contas` | id_conta (PK), tipo_titular, data_abertura (tipos da aba Dicionario_Dados) |
| `transacoes` | id_transacao (PK), conta_origem/destino (FK → contas), valor DECIMAL(12,2), data, hora, tipo |
| `usuarios` | CPF/CNPJ (único), nome, e-mail (único), hash da senha, cargo, bloqueio, último login |
| `tokens_recuperacao` | hash SHA-256 do link de recuperação, validade, uso único |
| `auditoria` | eventos de acesso (login, falhas, cadastro, recuperação, mudanças de cargo) |

**Testes:** `python testar_mysql.py` cria um banco temporário `nexo_teste` no Aiven, testa tudo e o
apaga. Os testes `testar.py` e `testar_login.py` sempre usam o modo local e nunca tocam no banco real.

**Observações:**
- Sem a seção `[mysql]` (com o `host` vazio), o sistema volta ao modo local (CSV + SQLite).
- Transações do **simulador** continuam só na memória do servidor e não são gravadas no MySQL, para
  não alterar a base oficial do grupo.
- Alterações feitas direto no MySQL (ex.: pelo DBeaver) aparecem após reiniciar o `app.py`.
- O plano gratuito do Aiven desliga o serviço quando fica parado; se der "servidor inacessível",
  confira no console se ele está **Running**.

## Login e permissões

**Fluxo:** o usuário informa o CPF ou CNPJ (com máscara e validação dos dígitos verificadores).
O sistema consulta o banco: se houver cadastro, pede a senha; se não houver, abre o cadastro
(nome, e-mail, senha e confirmação). Novos cadastros entram como **Visualizador**.

**Esqueci minha senha:** envia ao e-mail cadastrado um link válido por 30 minutos e de uso único.
Um novo pedido invalida o anterior, e só é permitido 1 pedido por minuto.

| Permissão | Administrador | Analista | Auditor | Visualizador |
|---|:-:|:-:|:-:|:-:|
| Dashboard, transações, rede, contas | ✓ | ✓ | ✓ | ✓ |
| Relatórios e exportar JSON | ✓ | ✓ | ✓ | — |
| Simulador | ✓ | ✓ | — | — |
| Configurações | ✓ | ✓ | — | — |
| Auditoria de acessos | ✓ | — | ✓ | — |
| Usuários e cargos | ✓ | — | — | — |

As permissões são verificadas **no servidor** em cada pedido; a interface apenas esconde o que
o cargo não pode usar. Mudanças de cargo ou desativação valem imediatamente.

**Segurança aplicada:** senhas com hash (scrypt via Werkzeug, nunca em texto puro); bloqueio
de 15 min após 5 senhas erradas; token de recuperação guardado só como hash SHA-256; sessão
de 8 h em cookie HttpOnly/SameSite; cabeçalho anti-CSRF nos pedidos que alteram dados;
o sistema não permite ficar sem administrador ativo; trilha de auditoria de todos os acessos.

**Limitação conhecida (pedida no fluxo):** a tela de login informa se o CPF/CNPJ tem cadastro,
o que permite descobrir quem é usuário. Em produção, o recomendado é pedir documento e senha
juntos e responder sempre "usuário ou senha inválidos". Também é necessário HTTPS.

## API

| Método | Rota | Uso |
|---|---|---|
| GET | `/health` | Verificação pública de disponibilidade do processo web |
| POST | `/auth/verificar`, `/auth/entrar`, `/auth/cadastrar`, `/auth/sair` | Login e cadastro |
| POST | `/auth/esqueci`, `/auth/redefinir` | Recuperação de senha por e-mail |
| GET/PATCH | `/api/usuarios`, `/api/usuarios/<id>` | Gestão de cargos (Administrador) |
| GET | `/api/auditoria` | Trilha de auditoria (Administrador, Auditor) |
| GET | `/api/resultados?dias=N` | Todos os resultados (`dias=0` = base completa) |
| POST | `/api/transacoes` | Simula transação `{de, para, valor, data, hora, tipo}`; devolve o impacto |
| DELETE | `/api/transacoes/<id>` | Desfaz uma transação simulada (a base original é protegida) |
| POST | `/api/simulacao/restaurar` | Remove todas as simuladas |
| GET | `/api/exportar?dias=N` | Baixa o JSON completo |

Transações simuladas recebem IDs `S0001`, `S0002`…, passam pela mesma validação do
backend e ficam **apenas em memória**: os CSVs e o Excel nunca são alterados, e reiniciar
o servidor volta à base original.

## Ajustes feitos no backend (`main.py`)

- `gerar_resultados()` foi dividida em `validar_dados()` + `calcular()`, que funcionam em memória (necessário para o simulador). `python main.py` continua gerando o mesmo JSON.
- Validação de **hora** e bloqueio de origem = destino (antes não eram verificados).
- IDs de conta passam a ser normalizados (`strip`) de forma consistente entre validação e grafo.
- `calcular()` não altera mais as listas recebidas (antes removia `centavos` das transações originais).
- Modularidade protegida contra rede sem arestas (períodos curtos).

A matemática não mudou: `testar.py` confirma os mesmos valores (C025 etc.).

## Score e limites: NÃO definitivos

Pesos de teste do guia matemático: degree 0,15; betweenness 0,25; closeness 0,10;
flow 0,25; imbalance 0,25, com normalização **min-max** entre as contas (0–100).
Limiares 45 (**Em análise**) e 70 (**Alta relevância**) são provisórios; em
Configurações é possível testá-los na interface.

Como o score é min-max, uma transação simulada grande pode **reduzir** o score de outras
contas (o máximo da rede muda e todas são reescaladas). O simulador mostra isso.

## Observações

- Louvain encontra **9 comunidades** (modularidade ≈ 0,771); a rede tem **3 componentes conexas**, por isso λ₂ = 0. A conta **C040 não tem transações** na base.
- O status de cada transação herda a maior classificação das duas contas; não indica irregularidade.
- **Não confundir relevância estrutural com detecção de fraude.**
- Para MySQL no futuro: substituir `carregar_dados()` por uma consulta equivalente.

## Não roda em outro computador? (trabalho em grupo)

Rode primeiro: **`python diagnostico.py`**. Ele aponta o problema e a correção.

| Sintoma | Causa | Solução |
|---|---|---|
| Erro estranho no `.venv`, "No Python at ...", "cannot execute" | A pasta `.venv` foi copiada de outro PC (pen drive, OneDrive, zip). Ela só funciona na máquina onde foi criada | Apague `.venv`. O `iniciar.bat`/`iniciar.sh` agora detecta e recria sozinho |
| `'python' não é reconhecido` ou abre a Microsoft Store | Python não instalado ou fora do PATH | Instale o Python 3.10+ marcando **"Add python.exe to PATH"** |
| `ensurepip is not available` (Linux Mint) | Falta o pacote de venv | `sudo apt install python3-venv python3-pip` |
| `No module named flask/networkx` | Bibliotecas não instaladas neste PC | `python -m pip install -r requirements.txt` |
| `pip` falha / timeout | Sem internet ou proxy da rede | Instale em outra rede ou configure o proxy |
| "CPF/CNPJ não cadastrado" com usuário criado na faculdade | O banco `dados/nexo.db` é **local** de cada computador e não vai para o GitHub | `python criar_admin.py` em cada PC (ou copie o `nexo.db`) |
| "Esqueci minha senha" dá erro de e-mail | `config.ini` não é compartilhado (contém senha) | Copie `config.exemplo.ini` para `config.ini` e preencha |
| `Address already in use` / porta 5000 | Outro NEXO aberto, ou o AirPlay no macOS | O app agora usa a próxima porta livre e mostra o endereço |
| Página em branco ou sem estilo | Abriu `templates/index.html` direto no navegador | Sempre rode `python app.py` e acesse pelo endereço `http://127.0.0.1:...` |
| Tela antiga depois de atualizar o código | Cache do navegador | `Ctrl+F5` |
| `app.py não encontrado` ao clicar no .bat | Rodou de dentro do zip | Extraia o zip inteiro antes |
| Erro ao ler a base de dados | CSV aberto e salvo no Excel (muda separador/formato) | `python exportar_excel.py` regenera os CSVs |

**O que cada pessoa do grupo tem localmente (não vai no GitHub/zip):** `.venv/`, `config.ini`,
`dados/ca.pem`, `dados/nexo.db` e `dados/.chave_secreta`. Todo o resto é compartilhado.

## Acesso público, área autenticada e convites

- A página pública de apresentação fica em `/`.
- A área de análise fica em `/app` e exige sessão autenticada.
- O acesso administrativo permite criar, listar e revogar convites em `/api/convites`.
- Convites são enviados pelo SMTP configurado, expiram em 7 dias e armazenam somente o hash do token.
- O destinatário conclui o cadastro em `/convite?token=...`; o cargo é atribuído pelo convite, não por um campo livre do formulário.
- O convite é de uso único. A administração e a aceitação são registradas na trilha de auditoria.

## Endpoints de convite

| Método | Rota | Permissão |
|---|---|---|
| GET | `/api/convites` | Administrador |
| POST | `/api/convites` | Administrador |
| DELETE | `/api/convites/<id>` | Administrador |
| GET | `/auth/convite?token=...` | Público, token obrigatório |
| POST | `/auth/convite/aceitar` | Público, token obrigatório |

Para o envio, configure SMTP em `.env` ou na seção `[smtp]` de `config.ini`. Se o SMTP não estiver configurado ou falhar, o convite não fica ativo no banco.

## Login com Google (opcional)

O login externo utiliza OpenID Connect, Authorization Code e PKCE com desafio S256. O ID token é validado localmente com a chave pública RSA do Google (assinatura, emissor, audiência, expiração, nonce e e-mail verificado).

Para habilitar:
1. Crie um cliente OAuth 2.0 do tipo aplicação Web no Google Cloud Console.
2. Cadastre como URI de redirecionamento autorizada `https://SEU-DOMINIO/auth/google/retorno`.
3. Configure `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` e `GOOGLE_REDIRECT_URI` no ambiente ou na seção `[google]` do `config.ini`.
4. Reinicie a aplicação. Sem essas credenciais, o botão de login Google não aparece.

Na primeira autenticação, se o e-mail verificado ainda não estiver cadastrado, o usuário conclui o cadastro informando CPF/CNPJ e recebe o perfil Visualizador. Identidades Google são vinculadas pelo identificador imutável `sub`, não apenas pelo nome exibido.

## Backups

Administradores podem criar e baixar backups pela tela **Configurações** ou pela API:
- `GET /api/backups`: lista backups disponíveis.
- `POST /api/backups`: cria um backup consistente.
- `GET /api/backups/<nome>`: baixa um arquivo previamente criado.

No modo SQLite, o backup utiliza a API de cópia do próprio SQLite. No modo MySQL, gera um dump SQL com estrutura e registros, usando uma transação consistente. Os arquivos ficam em `dados/backups/`, não são enviados ao Git e exigem permissão administrativa para download.


### Confirmação de e-mail

Novos cadastros públicos ficam pendentes até a confirmação do endereço. O link tem validade
de 24 horas, uso único e token armazenado somente como hash. O sistema limita reenvios e
registra os eventos na auditoria. Convites administrativos e e-mails Google já verificados
são tratados como endereços confirmados.
