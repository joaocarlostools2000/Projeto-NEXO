/* Tabela de contas e filtros de classificação. */
import {estado} from "./state.js";
import {fmtNum,fmtBRL,pill} from "./core.js";

export function criarContas() {
  const el=id=>document.getElementById(id);
  let ligado = false, ordem="score", direcao=-1;
  function render(){
    const minScore = +el("fScore").value, minDeg = +el("fDeg").value;
    const com = el("fCom").value, st = el("fStat").value;
    el("scoreOut").textContent = minScore; el("degOut").textContent = minDeg;
    const qtdAnalise=estado.dados.contas.filter(c=>c.status==="Em análise").length;
    const qtdAlta=estado.dados.contas.filter(c=>c.status==="Alta relevância").length;
    el("contasResumo").innerHTML = `
      <div class="kpi warn"><h4>Contas em análise</h4><div class="val">${qtdAnalise}</div><div class="sub"><button type="button" class="btn ghost sm" data-status="Em análise">Ver contas em análise</button></div></div>
      <div class="kpi alert"><h4>Alta relevância estrutural</h4><div class="val">${qtdAlta}</div><div class="sub"><button type="button" class="btn ghost sm" data-status="Alta relevância">Ver contas prioritárias</button></div></div>`;

    const lista = [...estado.dados.contas]
      .filter(c => c.score>=minScore && c.degree>=minDeg && (!com||String(c.com)===com) && (!st||c.status===st))
      .sort((a,b)=>{
        const va=a[ordem],vb=b[ordem];
        const comparacao=typeof va==="number"&&typeof vb==="number"?va-vb:String(va??"").localeCompare(String(vb??""),"pt-BR",{numeric:true});
        return comparacao*direcao;
      });

    el("contasBody").innerHTML = lista.length ? lista.map(c=>`
      <tr class="clickable" data-conta="${c.id}">
        <td style="color:var(--ink-3)">${c.ranking}</td>
        <td class="mono-id">${c.id}</td>
        <td class="num"><strong>${fmtNum(c.score,1)}</strong></td>
        <td class="num">${c.degree}</td>
        <td class="num">${c.inDeg} / ${c.outDeg}</td>
        <td class="num">${fmtNum(c.betw,3)}</td>
        <td class="num">${fmtNum(c.close,3)}</td>
        <td class="num">${fmtBRL(c.flow)}</td>
        <td class="num">${fmtNum(c.imbalance,3)}</td>
        <td class="num">${c.com}</td>
        <td>${pill(c.status)}</td></tr>`).join("")
      : `<tr><td colspan="11" class="empty">Nenhuma conta atende a esses critérios. Reduza o score ou o degree mínimo.</td></tr>`;
  }
  function init(){
    const sel = el("fCom").value;
    el("fCom").innerHTML = `<option value="">Todas</option>` + estado.dados.comunidades.map(c=>`<option value="${c.id}">Comunidade ${c.id}</option>`).join("");
    el("fCom").value = estado.dados.comunidades.some(c=>String(c.id)===sel) ? sel : "";
    el("fDeg").max = Math.max(...estado.dados.contas.map(c=>c.degree), 1);
    if(!ligado){
      ligado = true;
      el("contasHead").addEventListener("click",e=>{
        const th=e.target.closest("th[data-ordem]");if(!th)return;
        const nova=th.dataset.ordem;
        if(ordem===nova)direcao*=-1;
        else{ordem=nova;direcao=["id","status"].includes(nova)?1:-1;}
        render();
      });
      ["fScore","fDeg","fCom","fStat"].forEach(id=>el(id).addEventListener("input", render));
      el("contasResumo").addEventListener("click",e=>{
        const b=e.target.closest("button[data-status]");if(!b)return;
        el("fStat").value=b.dataset.status;render();
      });
    }
    render();
  }
  return {init, render};
}

