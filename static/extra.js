import "./app.js";
import {criarRisco} from "./js/risco.js";
import {criarCenarios} from "./js/cenarios.js";
import {criarImportacao} from "./js/importacao.js";
import {criarConfiguracoesExtra} from "./js/configuracoes-extra.js";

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

const cenarios = criarCenarios({el:$, api, esc, pode:N.pode, ui:N.ui, fmtHora, fmtBRL:N.fmtBRL, carregar:N.carregar});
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

$("btnPrefs").addEventListener("click",()=>N.irPara("config"));
$("btnSenha").addEventListener("click",()=>{
  N.ui.modal("Alterar senha",
    '<form id="formSenha" class="form-grid" autocomplete="off">' +
    '<div class="field"><label for="msAtual">Senha atual</label><input id="msAtual" type="password" required autocomplete="current-password"></div>' +
    '<div class="field"><label for="msNova">Nova senha</label><input id="msNova" type="password" required minlength="8" autocomplete="new-password"></div>' +
    '<div class="field"><label for="msConf">Confirmar nova senha</label><input id="msConf" type="password" required minlength="8" autocomplete="new-password"></div>' +
    '<p id="msErro" class="note warn" style="grid-column:1/-1" hidden></p>' +
    '<button class="btn" id="msSalvar" type="submit">Salvar nova senha</button></form>');
  $("formSenha").addEventListener("submit",async event=>{
    event.preventDefault();
    $("msErro").hidden=true;
    try{
      await api("/auth/alterar-senha",{method:"POST",body:JSON.stringify({
        senha_atual:$("msAtual").value,nova_senha:$("msNova").value,confirmacao:$("msConf").value
      })});
      N.ui.closeModal();
      N.ui.toast("Senha alterada. As outras sessões foram encerradas.");
    }catch(error){
      $("msErro").textContent=error.message;
      $("msErro").hidden=false;
    }
  });
});
$("btnEncerrarSessoes").addEventListener("click",async()=>{
  if(!confirm("Encerrar todas as outras sessões deste usuário?"))return;
  try{
    await api("/auth/encerrar-sessoes",{method:"POST",body:"{}"});
    N.ui.toast("As outras sessões foram encerradas.");
  }catch(error){N.ui.toast(esc(error.message),true);}
});
})();
