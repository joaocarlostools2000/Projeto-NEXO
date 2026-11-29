/* Regras de apresentação dos indicadores calculados pelo backend. */
export function classificarDados(estado) {
  const {analise, alta} = estado.limiares;
  estado.dados.contas.forEach(c => {
    c.status = c.score >= alta ? "Alta relevância" : c.score >= analise ? "Em análise"
             : c.score >= analise*0.66 ? "Revisar" : "Normal";
  });
  estado.dados.transacoes.forEach(t => {
    const nota = Math.max(estado.porId[t.de].score, estado.porId[t.para].score);
    t.status = nota >= alta ? "Alta relevância" : nota >= analise ? "Em análise" : "Normal";
  });
}
