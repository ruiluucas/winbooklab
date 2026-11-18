// reconexao.js — politica de reconexao com backoff e fachada sobre o WebSocket.
//
// REQUISITO: se o WS cair, mostrar 'desconectado' e tentar de novo a cada 2 s.
// Backoff: 2 s fixo nas primeiras tentativas, dobrando ate 30 s. "A cada 2 s" e o
// comportamento no caso comum (container reiniciando leva < 2 s); o teto evita
// martelar um core que vai ficar horas fora.
//
// Puro: a espera e devolvida em ms, entao o teste roda sem esperar de verdade.
'use strict';

(function () {
  const _N = Nucleo._le('ponte');

  class PoliticaReconexao {
    constructor({ base = 2000, max = 30000, fator = 2 } = {}) {
      this.base = base;
      this.max = max;
      this.fator = fator;
      this.tentativas = 0;
    }

    // Proxima espera em ms, e incrementa o contador.
    proxima() {
      const espera = Math.min(this.max, this.base * Math.pow(this.fator, this.tentativas));
      this.tentativas++;
      return espera;
    }

    // Conexao abriu: volta ao ritmo base.
    reset() { this.tentativas = 0; }
  }

  // Fachada sobre WebSocket que expoe estado observavel ao app.
  // onEstado: 'conectando' | 'conectado' | 'desconectado'
  // onMensagem: texto bruto do frame (o parse fica com o chamador)
  // onLog: linha de diagnostico
  class ClienteWS {
    constructor(url, { onMensagem, onEstado, onLog, politica, WebSocketImpl } = {}) {
      this.url = url;
      this.onMensagem = onMensagem || (() => {});
      this.onEstado = onEstado || (() => {});
      this.onLog = onLog || (() => {});
      this.pol = politica || new PoliticaReconexao();
      this.WS = WebSocketImpl || (typeof WebSocket !== 'undefined' ? WebSocket : null);
      this.ws = null;
      this.estado = 'desconectado';
      this.timer = null;
      this.parado = false;
      this.recebidas = 0;
      this.enviadas = 0;
    }

    _muda(novo) {
      if (this.estado === novo) return;
      this.estado = novo;
      this.onEstado(novo);
    }

    conectar() {
      this.parado = false;
      if (this.timer) { clearTimeout(this.timer); this.timer = null; }
      if (!this.WS) {
        this._muda('desconectado');
        this.onLog('WebSocket indisponivel neste runtime');
        return;
      }
      this._muda('conectando');
      let ws;
      try {
        ws = new this.WS(this.url);
      } catch (e) {
        this.onLog('falha ao abrir: ' + (e && e.message));
        this._agenda();
        return;
      }
      this.ws = ws;

      ws.onopen = () => {
        this.pol.reset();
        this._muda('conectado');
        this.onLog('conectado em ' + this.url);
      };
      ws.onmessage = (ev) => {
        this.recebidas++;
        this.onMensagem(typeof ev.data === 'string' ? ev.data : String(ev.data));
      };
      ws.onerror = () => { /* onclose vem depois; o log fica no close */ };
      ws.onclose = (ev) => {
        this.ws = null;
        if (this.parado) { this._muda('desconectado'); return; }
        this.onLog(`conexao caiu${ev && ev.code ? ' (' + ev.code + ')' : ''}`);
        this._muda('desconectado');
        this._agenda();
      };
    }

    _agenda() {
      if (this.parado) return;
      const espera = this.pol.proxima();
      this.onLog(`reconectando em ${espera} ms (tentativa ${this.pol.tentativas})`);
      if (this.timer) clearTimeout(this.timer);
      this.timer = setTimeout(() => { this.timer = null; if (!this.parado) this.conectar(); }, espera);
    }

    // Envia objeto JSON. true se saiu pelo socket.
    enviar(obj) {
      if (!this.ws || this.ws.readyState !== 1) {         // 1 = OPEN
        this.onLog('sem conexao: comando nao enviado');
        return false;
      }
      try {
        this.ws.send(JSON.stringify(obj));
        this.enviadas++;
        return true;
      } catch (e) {
        this.onLog('falha ao enviar: ' + (e && e.message));
        return false;
      }
    }

    // Encerra de vez (app fechando). Nao reconecta.
    encerrar() {
      this.parado = true;
      if (this.timer) { clearTimeout(this.timer); this.timer = null; }
      if (this.ws) {
        try { this.ws.close(); } catch { /* ja fechado */ }
        this.ws = null;
      }
      this._muda('desconectado');
    }
  }

  _N._publica('reconexao', { PoliticaReconexao, ClienteWS });
})();
