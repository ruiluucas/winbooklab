// estado.js — estado local do cliente, mantido pelo push do WebSocket.
//
// REGRA DO DESENHO
//   O WebSocket chega a 10x/s. Nada de mexer no DOM dentro do onmessage: aqui so
//   se atualiza dado (barato) e se marca o que mudou (`sujo`). Quem pinta e o
//   laco de animacao em app.js, no ritmo configurado. Antes, cada mensagem virava
//   trabalho de tela — e isso aparece como travamento com o app cheio.
//
//   Este arquivo substitui as chamadas window.lab.candles/bookmap/book: nao existe
//   mais query no renderer. Tudo vem de `aplicar(msg)`.
'use strict';

(function (raiz) {
  const N = raiz.Nucleo;
  const contrato = N.contrato;
  const { BufferColunas } = N.buffer;
  const { AgregadorCandles } = N.candles;

  const Estado = {
    _criar() {
      // Cada instancia tem seu proprio agregador: trocar bucket no objeto
      // compartilhado afetaria a serie que esta na tela no meio de um update.
      return new AgregadorCandles(60, 6000);
    },

    // ---- conexao ----
    conexao: 'desconectado',      // conectando | conectado | desconectado
    url: 'ws://127.0.0.1:8765',
    recebidas: 0,
    enviadas: 0,
    ultimaMensagem: 0,            // Date.now() da ultima msg valida
    quedas: 0,

    // ---- dado ----
    buffer: new BufferColunas(2000),
    candles: null,                // criado no boot (ver _criar)
    atual: null,                  // ultimo `estado` normalizado
    raw: [],                      // [ts, mid] na ordem em que chegaram (para trocar timeframe)
    posicao: null,
    trades: [],
    stats: null,
    zonas: [],
    pernadas: 0,
    alvo: null,
    stop: null,
    sigma: null,
    sessao: 'desconhecida',       // ligada | parada | desconhecida
    modo: 'paper',
    operacao: null,               // {estado, rotulo, erro} — derivado do push (nucleo/operacao.js)

    // ---- pintura ----
    sujo: { bm: true, book: true, chart: true, painel: true, status: true },
    ultimoDesenho: { bm: 0, paineis: 0, chart: 0 },

    // Troca a capacidade do ring (configuracao). Perde o que exceder.
    //
    // DEFEITO QUE ISSO CORRIGE (auditoria 01/12/2026)
    //   Antes, cada coluna era reinserida via `push({ts, mid, ladder})`, e o
    //   `push` filtra com `if (e.ts < this.tsUltimo) return false`. Colunas
    //   cujo `ts` era anterior ao último já inserido — ou seja, QUASE TODAS,
    //   porque o laço reinsere da mais velha para a mais nova — eram
    //   descartadas silenciosamente: o ring voltava com 1 coluna, `total`
    //   recomeçava do zero e a próxima `push` real gravava no índice errado.
    //   Abrir Configurações e salvar a mesma memória reconstruía o bookmap
    //   como uma tira de colunas do passado pintada como se fosse o presente.
    //
    //   Agora a reconstrução é atômica: insere na ordem, direto nos `cols`,
    //   preservando `inicio`/`total`/`tsUltimo`/`compra`/`venda`.
    redimensionarBuffer(capacidade) {
      const cap = Math.max(2, capacidade | 0);
      if (this.buffer.capacidade === cap) return;

      const antigo = [];
      for (let i = 0; i < this.buffer.tamanho; i++) {
        const c = this.buffer.em(i);
        if (c) antigo.push(c);
      }
      // Mantém as MAIS NOVAS quando a nova capacidade é menor.
      const mantidas = antigo.slice(Math.max(0, antigo.length - cap));

      const novo = new BufferColunas(cap);
      for (const c of mantidas) {
        novo.cols[novo.total] = {
          ts: c.ts,
          mid: c.mid,
          celulas: c.celulas,
          compra: c.compra,
          venda: c.venda,
        };
        novo.total++;
      }
      novo.inicio = 0;
      novo.tsUltimo = mantidas.length ? mantidas[mantidas.length - 1].ts : -Infinity;
      this.buffer = novo;
    },

    // Aplica um frame cru do WS. Devolve o normalizado (ou null se descartado).
    aplicar(frame) {
      if (!this.candles) this.candles = this._criar();
      const env = contrato.envelope(frame);
      if (!env) return null;
      const e = env.dados;

      this.recebidas++;
      this.ultimaMensagem = Date.now();

      // Candle: o mid de cada push vira um ponto. 100 ms de resolucao ja e mais
      // fino que qualquer balde oferecido (15 s no menor).
      const ponto = this.candles.push(e.ts, e.mid);
      if (e.mid !== null && Number.isFinite(e.mid)) {
        this.raw.push([e.ts, e.mid]);
        if (this.raw.length > 20000) this.raw.splice(0, this.raw.length - 20000);
      }

      const entrou = this.buffer.push({
        ts: e.ts, mid: e.mid, ladder: e.ladder, volAgressivo: e.volAgressivo,
      });

      this.atual = e;
      this.posicao = e.posicao;
      this.stats = e.stats;
      this.zonas = e.zonas;
      this.pernadas = e.pernadas;
      this.alvo = e.alvo;
      this.stop = e.stop;
      this.sigma = e.sigma;
      if (Array.isArray(e.trades) && e.trades.length) this.trades = e.trades;
      // O estado da sessão é o que o CORE diz (ponte + ativo), não dedução do
      // app: ponta ligada sem regra autorizada não é sessão ligada.
      this.modo = e.modo || this.modo;
      this.sessao = (e.ponte === 'ligada' && e.ativo) ? 'ligada' : 'parada';

      this.sujo.bm = true;
      this.sujo.book = true;
      this.sujo.painel = true;
      this.sujo.status = true;
      if (ponto) this.sujo.chart = true;

      return { estado: e, entrou };
    },

    // Troca o bucket dos candles e reconstroi do historico cru.
    trocarTimeframe(bucketSeg) {
      this.candles = new AgregadorCandles(bucketSeg, 6000);
      this.candles.reconstruir(this.raw);
      this.sujo.chart = true;
      return this.candles.lista;
    },

    // Quantas colunas cabem numa janela de N minutos, na cadencia observada.
    // Sem query: sai da diferenca de ts entre a primeira e a ultima coluna.
    colunasDaJanela(minutos) {
      const b = this.buffer;
      if (b.tamanho < 2) return b.tamanho;
      const t0 = b.em(0).ts, t1 = b.em(b.tamanho - 1).ts;
      const span = t1 - t0;
      if (!(span > 0)) return b.tamanho;
      const porSeg = (b.tamanho - 1) / span;
      const alvo = Math.max(2, Math.round(minutos * 60 * porSeg));
      return Math.min(b.tamanho, alvo);
    },

    limparDados() {
      this.buffer.limpar();
      this.candles.limpar();
      this.raw = [];
      this.atual = null;
      this.trades = [];
      this.sujo = { bm: true, book: true, chart: true, painel: true, status: true };
    },
  };

  raiz.Estado = Estado;
})(typeof globalThis !== 'undefined' ? globalThis : this);
