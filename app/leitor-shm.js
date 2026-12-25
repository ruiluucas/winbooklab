'use strict';

const fs = require('node:fs');

const CABECALHO = 64;
const OFF_TAM_SLOT = 4;
const OFF_N_SLOTS = 8;
const OFF_SEQ_GLOBAL = 16;

class LeitorSHM {
  constructor(caminho) {
    this.caminho = caminho || process.env.WBL_SHM || '/dev/shm/winbooklab';
    this.fd = -1;
    this.tamanhoSlot = 0;
    this.nSlots = 0;
    this.ultimaSeq = 0;
    this.lidos = 0;
    this.descartados = 0;
    this.saltos = 0;
    this.reinicios = 0;
    this.erro = null;
  }

  abrir() {
    this.fechar();
    try {
      this.fd = fs.openSync(this.caminho, 'r');
    } catch (e) {
      this.erro = String(e.message || e);
      return false;
    }
    const cab = Buffer.alloc(CABECALHO);
    try {
      fs.readSync(this.fd, cab, 0, CABECALHO, 0);
    } catch (e) {
      this.erro = String(e.message || e);
      this.fechar();
      return false;
    }
    const versao = cab.readUInt32LE(0);
    this.tamanhoSlot = cab.readUInt32LE(OFF_TAM_SLOT);
    this.nSlots = cab.readUInt32LE(OFF_N_SLOTS);
    if (versao !== 1 || !this.tamanhoSlot || !this.nSlots) {
      this.erro = `cabecalho invalido (versao=${versao})`;
      this.fechar();
      return false;
    }
    this.erro = null;
    return true;
  }

  fechar() {
    if (this.fd >= 0) {
      try { fs.closeSync(this.fd); } catch {  }
      this.fd = -1;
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
    const seqGlobal = Number(cab.readBigUInt64LE(OFF_SEQ_GLOBAL));
    if (!seqGlobal) return null;
    if (seqGlobal === this.ultimaSeq) return null;
    if (seqGlobal < this.ultimaSeq) {
      this.reinicios += 1;
      this.ultimaSeq = 0;
    }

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

    if (seqSlot !== seqGlobal || tamanho === 0 || tamanho > this.tamanhoSlot - 12) {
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
    if (Number(cab2.readBigUInt64LE(OFF_SEQ_GLOBAL)) !== seqGlobal) return false;

    const pre2 = Buffer.alloc(12);
    try {
      fs.readSync(this.fd, pre2, 0, 12, base);
    } catch (e) {
      this.erro = String(e.message || e);
      return null;
    }
    const seqSlot2 = Number(pre2.readBigUInt64LE(0));
    const tamanho2 = pre2.readUInt32LE(8);
    if (seqSlot2 !== seqGlobal || tamanho2 !== tamanho) return false;

    if (this.ultimaSeq > 0 && seqGlobal > this.ultimaSeq + 1) {
      this.saltos += seqGlobal - this.ultimaSeq - 1;
    }
    this.ultimaSeq = seqGlobal;
    this.lidos += 1;
    return new Uint8Array(corpo);
  }

  stats() {
    return {
      caminho: this.caminho,
      lidos: this.lidos,
      descartados: this.descartados,
      saltos: this.saltos,
      reinicios: this.reinicios,
      ultimaSeq: this.ultimaSeq,
      erro: this.erro,
    };
  }
}

module.exports = { LeitorSHM, CABECALHO };
