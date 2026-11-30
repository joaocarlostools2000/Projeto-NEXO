/* =========================================================
   NEXO — interface web (ES Module)
   ========================================================= */
import {esc, fmtBRL, fmtNum, fmtData, paraData, classeStatus, pill,
        corCom} from "./js/core.js";
import {criarApi} from "./js/api.js";
import {estado} from "./js/state.js";
import {criarSessao, PERMISSAO_PAGINA} from "./js/session.js";
import {classificarDados} from "./js/filtros.js";
import {charts} from "./js/charts.js";
import {dashboard} from "./js/dashboard.js";
import {criarTransacoes} from "./js/transacoes.js";
import {criarContas} from "./js/contas.js";
import {criarSimulador} from "./js/simulador.js";
import {criarConfig} from "./js/config.js";
import {criarRelatorios} from "./js/relatorios.js";
import {criarDetalheConta} from "./js/detalhe-conta.js";
import {criarAdministracao} from "./js/administracao.js";
import {criarArquitetura} from "./js/arquitetura.js";
import {criarRede} from "./js/rede.js";

const NEXO = (() => {
"use strict";
const el = id => document.getElementById(id);

const ui = {
  modal(titulo, html){ el("modalTitle").textContent = titulo; el("modalBody").innerHTML = html; el("overlay").classList.add("open"); },
  closeModal(){ el("overlay").classList.remove("open"); },
  drawer(titulo, html){ el("drawerTitle").textContent = titulo; el("drawerBody").innerHTML = html; el("drawer").classList.add("open"); },
  closeDrawer(){ el("drawer").classList.remove("open"); },
  toast(msg, erro=false){
    const t = el("toast"); t.innerHTML = msg; t.classList.toggle("erro", erro); t.classList.add("on");
    clearTimeout(ui._t); ui._t = setTimeout(()=>t.classList.remove("on"), erro ? 5000 : 3800);
  }
};

/* ---------------------------------------------------------
   2. API E ESTADO
   --------------------------------------------------------- */
const api = criarApi({
  carregando: ativo => el("loading").classList.toggle("on", ativo),
  aoNaoAutorizado: () => { location.href = "/login"; }
});

const {pode, carregarUsuario} = criarSessao({api, estado, el});

async function carregar(){
  const params = new URLSearchParams({dias:String(estado.periodo)});
  if(estado.filtroInicio) params.set("inicio", estado.filtroInicio);
  if(estado.filtroFim) params.set("fim", estado.filtroFim);
  const dados = await api(`/api/resultados?${params.toString()}`);
  estado.dados = dados;
  const faixa = dados.simulacao?.periodo_disponivel;
  if (faixa && el("dateRangeInfo")) {
    el("dateRangeInfo").textContent = `Base: ${fmtData(faixa.inicio)} a ${fmtData(faixa.fim)} · ${faixa.total_transacoes} transações`;
  }
  const semTransacoesNoPeriodo = !!(estado.filtroInicio || estado.filtroFim) && dados.transacoes.length === 0;
  if (el("dateFilterMessage")) {
    el("dateFilterMessage").hidden = !semTransacoesNoPeriodo;
    el("dateFilterMessage").textContent = semTransacoesNoPeriodo
      ? `Nenhuma transação encontrada no intervalo selecionado. A base carregada contém dados de ${faixa ? fmtData(faixa.inicio)+" a "+fmtData(faixa.fim) : "outro período"}. Ajuste as datas ou importe uma base que cubra o período desejado.`
      : "";
  }
  estado.matrizes = null;
  estado.espectral = dados.espectral;
  estado.porId = Object.fromEntries(dados.contas.map(c=>[c.id,c]));
  const ref = paraData(dados.simulacao.data_referencia);
  dados.transacoes.forEach(t => { t.dias = Math.round((ref - paraData(t.data))/86400000); });
  classificarDados(estado);
  el("sysStatus").textContent = `Backend Python conectado · ${dados.simulacao.transacoes_simuladas} simulada(s)`;
  el("baseLabel").textContent = `referência ${fmtData(dados.simulacao.data_referencia)} · ${dados.dashboard.total_contas} contas`;
  const bancos=[...new Set(Object.values(dados.bancario?.instituicoes||{}))].sort();
  const atualizado=dados.simulacao.atualizado_em ? new Date(dados.simulacao.atualizado_em).toLocaleString("pt-BR",{dateStyle:"short",timeStyle:"short"}) : "horário indisponível";
  el("simulationLabel").textContent = `Atualizado em ${atualizado} · Instituições fictícias: ${bancos.join(", ")||"não atribuídas"}`;
  renderTudo();
}

function renderTudo(){
  dashboard.render(); transacoes.init(); rede.atualizar(); contas.init();
  simulador.render(); config.render();
  if(document.querySelector("#page-conta.active") && detalheConta.atual) detalheConta.render(detalheConta.atual);
}

/* ---------------------------------------------------------
   3. GRÁFICOS EM SVG (sem dependências externas)
   --------------------------------------------------------- */
/* ---------------------------------------------------------
   4. DASHBOARD
   --------------------------------------------------------- */
/* ---------------------------------------------------------
   5. TRANSAÇÕES
   --------------------------------------------------------- */
const transacoes = criarTransacoes(ui);

/* ---------------------------------------------------------
   6. REDE DE TRANSAÇÕES (layout de forças animado + SVG)
   --------------------------------------------------------- */
const rede = criarRede({el, estado, ui, api, charts, fmtNum, fmtBRL, esc, pill, corCom});

/* ---------------------------------------------------------
   7. CONTAS EM ANÁLISE
   --------------------------------------------------------- */
const contas = criarContas();

/* ---------------------------------------------------------
   8. DETALHE DA CONTA
   --------------------------------------------------------- */
const detalheConta = criarDetalheConta({estado, charts, fmtData, fmtBRL, fmtNum, esc, pill, request: api, ui, pode});

/* ---------------------------------------------------------
   9. SIMULADOR
   --------------------------------------------------------- */
const simulador = criarSimulador({api,ui,dashboard,rede,contas,transacoes,irPara,pode,esc});

/* ---------------------------------------------------------
   10. RELATÓRIOS E ARQUITETURA
   --------------------------------------------------------- */
const relatorios = criarRelatorios({el, estado, fmtNum, fmtBRL, esc, pill, ui, api});

const arquitetura = criarArquitetura({el});

/* ---------------------------------------------------------
   11. CONFIGURAÇÕES
   --------------------------------------------------------- */
const config = criarConfig({dashboard,contas,transacoes,rede});

/* ---------------------------------------------------------
   12. USUÁRIOS E AUDITORIA (administração)
   --------------------------------------------------------- */
const fmtDataHora = iso => iso ? new Date(iso).toLocaleString("pt-BR",{dateStyle:"short",timeStyle:"short"}) : "—";

const {usuarios, auditoria} = criarAdministracao({el, estado, esc, fmtDataHora, api, pode, ui});

/* ---------------------------------------------------------
   13. ROTEADOR E EVENTOS GLOBAIS
   --------------------------------------------------------- */
const titulos = {
  dashboard:"Visão geral", transacoes:"Transações", rede:"Rede de transações",
  contas:"Contas em análise", conta:"Detalhes da conta", simulador:"Simulador de transações",
  risco:"Indicadores de risco", historico:"Cenários e comparação", importacao:"Importar base",
  relatorios:"Relatórios", arquitetura:"Arquitetura do sistema", config:"Configurações",
  usuarios:"Usuários e cargos", auditoria:"Auditoria de acessos"
};

function irPara(pagina, param){
  if(!titulos[pagina]) pagina = "dashboard";
  const perm = PERMISSAO_PAGINA[pagina];
  const acessoProprietario = pagina === "usuarios" && !!estado.podeReivindicarAdmin;
  if(perm && !pode(perm) && !acessoProprietario){
    ui.toast(`O cargo ${estado.usuario.cargo_nome} não tem acesso a esta tela.`, true);
    pagina = "dashboard";
  }
  if(pagina==="usuarios") usuarios.carregar();
  if(pagina==="auditoria") auditoria.carregar();
  window.dispatchEvent(new CustomEvent("nexo:page", {detail: pagina}));
  document.querySelectorAll(".page").forEach(p=>p.classList.remove("active"));
  el("page-"+pagina).classList.add("active");
  el("pageTitle").textContent = titulos[pagina];
  document.querySelectorAll("#nav button").forEach(b=>b.classList.toggle("active", b.dataset.page===pagina));
  if(pagina==="conta" && estado.porId[param]) detalheConta.render(param);
  if(pagina==="rede") rede.abrir();
  el("sidebar").classList.remove("open");
  const hash = pagina==="conta" ? `#conta/${param}` : `#${pagina}`;
  if(location.hash !== hash) history.pushState(null, "", hash);
  window.scrollTo({top:0, behavior:"instant"});
}

function rotaAtual(){
  const [pagina, param] = location.hash.slice(1).split("/");
  irPara(pagina || "dashboard", param);
}

async function verificarEstadoAdministrador(){
  const painel=el("adminBootstrap");
  try{
    const r=await api("/auth/estado-administracao");
    estado.podeReivindicarAdmin=!!(r.bootstrap_disponivel && (!r.email_configurado || r.email_correspondente));
    painel.hidden=!r.bootstrap_disponivel || !estado.podeReivindicarAdmin;
    el("usuariosAdminConteudo").hidden=!pode("gerenciar_usuarios");
    const botaoUsuarios=document.querySelector('#nav button[data-page="usuarios"]');
    if(botaoUsuarios) botaoUsuarios.hidden=!pode("gerenciar_usuarios") && !estado.podeReivindicarAdmin;
    el("navAdmin").hidden=!pode("gerenciar_usuarios") && !pode("ver_auditoria") && !estado.podeReivindicarAdmin;
    el("bootstrapAdminSolicitar").disabled=!(r.email_configurado && r.email_compativel && r.smtp_configurado);
    el("bootstrapAdminCodigo").disabled=true;
    el("bootstrapAdminSubmit").disabled=true;
    el("adminBootstrapInfo").textContent=!r.email_configurado
      ? "Falta configurar NEXO_ADMIN_EMAIL na Square Cloud. Informe o Gmail que será o proprietário do NEXO."
      : !r.email_compativel
        ? (r.email_correspondente
          ? "O Gmail proprietário corresponde à sua conta, mas ainda não foi confirmado. Confirme o endereço de e-mail antes de solicitar o código."
          : "Entre com a conta cujo e-mail é exatamente o Gmail definido em NEXO_ADMIN_EMAIL.")
        : !r.smtp_configurado
          ? "O Gmail proprietário foi reconhecido, mas faltam variáveis SMTP. Confira SMTP_HOST, SMTP_PORT, SMTP_USER e SMTP_PASSWORD na Square Cloud."
          : "Sua conta corresponde ao Gmail proprietário. Enviaremos um código de segurança para confirmar seu acesso de administrador.";
    el("adminBootstrapHelp").textContent="O código vai para NEXO_ADMIN_EMAIL, expira em 10 minutos e só funciona na sessão que o solicitou. Esta ativação também funciona se já existir outro administrador.";
  }catch(err){
    estado.podeReivindicarAdmin=false;
    painel.hidden=true;
    el("usuariosAdminConteudo").hidden=!pode("gerenciar_usuarios");
    const botaoUsuarios=document.querySelector('#nav button[data-page="usuarios"]');
    if(botaoUsuarios) botaoUsuarios.hidden=!pode("gerenciar_usuarios");
    el("navAdmin").hidden=!pode("gerenciar_usuarios") && !pode("ver_auditoria");
    el("bootstrapAdminSolicitar").disabled=true;
    el("adminBootstrapInfo").textContent="Não foi possível consultar o estado do acesso administrativo: "+err.message;
  }
}

async function init(){
  el("overlay").addEventListener("click", e => { if(e.target.id==="overlay") ui.closeModal(); });
  document.addEventListener("keydown", e => { if(e.key==="Escape"){ ui.closeModal(); ui.closeDrawer(); } });
  relatorios.init(); arquitetura.init(); config.init(); simulador.init();

  el("nav").addEventListener("click", e=>{
    const b = e.target.closest("button[data-page]"); if(b) irPara(b.dataset.page);
  });
  const filtrosPainel=el("filtrosPainel");
  const atualizarResumoFiltros=()=>{
    const qtd=Number(!!estado.filtroInicio)+Number(!!estado.filtroFim)+Number(!!el("fComunidade").value);
    el("filtrosQtd").textContent=String(qtd);
    el("filtrosAviso").textContent=qtd
      ? "Filtros ativos: "+(estado.filtroInicio||"sem início")+" até "+(estado.filtroFim||"sem fim")+
        (el("fComunidade").value?" · comunidade "+el("fComunidade").value:"")+
        ". Datas afetam a análise; comunidade afeta o ranking."
      : "Nenhum filtro avançado ativo. A comunidade filtra somente o ranking de contas.";
  };
  el("btnFiltros").addEventListener("click",()=>{
    filtrosPainel.hidden=!filtrosPainel.hidden;
    el("btnFiltros").setAttribute("aria-expanded",String(!filtrosPainel.hidden));
    if(!filtrosPainel.hidden){
      el("fIni").value=estado.filtroInicio||"";
      el("fFim").value=estado.filtroFim||"";
      el("fComunidade").innerHTML='<option value="">Todas</option>'+estado.dados.comunidades.map(c=>'<option value="'+c.id+'">Comunidade '+c.id+'</option>').join("");
      el("fComunidade").value=el("fCom").value||"";
      atualizarResumoFiltros();
    }
  });
  el("formFiltros").addEventListener("submit",async e=>{
    e.preventDefault();el("fErro").textContent="";
    const ini=el("fIni").value,fim=el("fFim").value;
    if(ini&&fim&&ini>fim){el("fErro").textContent="A data inicial não pode ser posterior à data final.";return;}
    estado.filtroInicio=ini;estado.filtroFim=fim;
    estado.periodo=(ini||fim)?0:Number(el("periodSelect").value);
    if(ini||fim)el("periodSelect").value="0";
    el("periodStart").value=ini;el("periodEnd").value=fim;
    el("fCom").value=el("fComunidade").value;
    try{await carregar();contas.render();atualizarRotuloPeriodo();atualizarResumoFiltros();}
    catch(err){el("fErro").textContent=err.message;}
  });
  el("filtrosPainel").addEventListener("click",e=>{
    const atalho=e.target.closest("[data-atalho]");
    if(atalho){
      estado.periodo=Number(atalho.dataset.atalho);estado.filtroInicio=estado.filtroFim="";
      el("periodSelect").value=String(estado.periodo);el("periodStart").value=el("periodEnd").value="";
      el("fIni").value=el("fFim").value="";atualizarRotuloPeriodo();atualizarResumoFiltros();
      el("formFiltros").requestSubmit();
    }
    const inicio=e.target.closest("[data-ini]");
    if(inicio){
      const hoje=new Date(),mes=String(hoje.getMonth()+1).padStart(2,"0");
      el("fIni").value=hoje.getFullYear()+"-"+mes+"-01";el("fFim").value=hoje.getFullYear()+"-"+mes+"-"+String(hoje.getDate()).padStart(2,"0");
    }
  });
  el("fLimpar").addEventListener("click",async()=>{
    estado.filtroInicio=estado.filtroFim="";estado.periodo=0;el("periodSelect").value="0";
    el("periodStart").value=el("periodEnd").value=el("fIni").value=el("fFim").value="";
    el("fComunidade").value="";el("fCom").value="";
    try{await carregar();contas.init();atualizarRotuloPeriodo();atualizarResumoFiltros();}
    catch(err){el("fErro").textContent=err.message;}
  });
  el("limparVisual").addEventListener("click",()=>{
    el("fComunidade").value="";el("fCom").value="";contas.render();rede.limparFoco();atualizarResumoFiltros();
  });
  // data-conta abre o detalhe; data-goto navega; data-simular pré-preenche o simulador
  document.addEventListener("click", e=>{
    const fechar = e.target.closest("[data-close]");
    if(fechar){ fechar.dataset.close==="modal" ? ui.closeModal() : ui.closeDrawer(); return; }
    const sim = e.target.closest("[data-simular]");
    if(sim){ e.preventDefault(); ui.closeDrawer(); simulador.prefill(sim.dataset.simular); irPara("simulador"); return; }
    const conta = e.target.closest("[data-conta]");
    if(conta){ e.preventDefault(); ui.closeModal(); ui.closeDrawer(); irPara("conta", conta.dataset.conta); return; }
    const goto = e.target.closest("[data-goto]");
    if(goto){ e.preventDefault(); irPara(goto.dataset.goto); }
  });
  window.addEventListener("popstate", rotaAtual);

  const atualizarRotuloPeriodo=()=>{ el("periodLabel").textContent=(estado.filtroInicio||estado.filtroFim)?`${estado.filtroInicio?fmtData(estado.filtroInicio):"início"} até ${estado.filtroFim?fmtData(estado.filtroFim):"hoje"}`:(estado.periodo?`últimos ${estado.periodo} dias`:"base completa"); };
  el("periodSelect").addEventListener("change", async e=>{
    estado.periodo=+e.target.value; estado.filtroInicio=estado.filtroFim="";
    el("periodStart").value=el("periodEnd").value=el("fIni").value=el("fFim").value="";
    atualizarRotuloPeriodo();atualizarResumoFiltros();
    try{await carregar();}catch(err){ui.toast(esc(err.message),true);}
  });
  ["periodStart","periodEnd"].forEach(id=>el(id).addEventListener("change",async()=>{
    estado.filtroInicio=el("periodStart").value; estado.filtroFim=el("periodEnd").value;
    el("fIni").value=estado.filtroInicio;el("fFim").value=estado.filtroFim;
    if(estado.filtroInicio&&estado.filtroFim&&estado.filtroInicio>estado.filtroFim){ui.toast("A data inicial não pode ser posterior à data final.",true);return;}
    estado.periodo=0;el("periodSelect").value="0";atualizarRotuloPeriodo();atualizarResumoFiltros();
    try{await carregar();}catch(err){ui.toast(esc(err.message),true);}
  }));

  el("btnNotif").addEventListener("click", ()=>{
    const alerta = estado.dados.contas.filter(c=>c.status==="Alta relevância"||c.status==="Em análise").slice(0,5);
    ui.modal("Notificações", `<p style="margin-top:0;font-size:13px">Contas acima dos limiares atuais:</p>
      ${alerta.map(c=>`<div class="note" style="margin-bottom:10px">Conta <a href="#" data-conta="${c.id}" class="mono-id">${c.id}</a> — ${c.status} (score ${fmtNum(c.score,1)}). Necessita investigação.</div>`).join("") || "<p>Nenhuma conta acima do limiar.</p>"}
      <p style="font-size:12px;color:var(--ink-3);margin-bottom:0">Alertas gerados a partir do score provisório do backend.</p>`);
  });
  el("btnSair").addEventListener("click", async ()=>{
    await api("/auth/sair", {method:"POST"}).catch(()=>{});
    location.href = "/login";
  });
  el("bootstrapAdminSolicitar").addEventListener("click",async()=>{
    const botao=el("bootstrapAdminSolicitar"),erro=el("adminBootstrapError");
    botao.disabled=true;erro.textContent="";
    try{
      const r=await api("/auth/solicitar-codigo-primeiro-administrador",{method:"POST",body:JSON.stringify({})});
      el("bootstrapAdminCodigo").disabled=false;
      el("bootstrapAdminSubmit").disabled=false;
      el("bootstrapAdminCodigo").focus();
      ui.toast("Código enviado para "+r.email+".");
    }catch(err){erro.textContent=err.message;}
    finally{botao.disabled=false;}
  });
  el("formBootstrapAdmin").addEventListener("submit", async e=>{
    e.preventDefault();
    const botao=el("bootstrapAdminSubmit"), erro=el("adminBootstrapError");
    botao.disabled=true;erro.textContent="";
    try{
      await api("/auth/ativar-primeiro-administrador",{method:"POST",body:JSON.stringify({codigo:el("bootstrapAdminCodigo").value})});
      el("bootstrapAdminCodigo").value="";
      await carregarUsuario();
      await verificarEstadoAdministrador();
      await usuarios.carregar();
      await auditoria.carregar();
      ui.toast("Perfil de Administrador ativado com sucesso.");
    }catch(err){erro.textContent=err.message;}
    finally{botao.disabled=false;}
  });
  usuarios.init(); auditoria.init();
  el("menuToggle").addEventListener("click", ()=> el("sidebar").classList.toggle("open"));

  try{
    await carregarUsuario();
    await verificarEstadoAdministrador();
    await simulador.carregarRegras();
    await carregar();
    rotaAtual();
  } catch(err){
    el("sysStatus").textContent = "Backend indisponível";
    document.querySelector(".content").insertAdjacentHTML("afterbegin",
      `<div class="note warn" style="margin-bottom:16px">Não foi possível carregar os dados do backend: ${esc(err.message)}. Verifique se <code>python app.py</code> está em execução.</div>`);
  }
}

document.addEventListener("DOMContentLoaded", init);
window.NEXO_RECARREGAR = carregar;
window.NEXO = {ui, irPara, estado, api, pode, fmtBRL, fmtNum, esc, carregar};
return window.NEXO;
})();
