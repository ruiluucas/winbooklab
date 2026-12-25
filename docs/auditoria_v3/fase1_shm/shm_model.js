'use strict';
// Leitor de referencia do protocolo SHM (docs/SPEC_SHM.md §5), usado pelo
// teste concorrente Python+Node. Nao importa app/ nem core/.

const fs = require('node:fs');

const VERSAO = 1;
const CABECALHO = 64;
const OFF_SEQ_GLOBAL = 16;
const MARCA_EM_ESCRITA = 0xFFFFFFFF;

function u64(buf, off) { return Number(buf.readBigUInt64LE(off)); }

class LeitorSHM {
  constructor(caminho, maxTentativas = 3) {
    this.caminho = caminho;
    this.fd = -1;
    this.tamanhoSlot = 0;
    this.nSlots = 0;
    this.ultimaSeq = 0;
    this.lidos = 0;
    this.descartados = 0;
    this.saltos = 0;
    this.reinicios = 0;
    this.erro = null;
    this.maxTentativas = maxTentativas;
  }

  abrir() {
    try {
      this.fd = fs.openSync(this.caminho, 'r');
    } catch (e) {
      this.erro = String(e.message || e);
      return false;
    }
    const cab = Buffer.alloc(CABECALHO);
    if (fs.readSync(this.fd, cab, 0, CABECALHO, 0) < 24) {
      this.erro = 'cabecalho curto';
      this.fechar();
      return false;
    }
    const versao = cab.readUInt32LE(0);
    const tam = cab.readUInt32LE(4);
    const n = cab.readUInt32LE(8);
    if (versao !== VERSAO || !tam || !n) {
      this.erro = `cabecalho invalido (versao=${versao})`;
      this.fechar();
      return false;
    }
    this.tamanhoSlot = tam;
    this.nSlots = n;
    this.erro = null;
    return true;
  }

  fechar() {
    if (this.fd >= 0) { try { fs.closeSync(this.fd); } catch { } this.fd = -1; }
  }

  ler() {
    if (this.fd < 0) return null;
    for (let t = 0; t < this.maxTentativas; t++) {
      const cab0 = Buffer.alloc(CABECALHO);
      fs.readSync(this.fd, cab0, 0, CABECALHO, 0);
      const g1 = u64(cab0, OFF_SEQ_GLOBAL);
      if (!g1) return null;
      if (g1 === this.ultimaSeq) return null;
      if (g1 < this.ultimaSeq) { this.reinicios += 1; this.ultimaSeq = 0; }
      const slot = (g1 - 1) % this.nSlots;
      const base = CABECALHO + slot * this.tamanhoSlot;
      const pre = Buffer.alloc(12);
      fs.readSync(this.fd, pre, 0, 12, base);
      const seqSlot = u64(pre, 0);
      const tam = pre.readUInt32LE(8);
      if (seqSlot !== g1 || tam === 0 || tam === MARCA_EM_ESCRITA
          || tam > this.tamanhoSlot - 12) {
        this.descartados += 1;
        continue;
      }
      const corpo = Buffer.alloc(tam);
      fs.readSync(this.fd, corpo, 0, tam, base + 12);
      // revalidacao pos-copia (SPEC §5.5)
      const cab1 = Buffer.alloc(CABECALHO);
      fs.readSync(this.fd, cab1, 0, CABECALHO, 0);
      const g2 = u64(cab1, OFF_SEQ_GLOBAL);
      const pre2 = Buffer.alloc(12);
      fs.readSync(this.fd, pre2, 0, 12, base);
      const seqSlot2 = u64(pre2, 0);
      const tam2 = pre2.readUInt32LE(8);
      if (g2 !== g1 || seqSlot2 !== g1 || tam2 !== tam) {
        this.descartados += 1;
        continue;
      }
      this.saltos += this.ultimaSeq && g1 > this.ultimaSeq ? g1 - this.ultimaSeq - 1 : 0;
      this.ultimaSeq = g1;
      this.lidos += 1;
      return corpo;
    }
    return null;
  }

  stats() {
    return { lidos: this.lidos, descartados: this.descartados,
      saltos: this.saltos, reinicios: this.reinicios,
      ultimaSeq: this.ultimaSeq, erro: this.erro };
  }
}

module.exports = { LeitorSHM, VERSAO, CABECALHO, MARCA_EM_ESCRITA };
