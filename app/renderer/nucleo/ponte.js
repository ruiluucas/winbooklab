// ponte.js — deixa os modulos de nucleo/ funcionarem no navegador e no node.
//
// Os arquivos de nucleo/ usam `module.exports` (para o node --test) e, no app
// Electron, sao carregados por <script> comum. Sem bundler: cada modulo se
// registra em `Nucleo` e le os outros de la. Uma implementacao, dois ambientes.
'use strict';

(function (raiz) {
  const Nucleo = (raiz.Nucleo = raiz.Nucleo || {});
  const modulo = (typeof module !== 'undefined' && module.exports) ? module.exports : null;
  if (Nucleo._le) return;          // carregado duas vezes: mantem a primeira

  // Publica um modulo: no node fica em module.exports; no browser, em Nucleo.nome.
  Nucleo._publica = function (nome, api) {
    Nucleo[nome] = api;
    if (modulo) modulo[nome] = api;
    return api;
  };

  // Le um modulo ja publicado (o node tambem le de module.exports, por causa da
  // ordem de <script> quando o mesmo arquivo roda nos dois).
  Nucleo._le = function (nome) {
    if (Nucleo[nome]) return Nucleo[nome];
    if (modulo && modulo[nome]) return modulo[nome];
    throw new Error('nucleo: modulo "' + nome + '" nao carregado (ordem dos <script>)');
  };
  Nucleo._publica('ponte', Nucleo);
})(typeof globalThis !== 'undefined' ? globalThis : this);
