/* Estado compartilhado da interface NEXO (ES Module). */
export const estado = {
  usuario: null, cargos: {}, permissoes: {},
  periodo: 0, filtroInicio: "", filtroFim: "", dados: null, porId: {}, matrizes: null, espectral: null,
  limiares: {analise:45, alta:70}, destaque: new Set(), ultimoImpacto: null
};
