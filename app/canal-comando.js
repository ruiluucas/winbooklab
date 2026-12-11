'use strict';

/** Escreve comandos no canal de comando do core e le a resposta.
 *
 * O core le `/dev/shm/winbooklab.cmd` e responde em `/dev/shm/winbooklab.rsp`.
 * O formato do anel esta em core/python/winbookcore/canal/comando.py:
 *
 *   cabecalho 64 B: u32 versao | u32 tamSlot | u32 nSlots | u32 rsv
 *                   u64 seqGlobal | u64 rsv | 32 B rsv
 *   slot:          u64 seq | u32 tamanho | corpo JSON
 *
 * POR QUE UM ARQUIVO SO PARA ESCREVER E OUTRO PARA LER
 *   O mesmo processo escreve e le (o core). Num anel unico, escritor e
 *   leitor compartilhariam a sequencia e o core nao saberia distinguir
 *   "minha resposta" de "meu comando". Dois aneis, e o `id` do comando
 *   liga os dois.
 *
 * ESCOLHA DE ID
 *   `epoch` = ms do arranque deste processo, `id` = contador. O core so
 *   executa (epoch, id) maior que o ultimo. Isso sobrevive ao reinicio do
 *   core (que perde o arquivo) e NAO reexecuta um comando antigo se o app
 *   reiniciar (epoch novo, maior).
 */

const fs = require('node:fs');
const path = require('node:path');

const CABECALHO = 64;
const N_SLOTS = 32;
const TAM_SLOT = 16 * 1024;          // mesmo valor de comando.py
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
      try { fs.closeSync(this.fd); } catch { /* */ }
      this.fd = -1;
    }
  }

  /** Grava um objeto JSON num slot e publica a sequencia no cabecalho. */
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
    pre.writeBigUInt64LE(BigInt(this.seq), 0);
    pre.writeUInt32LE(corpo.length, 8);
    try {
      // cabecalho do slot primeiro, sequencia global por ultimo: quem le ve
      // os dois diferentes enquanto o corpo nao esta inteiro
      fs.writeSync(this.fd, pre, 0, 12, base);
      fs.writeSync(this.fd, corpo, 0, corpo.length, base + 12);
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
  /** Mesmo layout, aberto para leitura. Usado no `.rsp`. */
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
    if (this.fd < 0) return null;
    // o cabecalho inteiro: o u64 da sequencia anda no offset 16, entao
    // ler so 16 bytes deixa o `readBigUInt64LE(16)` fora do buffer
    const cab = Buffer.alloc(CABECALHO);
    try {
      fs.readSync(this.fd, cab, 0, CABECALHO, 0);
    } catch (e) {
      this.erro = String(e.message || e);
      return null;
    }
    // `OFF_SEQ` = 16, e o u64 da sequencia comeca nele; nao em OFF_SEQ-8.
    // Esse deslocamento de 8 bytes foi bug de leitura de propriedade que
    // devolvia sempre 0 e fazia o leitor dizer "nada a ler".
    const seqGlobal = Number(cab.readBigUInt64LE(OFF_SEQ));
    if (!seqGlobal || seqGlobal === this.seq) return null;
    if (seqGlobal < this.seq) { this.seq = 0; }   // produtor reiniciou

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
      return null;
    }
    const corpo = Buffer.alloc(tamanho);
    try {
      fs.readSync(this.fd, corpo, 0, tamanho, base + 12);
    } catch (e) {
      this.erro = String(e.message || e);
      return null;
    }
    this.seq = seqGlobal;
    return JSON.parse(corpo.toString('utf8'));
  }
}

module.exports = { EscritorCanal, LeitorCanal, CABECALHO, N_SLOTS, TAM_SLOT };
