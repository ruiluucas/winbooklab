// carregador.js — equivalente Node do <script> em ordem do index.html.
//
// POR QUE EXISTE
//   Os modulos de renderer/nucleo/ sao script de navegador (usam o global
//   `Nucleo`) e, ao mesmo tempo, precisam rodar em `node --test`. Em vez de
//   duplicar a logica ou introduzir bundler, um carregador pequeno monta o global
//   e faz `require` na MESMA ordem das tags <script> do index.html. Se a ordem
//   quebrar aqui, quebra la tambem — e o teste pega antes do app abrir.
'use strict';

const path = require('node:path');

globalThis.Nucleo = globalThis.Nucleo || {};
if (typeof globalThis.Nucleo._le !== 'function') require('./nucleo/ponte.js');

const ORDEM = ['contrato', 'buffer', 'candles', 'reconexao', 'operacao'];

for (const nome of ORDEM) {
  const arq = path.join(__dirname, 'nucleo', nome + '.js');
  const exports = require(arq);
  const api = (exports && exports[nome]) || globalThis.Nucleo[nome];
  if (!api) throw new Error(`carregador: "${nome}" nao publicou nada`);
  globalThis.Nucleo[nome] = api;
}

module.exports = globalThis.Nucleo;
