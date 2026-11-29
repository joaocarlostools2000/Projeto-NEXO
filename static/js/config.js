/* Preferências visuais e limiares configuráveis. */
import {estado} from "./state.js";
import {esc} from "./core.js";
import {classificarDados} from "./filtros.js";

export function criarConfig({dashboard,contas,transacoes,rede}) {
  const el=id=>document.getElementById(id);
  function render(){
    const d = estado.dados;
    el("pesosInfo").innerHTML = Object.entries(d.simulacao.pesos).map(([k,v])=>`<dt>${k}</dt><dd>${v}</dd>`).join("");
    el("sobre").innerHTML = `
      <dt>Versão</dt><dd>0.3 — simulador com backend Python e MySQL</dd>
      <dt>Origem dos dados</dt><dd>${d.simulacao.mysql ? "Tabelas contas/transacoes no MySQL" : "CSVs exportados do Excel"} (${d.dashboard.total_contas} contas, ${d.simulacao.total_base_original} transações)</dd>
      <dt>Cálculo</dt><dd>main.py — NetworkX + NumPy</dd>
      <dt>Servidor</dt><dd>Flask (app.py)</dd>
      <dt>Banco de dados</dt><dd>${esc(d.simulacao.fonte_dados)}${d.simulacao.mysql?" · conexão SSL":" (modo local)"}</dd>
      <dt>Autenticação</dt><dd>CPF/CNPJ + senha (${d.simulacao.mysql ? "tabela usuarios no MySQL" : "SQLite: dados/nexo.db"}), recuperação por e-mail</dd>
      <dt>Usuário atual</dt><dd>${esc(estado.usuario.nome)} · ${esc(estado.usuario.cargo_nome)}</dd>`;
  }
  function init(){
    const aplicar = () => {
      estado.limiares.analise = +el("thrA").value;
      estado.limiares.alta = Math.max(+el("thrB").value, +el("thrA").value+5);
      el("thrAOut").textContent = estado.limiares.analise;
      el("thrBOut").textContent = estado.limiares.alta;
      classificarDados(estado);
      dashboard.render(); contas.render(); transacoes.render(); rede.redesenhar();
    };
    el("thrA").addEventListener("input", aplicar);
    el("thrB").addEventListener("input", aplicar);
    el("swTheme").addEventListener("click", e=>{
      const on = e.currentTarget.classList.toggle("on");
      document.documentElement.setAttribute("data-theme", on?"dark":"light");
      rede.redesenhar();
    });
    el("swLabels").addEventListener("click", e=> rede.rotulos(e.currentTarget.classList.toggle("on")));
    el("swAlerts").addEventListener("click", e=> e.currentTarget.classList.toggle("on"));
  }
  return {init, render};
}

