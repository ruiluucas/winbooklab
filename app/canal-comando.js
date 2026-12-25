'use strict';

const fs = require('node:fs');
const path = require('node:path');

const CABECALHO = 64;
const N_SLOTS = 32;
const TAM_SLOT = 16 * 1024;
const OFF_SEQ = 16;

class EscritorCanal {
  constructor(caminho, { nSlots = N_SLOTS, tamanhoSlot = TAM_SLOT } = {}) {
    this.caminho = caminho;
    this.nSlots = nSlots;
    this.tamanhoSlot = tamanhoSlot;
    this.seq = 0;
    this.fd = -1;
    this.erro = null;
    this.publicados = 0;
  }

  get total() { return CABECALHO + this.nSlots * this.tamanhoSlot; }

  abrir() {
    this.fechar();
    try {
      this.fd = fs.openSync(this.caminho, 'w+');
      fs.ftruncateSync(this.fd, this.total);
      const cab = Buffer.alloc(CABECALHO);
      cab.writeUInt32LE(1, 0);
      cab.writeUInt32LE(this.tamanhoSlot, 4);
      cab.writeUInt32LE(this.nSlots, 8);
      fs.writeSync(this.fd, cab, 0, CABECALHO, 0);
      this.erro = null;
      return true;
    } catch (e) {
      this.erro = String(e.message || e);
      this.fd = -1;
      return false;
    }
  }

  fechar() {
    if (this.fd >= 0) {
      try { fs.closeSync(this.fd); } catch {  }
      this.fd = -1;
    }
  }

  publicar(obj) {
    if (this.fd < 0) return false;
    const corpo = Buffer.from(JSON.stringify(obj), 'utf8');
    const limite = this.tamanhoSlot - 12;
    if (corpo.length > limite) {
      this.erro = `corpo ${corpo.length}B > slot ${limite}B`;
      return false;
    }
    this.seq += 1;
    const slot = (this.seq - 1) % this.nSlots;
    const base = CABECALHO + slot * this.tamanhoSlot;
    const pre = Buffer.alloc(12);
    pre.writeBigUInt64LE(BigInt(this.seq | 1), 0);
    pre.writeUInt32LE(0xFFFFFFFF, 8);
    const preFinal = Buffer.alloc(12);
    preFinal.writeBigUInt64LE(BigInt(this.seq), 0);
    preFinal.writeUInt32LE(corpo.length, 8);
    try {
      fs.writeSync(this.fd, pre, 0, 12, base);
      fs.writeSync(this.fd, corpo, 0, corpo.length, base + 12);
      fs.writeSync(this.fd, preFinal, 0, 12, base);
      const seqBuf = Buffer.alloc(8);
      seqBuf.writeBigUInt64LE(BigInt(this.seq), 0);
      fs.writeSync(this.fd, seqBuf, 0, 8, OFF_SEQ);
      this.publicados += 1;
      return true;
    } catch (e) {
      this.erro = String(e.message || e);
      return false;
    }
  }
}

class LeitorCanal extends EscritorCanal {

  abrirLeitura() {
    this.fechar();
    try {
      this.fd = fs.openSync(this.caminho, 'r');
      const cab = Buffer.alloc(CABECALHO);
      fs.readSync(this.fd, cab, 0, CABECALHO, 0);
      if (cab.readUInt32LE(0) !== 1) {
        this.erro = `cabecalho invalido (versao=${cab.readUInt32LE(0)})`;
        this.fechar();
        return false;
      }
      this.tamanhoSlot = cab.readUInt32LE(4);
      this.nSlots = cab.readUInt32LE(8);
      this.erro = null;
      return true;
    } catch (e) {
      this.erro = String(e.message || e);
      this.fd = -1;
      return false;
    }
  }

  ler() {
    for (let tent = 0; tent < 3; tent += 1) {
      const r = this._tentaLer();
      if (r === false) {
        this.descartados += 1;
        continue;
      }
      return r;
    }
    return null;
  }

  _tentaLer() {
    if (this.fd < 0) return null;

    const cab = Buffer.alloc(CABECALHO);
    try {
      fs.readSync(this.fd, cab, 0, CABECALHO, 0);
    } catch (e) {
      this.erro = String(e.message || e);
      return null;
    }

    const seqGlobal = Number(cab.readBigUInt64LE(OFF_SEQ));
    if (!seqGlobal || seqGlobal === this.seq) return null;
    if (seqGlobal < this.seq) { this.seq = 0; }

    const slot = (seqGlobal - 1) % this.nSlots;
    const base = CABECALHO + slot * this.tamanhoSlot;
    const pre = Buffer.alloc(12);
    try {
      fs.readSync(this.fd, pre, 0, 12, base);
    } catch (e) {
      this.erro = String(e.message || e);
      return null;
    }
    const seqSlot = Number(pre.readBigUInt64LE(0));
    const tamanho = pre.readUInt32LE(8);
    if (seqSlot !== seqGlobal || !tamanho || tamanho > this.tamanhoSlot - 12) {
      return false;
    }
    const corpo = Buffer.alloc(tamanho);
    try {
      fs.readSync(this.fd, corpo, 0, tamanho, base + 12);
    } catch (e) {
      this.erro = String(e.message || e);
      return null;
    }
    const cab2 = Buffer.alloc(CABECALHO);
    try {
      fs.readSync(this.fd, cab2, 0, CABECALHO, 0);
    } catch (e) {
      this.erro = String(e.message || e);
      return null;
    }
    if (Number(cab2.readBigUInt64LE(OFF_SEQ)) !== seqGlobal) return false;
    const pre2 = Buffer.alloc(12);
    try {
      fs.readSync(this.fd, pre2, 0, 12, base);
    } catch (e) {
      this.erro = String(e.message || e);
      return null;
    }
    if (Number(pre2.readBigUInt64LE(0)) !== seqGlobal
        || pre2.readUInt32LE(8) !== tamanho) return false;
    this.seq = seqGlobal;
    return JSON.parse(corpo.toString('utf8'));
  }
}

module.exports = { EscritorCanal, LeitorCanal, CABECALHO, N_SLOTS, TAM_SLOT };
