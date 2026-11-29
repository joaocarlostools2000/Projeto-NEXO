/* Funcionalidades adicionais do NEXO — telas de risco, cenários e importação. */
(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const app = () => window.NEXO;
  const esc = value => app().esc(String(value ?? ""));
  const money = value => app().fmtBRL(Number(value || 0));
  const toast = (msg, error=false) => app().ui.toast(esc(msg), error);
  let previa = null;
  let arquivoNome = "";
  let cenarios = [];

  async function carregarRisco() {
    if (!app()?.pode("investigar")) return;
    try {
      const data = await app().api("/api/risco");
      $("riscoAviso").textContent = data.aviso;
      const counts = {};
      data.contas.forEach(item => item.evidencias.forEach(ev => {
        counts[ev.regra] = (counts[ev.regra] || 0) + 1;
      }));
      const rules = Object.entries(data.pesos_regras);
      const max = Math.max(1, ...rules.map(([key]) => counts[key] || 0));
      $("riscoPorRegra").innerHTML = rules.map(([key, weight]) =>
        '<div class="barra-regra" data-regra="' + esc(key) + '" style="margin:10px 0">' +
        '<div style="display:flex;justify-content:space-between;gap:12px"><strong>' + esc(key) +
        '</strong><span>' + (counts[key] || 0) + ' conta(s) · peso ' + weight + '</span></div>' +
        '<div style="height:8px;background:var(--bg);border-radius:8px;overflow:hidden">' +
        '<i style="display:block;height:100%;width:' + ((counts[key] || 0) / max * 100) +
        '%;background:var(--blue)"></i></div></div>').join("");
      $("riscoRegrasBody").innerHTML = rules.map(([key, weight]) =>
        '<tr><td>' + esc(key) + '</td><td>' + weight + '</td><td>' + (counts[key] || 0) + '</td></tr>').join("");
      $("riscoBody").innerHTML = data.contas.map(item => {
        const evidence = item.evidencias.map(ev => ev.regra + ": " + ev.evidencia).join(" · ");
        return '<tr data-abrir="' + esc(item.conta) + '">' +
          '<td class="mono-id">' + esc(item.conta) + '</td><td>' + item.pontos +
          '</td><td>' + esc(item.nivel) + '</td><td>' + item.evidencias.length +
          '</td><td>' + esc(evidence || item.mensagem) + '</td></tr>';
      }).join("") || '<tr><td colspan="5" class="empty">Nenhum indicador disponível.</td></tr>';
    } catch (error) { toast(error.message, true); }
  }

  async function carregarCenarios() {
    if (!app()?.pode("simular")) return;
    try {
      const data = await app().api("/api/cenarios");
      cenarios = data.cenarios || [];
      const options = '<option value="base">Base original</option><option value="atual">Simulação atual</option>';
      const saved = cenarios.map(c => '<option value="' + c.id + '">' + esc(c.nome) + ' (#' + c.id + ')</option>').join("");
      $("cmpA").innerHTML = options + saved;
      $("cmpB").innerHTML = '<option value="atual">Simulação atual</option><option value="base">Base original</option>' + saved;
      $("cenariosLista").innerHTML = cenarios.map(c =>
        '<div class="note" style="display:flex;align-items:center;justify-content:space-between;gap:12px;margin:8px 0">' +
        '<span><strong>' + esc(c.nome) + '</strong> · ' + esc(c.criado_em || "") + '</span>' +
        '<span class="filters"><button class="btn ghost sm" data-ver="' + c.id + '">Ver</button>' +
        '<button class="btn ghost sm" data-restaurar="' + c.id + '">Restaurar</button>' +
        '<button class="btn ghost sm" data-excluir="' + c.id + '">Excluir</button></span></div>'
      ).join("") || '<p class="empty">Nenhum cenário salvo ainda.</p>';
    } catch (error) { toast(error.message, true); }
  }

  async function salvarCenario() {
    try {
      const nome = $("cnNome").value.trim();
      if (!nome) return toast("Informe um nome para o cenário.", true);
      await app().api("/api/cenarios", {method:"POST", body:JSON.stringify({nome})});
      $("cnNome").value = "";
      toast("Cenário salvo.");
      await carregarCenarios();
    } catch (error) { toast(error.message, true); }
  }

  async function compararCenarios() {
    try {
      const a = encodeURIComponent($("cmpA").value);
      const b = encodeURIComponent($("cmpB").value);
      const data = await app().api("/api/comparar?a=" + a + "&b=" + b);
      const c = data.comparacao;
      $("cmpResultado").innerHTML =
        '<div class="grid g4"><div class="kpi"><h4>Contas comparadas</h4><div class="val">' + c.contas_comparadas +
        '</div></div><div class="kpi"><h4>Variação de transações</h4><div class="val">' + c.delta_transacoes +
        '</div></div><div class="kpi"><h4>Variação de volume</h4><div class="val">' + money(c.delta_volume) +
        '</div></div><div class="kpi"><h4>Scores alterados</h4><div class="val">' + data.resumo.contas_com_score_alterado +
        '</div></div></div><p class="note mt">As comunidades são comparadas pela sobreposição de seus membros, não pelos IDs numéricos do Louvain.</p>';
      $("cmpTabela").innerHTML = c.mudancas_contas.map(row =>
        '<tr data-cmp-conta="' + esc(row.conta) + '"><td class="mono-id">' + esc(row.conta) +
        '</td><td>' + (row.score_a ?? "—") + '</td><td>' + (row.score_b ?? "—") +
        '</td><td>' + (row.delta_score ?? "—") + '</td><td>' + (row.ranking_a ?? "—") +
        '</td><td>' + (row.ranking_b ?? "—") + '</td><td>' + esc(row.status_a || "—") +
        '</td><td>' + esc(row.status_b || "—") + '</td></tr>').join("") ||
        '<tr><td colspan="8" class="empty">Nenhuma conta para comparar.</td></tr>';
    } catch (error) { toast(error.message, true); }
  }

  async function acaoCenario(event) {
    const target = event.target.closest("button[data-ver],button[data-restaurar],button[data-excluir]");
    if (!target) return;
    const id = target.dataset.ver || target.dataset.restaurar || target.dataset.excluir;
    try {
      if (target.dataset.ver) {
        const data = await app().api("/api/cenarios/" + id);
        const result = data.payload.resultado;
        app().ui.modal("Cenário: " + esc(data.nome),
          '<p>Contas: ' + result.dashboard.total_contas + '</p><p>Transações: ' +
          result.dashboard.total_transacoes + '</p><p>Volume: ' + money(result.dashboard.volume_total) + '</p>');
      } else if (target.dataset.restaurar) {
        await app().api("/api/cenarios/" + id + "/restaurar", {method:"POST", body:"{}"});
        await app().carregar();
        toast("Cenário restaurado.");
      } else {
        if (!confirm("Excluir este cenário salvo?")) return;
        await app().api("/api/cenarios/" + id, {method:"DELETE"});
        await carregarCenarios();
        toast("Cenário excluído.");
      }
    } catch (error) { toast(error.message, true); }
  }

  async function carregarBase() {
    if (!app()?.pode("importar_base")) return;
    try {
      const data = await app().api("/api/base");
      $("impBase").innerHTML = '<dt>Origem</dt><dd>' + esc(data.fonte) +
        '</dd><dt>Contas</dt><dd>' + data.contas + '</dd><dt>Transações</dt><dd>' +
        data.transacoes + '</dd><dt>Importada</dt><dd>' + (data.importada ? "Sim" : "Não") + '</dd>';
    } catch (error) { toast(error.message, true); }
  }

  async function carregarHistoricoImportacao() {
    try {
      const data = await app().api("/api/importacao/historico");
      $("impHistoricoLista").innerHTML = (data.historico || []).map(item =>
        '<p>' + esc(item.nome_arquivo) + ' · ' + item.quantidade_contas + ' contas · ' +
        item.quantidade_transacoes + ' transações · ' + esc(item.criado_em) + '</p>').join("") ||
        '<p class="empty">Nenhuma importação registrada.</p>';
    } catch (error) { toast(error.message, true); }
  }

  function renderPrevia(data) {
    previa = data;
    const summary = data.resumo || {};
    $("impResumo").innerHTML = '<div class="note ' + (data.valido ? "" : "warn") + '">' +
      (summary.contas || 0) + ' contas · ' + (summary.transacoes || 0) +
      ' transações válidas · ' + ((summary.erros_contas || 0) + (summary.erros_transacoes || 0)) +
      ' erro(s). ' + esc(data.aviso || "") + '</div>';
    const rows = data.previa || [];
    $("impPrevia").innerHTML = rows.map(row =>
      '<tr><td>' + esc(row.linha || "") + '</td><td>' + esc(row.id_transacao || "") +
      '</td><td>' + esc(row.conta_origem || "") + '</td><td>' + esc(row.conta_destino || "") +
      '</td><td>' + money(row.valor) + '</td><td>✔ válida</td></tr>').join("") ||
      '<tr><td colspan="6" class="empty">Nenhuma linha para exibir.</td></tr>';
    const errors = (data.erros_transacoes || []).map(item =>
      '<tr><td>' + esc(item.linha) + '</td><td colspan="5">' + esc(item.erro) + '</td></tr>').join("");
    $("impPrevia").innerHTML += errors;
    $("impEnviar").disabled = !data.valido || !$("impAceite").checked;
    $("impMapa").textContent = "Revise os campos sugeridos antes de confirmar. Os IDs podem ser anonimizados na prévia.";
  }

  async function previsualizarArquivo() {
    const file = $("impArquivo").files[0];
    if (!file) return toast("Selecione um arquivo XLSX ou CSV.", true);
    const form = new FormData();
    form.append("arquivo", file);
    form.append("mascarar", $("impMascarar").checked ? "true" : "false");
    try {
      const response = await fetch("/api/importacao/previa", {
        method:"POST", headers:{"X-Requested-With":"NEXO"}, body:form
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok && response.status !== 422) throw new Error(data.erro || "Falha ao ler arquivo.");
      arquivoNome = file.name;
      renderPrevia(data);
    } catch (error) { toast(error.message, true); }
  }

  async function confirmarImportacao() {
    if (!previa?.valido || !$("impAceite").checked) return;
    try {
      const result = await app().api("/api/importacao/confirmar", {method:"POST", body:JSON.stringify({
        aceite:true, nome_arquivo:arquivoNome, contas:previa.contas, transacoes:previa.transacoes
      })});
      previa = null;
      $("impArquivo").value = "";
      $("impAceite").checked = false;
      $("impEnviar").disabled = true;
      await carregarBase();
      await app().carregar();
      toast("Base substituída: " + result.contas + " contas e " + result.transacoes + " transações.");
      await carregarHistoricoImportacao();
    } catch (error) { toast(error.message, true); }
  }

  async function restaurarDemo(event) {
    event.preventDefault();
    if (!$("demoConfirmacao").checked) return toast("Confirme a restauração da base demonstrativa.", true);
    try {
      await app().api("/api/base/demonstracao", {method:"POST", body:"{}"});
      $("demoConfirmacao").checked = false;
      await carregarBase();
      await app().carregar();
      toast("Base demonstrativa restaurada.");
    } catch (error) { toast(error.message, true); }
  }

  function iniciar() {
    $("riscoAtualizar").addEventListener("click", carregarRisco);
    $("riscoBody").addEventListener("click", event => {
      const row = event.target.closest("tr[data-abrir]");
      if (row) app().irPara("contas");
    });
    $("cnSalvar").addEventListener("click", salvarCenario);
    $("cenariosAtualizar").addEventListener("click", carregarCenarios);
    $("cmpExecutar").addEventListener("click", compararCenarios);
    $("cenariosLista").addEventListener("click", acaoCenario);
    $("impPrevisualizar").addEventListener("click", previsualizarArquivo);
    $("impAceite").addEventListener("change", () => { if (previa) renderPrevia(previa); });
    $("impEnviar").addEventListener("click", confirmarImportacao);
    $("impHistorico").addEventListener("click", carregarHistoricoImportacao);
    $("formDemo").addEventListener("submit", restaurarDemo);
    window.addEventListener("nexo:page", event => {
      if (event.detail === "risco") carregarRisco();
      if (event.detail === "historico") carregarCenarios();
      if (event.detail === "importacao") { carregarBase(); carregarHistoricoImportacao(); }
    });
  }

  document.addEventListener("DOMContentLoaded", iniciar);
})();