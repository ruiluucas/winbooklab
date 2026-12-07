// preload.js — a unica ponte entre o renderer e o Electron.
//
// DUAS responsabilidades, e so duas:
//   1. controles da janela (minimizar/maximizar/fechar), que o renderer nao
//      consegue fazer sozinho com contextIsolation;
//   2. orquestracao da STACK (subir/derrubar MT5, ponte, core, banco) — tambem
//      e privilegio do processo principal, nao do renderer.
//
// O QUE NAO PASSA POR AQUI: dado de mercado. Livro, candles, estrategia e status
// continuam chegando pelo WebSocket, direto do core para o renderer. O renderer
// nunca ganha acesso a shell, filesystem ou banco.
'use strict';

const { contextBridge, ipcRenderer } = require('electron');

// TOKEN DO WEBSOCKET (03/12/2026)
//   O core recusa origem opaca (`file://` / `null`, que é o que o Chromium
//   manda para página carregada por `loadFile`) sem token. A API `WebSocket`
//   do navegador não aceita headers, então o token vai na query — e este é o
//   único caminho limpo para o renderer recebê-lo: `process.env` não existe
//   lá (contextIsolation ligado).
//
//   Vazio quando `WBL_WS_TOKEN` não está configurado: o renderer então não
//   anexa nada, e o core recusa a conexão com origem opaca. Falhar visível é
//   melhor que aceitar sem token.
contextBridge.exposeInMainWorld('__WBL_WS_TOKEN__',
  (process.env.WBL_WS_TOKEN || '').trim());

contextBridge.exposeInMainWorld('win', {
  min: () => ipcRenderer.send('win-min'),
  max: () => ipcRenderer.send('win-max'),
  close: () => ipcRenderer.send('win-close'),
  // Fechar com ESCOLHA (07/12/2026). O `close` acima é o fechamento padrão
  // (preserva MT5); este leva a decisão do card: 'tudo' encerra também o
  // MetaTrader e a ponte.
  fecharCom: (modo) => ipcRenderer.send('win-close', modo),
  isMax: () => ipcRenderer.invoke('win-is-max'),
  onState: (cb) => {
    const h = (_e, v) => cb(v);
    ipcRenderer.on('win-state', h);
    return () => ipcRenderer.removeListener('win-state', h);
  },
});

/**
 * Superficie da stack. Todas devolvem `{ ok, saida, estado? }` e nunca lancam:
 * uma falha de script tem de virar texto na tela, nao promise rejeitada.
 */
contextBridge.exposeInMainWorld('stack', {
  /** Estado das 4 pecas: { mt5, ponte, core, db } com { noAr, detalhe }. */
  estado: () => ipcRenderer.invoke('stack-estado'),
  /** Sobe uma peca. Idempotente: se ja esta no ar, nao mexe. */
  subir: (peca) => ipcRenderer.invoke('stack-subir', peca),
  /** Sobe na ordem mt5 -> ponte -> core, pulando o que ja esta no ar. */
  subirTudo: () => ipcRenderer.invoke('stack-subir-tudo'),
  /** Derruba na ordem inversa. `{ comBanco: true }` inclui o banco. */
  derrubar: (opcoes) => ipcRenderer.invoke('stack-derrubar', opcoes),
  /** Abre/religa o app quando ele NÃO é a janela atual (dev, duas janelas). */
  abrirApp: () => ipcRenderer.invoke('stack-abrir-app'),
  /**
   * Liga CORE/MT5 se ainda faltar. Chamado UMA vez no arranque da tela.
   * Separado de `subirTudo` porque o arranque não pode bloquear a janela 97 s:
   * a UI pinta primeiro e chama isto em seguida.
   */
  arranque: () => ipcRenderer.invoke('stack-arranque'),
});

/**
 * REPLAY — leitura dos JSON de pesquisa que o `research/exporta_replay.py`
 * grava em `data/replay/`.
 *
 * NAO e acesso a filesystem. O handler do processo principal valida `dia`
 * contra `^\d{8}$` e `arquivo` contra `^[A-Za-z0-9_.-]+\.json$`, resolve dentro
 * de `data/replay/` e recusa qualquer coisa que escape dessa raiz. O renderer
 * so consegue pedir "o bloco X do dia Y" — nunca um caminho.
 */
contextBridge.exposeInMainWorld('replay', {
  /** Lista os dias disponiveis (pastas com nome de 8 digitos). */
  dias: () => ipcRenderer.invoke('replay-dias'),
  /** Le um JSON de dentro de um dia. */
  ler: (dia, arquivo) => ipcRenderer.invoke('replay-ler', dia, arquivo),
});
