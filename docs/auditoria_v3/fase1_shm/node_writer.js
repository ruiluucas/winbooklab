'use strict';
// Escritor Node para o teste concorrente Python+Node (docs/SPEC_SHM.md §4).
// Recebe o caminho do SHM e publica frames identificados: "frame:<n>:<pad>".
// Uso: node node_writer.js <shm_path> <n_frames> <padding_bytes>

const fs = require('node:fs');

const [shmPath, nFramesStr, padStr] = process.argv.slice(2);
const nFrames = Number(nFramesStr || 100);
const pad = 'x'.repeat(Number(padStr || 0));

const VERSAO = 1;
const CABECALHO = 64;
const PREFIXO = 12;
const MARCA = 0xFFFFFFFF;

const nSlots = 8;
const tamSlot = 64 * 1024;
const fd = fs.openSync(shmPath, 'w+');
fs.ftruncateSync(fd, CABECALHO + nSlots * tamSlot);
const cab = Buffer.alloc(CABECALHO);
cab.writeUInt32LE(VERSAO, 0);
cab.writeUInt32LE(tamSlot, 4);
cab.writeUInt32LE(nSlots, 8);
fs.writeSync(fd, cab, 0, CABECALHO, 0);

function pub(seq, corpo) {
  const slot = (seq - 1) % nSlots;
  const base = CABECALHO + slot * tamSlot;
  const pre = Buffer.alloc(PREFIXO);
  // 1) marca em escrita: seq|1 e tam MARCA
  pre.writeBigUInt64LE(BigInt(seq | 1), 0);
  pre.writeUInt32LE(MARCA, 8);
  fs.writeSync(fd, pre, 0, PREFIXO, base);
  // 2) corpo
  fs.writeSync(fd, corpo, 0, corpo.length, base + PREFIXO);
  // 3) prefixo final
  const pre2 = Buffer.alloc(PREFIXO);
  pre2.writeBigUInt64LE(BigInt(seq), 0);
  pre2.writeUInt32LE(corpo.length, 8);
  fs.writeSync(fd, pre2, 0, PREFIXO, base);
  // 4) commit
  const g = Buffer.alloc(8);
  g.writeBigUInt64LE(BigInt(seq), 0);
  fs.writeSync(fd, g, 0, 8, 16);
}

for (let seq = 1; seq <= nFrames; seq++) {
  const corpo = Buffer.from(`frame:${seq}:${pad}`, 'utf8');
  pub(seq, corpo);
}
fs.closeSync(fd);
console.log(JSON.stringify({ publicados: nFrames }));
