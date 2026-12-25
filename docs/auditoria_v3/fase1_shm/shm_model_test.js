'use strict';
// Verificacao isolada do modelo Node (docs/SPEC_SHM.md): semantica latest-value,
// saltos, revalidacao pos-copia e escrita no meio. Roda com: node shm_model_test.js
// Usa arquivo exclusivo em os.tmpdir() e remove no final.

const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { LeitorSHM } = require('./shm_model.js');

const CAB = 64;
const N_SLOTS = 8;
const TAM = 4096;
const MARCA = 0xFFFFFFFF;

const shm = path.join(os.tmpdir(), `wbl_node_${process.pid}_${Date.now()}.shm`);
let falhas = 0;

function checa(nome, cond, extra) {
  if (!cond) { falhas += 1; console.error('FAIL', nome, extra || ''); }
  else { console.log('ok', nome); }
}

const fd = fs.openSync(shm, 'w+');
fs.ftruncateSync(fd, CAB + N_SLOTS * TAM);
const cab = Buffer.alloc(CAB);
cab.writeUInt32LE(1, 0);
cab.writeUInt32LE(TAM, 4);
cab.writeUInt32LE(N_SLOTS, 8);
fs.writeSync(fd, cab, 0, CAB, 0);

function pub(seq, corpo) {
  const slot = (seq - 1) % N_SLOTS;
  const base = CAB + slot * TAM;
  const pre = Buffer.alloc(12);
  pre.writeBigUInt64LE(BigInt(seq | 1), 0);
  pre.writeUInt32LE(MARCA, 8);
  fs.writeSync(fd, pre, 0, 12, base);
  fs.writeSync(fd, corpo, 0, corpo.length, base + 12);
  pre.writeBigUInt64LE(BigInt(seq), 0);
  pre.writeUInt32LE(corpo.length, 8);
  fs.writeSync(fd, pre, 0, 12, base);
  const g = Buffer.alloc(8);
  g.writeBigUInt64LE(BigInt(seq), 0);
  fs.writeSync(fd, g, 0, 8, 16);
}

for (let s = 1; s <= 3; s++) pub(s, Buffer.from(`n${s}`));
const l = new LeitorSHM(shm);
checa('abrir', l.abrir() === true);
const c1 = l.ler();
checa('latest-value', c1 && Buffer.from(c1).toString() === 'n3', c1 && c1.toString());
// salta 4..9 entre leituras -> saltos = 5 (4,5,6,7,8 puladas? 9 lida)
for (let s = 4; s <= 9; s++) pub(s, Buffer.from(`n${s}`));
const c2 = l.ler();
checa('le mais recente', c2 && Buffer.from(c2).toString() === 'n9');
checa('saltos contados', l.stats().saltos === 5, JSON.stringify(l.stats()));
checa('sem descartes', l.stats().descartados === 0);
checa('nada novo', l.ler() === null);
l.fechar();
fs.closeSync(fd);
fs.unlinkSync(shm);

// escrita no meio: leitor le G=10 e prefixo do slot 9; escritor reusa o slot
// antes da copia do corpo? aqui simulamos via troca direta: leitor abre em
// arquivo com G=10, escritor publica 18 (reusa slot 9) -> leitor ve G=18 sozinho.
// Comportamento garantido: nunca devolve corpo parcial (o modelo valida G/seq).
const shm2 = path.join(os.tmpdir(), `wbl_node_${process.pid}_${Date.now()}_2.shm`);
const fd2 = fs.openSync(shm2, 'w+');
fs.ftruncateSync(fd2, CAB + N_SLOTS * TAM);
fs.writeSync(fd2, cab, 0, CAB, 0);
const l2 = new LeitorSHM(shm2);
checa('abrir2', l2.abrir() === true);
// escreve seq 1 no slot 0
{
  const pre = Buffer.alloc(12);
  pre.writeBigUInt64LE(1n, 0);
  pre.writeUInt32LE(3, 8);
  fs.writeSync(fd2, pre, 0, 12, CAB);
  fs.writeSync(fd2, Buffer.from('abc'), 0, 3, CAB + 12);
  const g = Buffer.alloc(8); g.writeBigUInt64LE(1n, 0);
  fs.writeSync(fd2, g, 0, 8, 16);
}
checa('leitura2', l2.ler() !== null);
// corrompe: G=2 mas prefixo do slot continua seq=1 -> deve descartar
{
  const g = Buffer.alloc(8); g.writeBigUInt64LE(2n, 0);
  fs.writeSync(fd2, g, 0, 8, 16);
}
checa('seq_slot divergente descarta', l2.ler() === null && l2.stats().descartados >= 1);
l2.fechar();
fs.closeSync(fd2);
fs.unlinkSync(shm2);

if (falhas) { console.error(`${falhas} falha(s)`); process.exit(1); }
console.log('todos os checks node OK');
