'use strict';
// Worker Node: le em loop do arquivo SHM de teste e grava um relatorio JSON.
// Encerra quando o arquivo de parada existe ou apos N leituras/segundos.
// Uso: node node_worker.js <arquivo_shm> <arquivo_parada> <n_max_leituras> <out_json>

const fs = require('node:fs');
const { LeitorSHM } = require('./shm_model.js');

const [shmPath, stopPath, nMaxStr, outPath] = process.argv.slice(2);
const nMax = Number(nMaxStr || 0);

const leitor = new LeitorSHM(shmPath);
if (!leitor.abrir()) {
  fs.writeFileSync(outPath, JSON.stringify({ erro: leitor.erro, stats: leitor.stats() }));
  process.exit(0);
}

const corpos = [];
let iter = 0;
let parou = false;

function loop() {
  parou = fs.existsSync(stopPath);
  if (parou || (nMax && iter >= nMax)) {
    leitor.fechar();
    fs.writeFileSync(outPath, JSON.stringify({
      stats: leitor.stats(), corpos: corpos.map((c) => c.toString('utf8')),
      iter, parou,
    }));
    process.exit(0);
  }
  iter += 1;
  const corpo = leitor.ler();
  if (corpo) corpos.push(Buffer.from(corpo));
  if (iter % 200 === 0) { setImmediate(loop); } else { loop(); }
}
loop();
