/* NEXO — fluxo de acesso: CPF/CNPJ → senha ou cadastro; recuperação por e-mail. */
(() => {
"use strict";
const el = id => document.getElementById(id);
const estado = {documento: ""};

/* ---------- utilidades ---------- */
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const digitos = s => String(s || "").replace(/\D/g, "");

// máscara automática: até 11 dígitos = CPF, acima = CNPJ
function mascarar(valor){
  const bruto=String(valor||"");
  if(/[A-Za-z@]/.test(bruto)) return bruto;
  const d = digitos(bruto).slice(0, 14);
  if(d.length <= 11)
    return d.replace(/(\d{3})(\d)/, "$1.$2").replace(/(\d{3})(\d)/, "$1.$2").replace(/(\d{3})(\d{1,2})$/, "$1-$2");
  return d.replace(/(\d{2})(\d)/, "$1.$2").replace(/(\d{3})(\d)/, "$1.$2")
          .replace(/(\d{3})(\d)/, "$1/$2").replace(/(\d{4})(\d{1,2})$/, "$1-$2");
}

function erro(msg){ const e = el("erro"); e.textContent = msg || ""; e.hidden = !msg; }

function ir(etapa){
  document.querySelectorAll(".etapa").forEach(f => f.hidden = f.id !== "etapa-" + etapa);
  erro("");
  const foco = {documento:"docInput", senha:"senhaInput", cadastro:"cadNome", confirmacao:"confMensagem",
                esqueci:"esqDoc", redefinir:"redSenha"}[etapa];
  setTimeout(() => el(foco)?.focus(), 30);
}

async function post(url, dados){
  const r = await fetch(url, {method:"POST", headers:{"Content-Type":"application/json", "X-Requested-With":"NEXO"},
                              body: JSON.stringify(dados)});
  const corpo = await r.json().catch(() => ({}));
  if(!r.ok) throw new Error(corpo.erro || "Erro de comunicação com o servidor.");
  return corpo;
}

// bloqueia o botão enquanto o pedido está em andamento
function enviando(form, fn){
  form.addEventListener("submit", async e => {
    e.preventDefault(); erro("");
    const botao = form.querySelector("button[type=submit]");
    botao.disabled = true;
    try{ await fn(); } catch(err){ erro(err.message); } finally{ botao.disabled = false; }
  });
}

function regrasSenha(input, lista){
  input.addEventListener("input", () => {
    const v = input.value;
    const ok = {tam: v.length >= 8, letra: /[A-Za-z]/.test(v), num: /\d/.test(v)};
    lista.querySelectorAll("li").forEach(li => li.classList.toggle("ok", ok[li.dataset.r]));
  });
}

/* ---------- campos de documento ---------- */
["docInput", "esqDoc"].forEach(id => el(id).addEventListener("input", e => {
  e.target.value = mascarar(e.target.value);
  if(id === "docInput"){
    const n = digitos(e.target.value).length;
    el("docTipo").textContent = e.target.value.includes("@") ? "E-mail" : n === 0 ? " " : n <= 11 ? `CPF · ${n}/11 dígitos` : `CNPJ · ${n}/14 dígitos`;
  }
}));

document.addEventListener("click", e => {
  const b = e.target.closest("[data-ir]");
  if(b){
    if(b.dataset.ir === "esqueci") el("esqDoc").value = mascarar(estado.documento);
    if(location.pathname === "/redefinir" && b.dataset.ir === "documento"){ location.href = "/login"; return; }
    ir(b.dataset.ir);
  }
  const olho = e.target.closest("[data-olho]");
  if(olho){ const i = el(olho.dataset.olho); i.type = i.type === "password" ? "text" : "password"; }
});

/* ---------- 1. verificar se o CPF/CNPJ tem cadastro ---------- */
enviando(el("etapa-documento"), async () => {
  const r = await post("/auth/verificar", {documento: el("docInput").value});
  if(!r.cadastrado && r.tipo==="E-mail") throw new Error("E-mail não cadastrado. Para criar uma conta, informe seu CPF ou CNPJ.");
  estado.documento = r.tipo==="E-mail" ? el("docInput").value.trim() : digitos(el("docInput").value);
  if(r.cadastrado){
    if(r.email_confirmado === false){
      el("confMensagem").textContent = "Este cadastro ainda não foi confirmado. Reenvie o link para o e-mail cadastrado.";
      ir("confirmacao");
      return;
    }
    el("senhaDoc").textContent = `${r.tipo} ${r.documento}`;
    el("senhaInput").value = "";
    ir("senha");
  } else {
    el("cadDoc").textContent = `${r.tipo} ${r.documento}`;
    el("cadNomeLabel").textContent = r.tipo === "CNPJ" ? "Razão social" : "Nome completo";
    ir("cadastro");
  }
});

/* ---------- 2. entrar ---------- */
enviando(el("etapa-senha"), async () => {
  await post("/auth/entrar", {documento: estado.documento, senha: el("senhaInput").value});
  location.href = "/app";
});

/* ---------- 3. cadastrar ---------- */
regrasSenha(el("cadSenha"), el("cadRegras"));
enviando(el("etapa-cadastro"), async () => {
  const r = await post("/auth/cadastrar", {documento: estado.documento, nome: el("cadNome").value, email: el("cadEmail").value,
                                           senha: el("cadSenha").value, confirmacao: el("cadConf").value});
  el("confMensagem").textContent = `Cadastro criado. Enviamos um link de confirmação para ${r.email}. Confirme o endereço antes de entrar.`;
  ir("confirmacao");
});

enviando(el("etapa-confirmacao"), async () => {
  const r = await post("/auth/reenviar-confirmacao", {documento: estado.documento});
  el("confMensagem").textContent = r.mensagem || "Se houver cadastro pendente, um novo link será enviado.";
});

/* ---------- 4. esqueci minha senha ---------- */
enviando(el("etapa-esqueci"), async () => {
  el("esqOk").hidden = true;
  const r = await post("/auth/esqueci", {documento: el("esqDoc").value});
  el("esqOk").innerHTML = `✉ Link enviado para <b>${esc(r.email)}</b>. Ele vale por ${r.validade_minutos} minutos e só pode ser usado uma vez. Verifique também a caixa de spam.`;
  el("esqOk").hidden = false;
});

/* ---------- 5. redefinir (aberto pelo link do e-mail) ---------- */
regrasSenha(el("redSenha"), el("redRegras"));
const token = new URLSearchParams(location.search).get("token");
enviando(el("etapa-redefinir"), async () => {
  await post("/auth/redefinir", {token, senha: el("redSenha").value, confirmacao: el("redConf").value});
  el("etapa-redefinir").querySelectorAll(".campo, #redBtn").forEach(x => x.hidden = true);
  el("redefQuem").innerHTML = "✓ Senha alterada com sucesso. Faça login com a nova senha.";
});

if(location.pathname === "/redefinir"){
  ir("redefinir");
  fetch(`/auth/token?token=${encodeURIComponent(token || "")}`).then(r => r.json().then(c => ({ok: r.ok, c})))
    .then(({ok, c}) => {
      if(ok){ el("redefQuem").innerHTML = `Usuário: <b>${esc(c.nome)}</b> <span class="doc-chip">${esc(c.documento)}</span>`; }
      else {
        el("redefQuem").textContent = c.erro;
        el("etapa-redefinir").querySelectorAll(".campo, #redBtn").forEach(x => x.hidden = true);
      }
    });
} else {
  ir("documento");
}
})();
