import "./app.js";
import {criarRisco} from "./js/risco.js";
import {criarCenarios} from "./js/cenarios.js";
import {criarImportacao} from "./js/importacao.js";
import {criarConfiguracoesExtra} from "./js/configuracoes-extra.js";
import {criarSegurancaConta} from "./js/seguranca-conta.js";
import {criarAnimacaoRede} from "./js/rede-animacao.js";

/* NEXO — módulos complementares de risco, cenários e importação. */
(function(){
"use strict";
const N=window.NEXO;
if(!N) return;
const $=id=>document.getElementById(id);
const esc=N.esc, api=N.api;
const fmtHora=v=>v?new Date(v).toLocaleString("pt-BR",{dateStyle:"short",timeStyle:"short"}):"—";

const risco = criarRisco({el:$, api, esc, pode:N.pode, ui:N.ui, estado:N.estado, irPara:N.irPara});
risco.init();
const animacaoRede = criarAnimacaoRede();
animacaoRede.init();

const cenarios = criarCenarios({el:$, api, esc, pode:N.pode, ui:N.ui, fmtHora, fmtBRL:N.fmtBRL, carregar:N.carregar, irPara:N.irPara, estado:N.estado});
cenarios.init();

const importacao = criarImportacao({el:$, api, esc, pode:N.pode, ui:N.ui, fmtHora, fmtBRL:N.fmtBRL, carregar:N.carregar});
importacao.init();

const configuracoesExtra = criarConfiguracoesExtra({el:$, api, esc, pode:N.pode, ui:N.ui, fmtHora});
configuracoesExtra.init();

window.addEventListener("nexo:page",e=>{
  if(e.detail==="risco")risco.carregar();
  if(e.detail==="historico")cenarios.carregar();
  if(e.detail==="importacao"){importacao.carregarBase();importacao.carregarHistorico();}
  if(e.detail==="config"){configuracoesExtra.carregarConfiguracoes();configuracoesExtra.carregarBackups();}
});

const segurancaConta = criarSegurancaConta({el:$, api, esc, ui:N.ui, irPara:N.irPara});
segurancaConta.init();
})();
