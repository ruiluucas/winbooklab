// operacao.js — UM estado de operação, vindo do core.
//
// POR QUE ISTO EXISTE
//   Antes o app tinha três controles: botão ▶ (ligar a estratégia), botão ■
//   (parar) e um toggle paper/real. Ligar a ponta (ler o MT5) e ligar a regra
//   eram coisas separadas — dois botões para uma decisão só. Agora o core
//   publica o estado real da operação e o app desenha UM botão a partir dele:
//
//       ponte: "ligada"  + ativo: true   -> ligado (operação rodando)
//       ponte: "ligando"                 -> ligando
//       ponte: "desligada"               -> parado
//       ponte_erro                       -> falhou: <motivo>
//
//   A tela não decide nada: ela REPETE o core. Se o operador clicou e o core
//   ainda está abrindo as conexões, o botão mostra "ligando" porque o core diz
//   isso — não porque o app torceu.
//
// HISTÓRICO CURTO
//   Um clique no ligar envia o comando e o próximo push pode ainda ser o de
//   antes (o core leva ~1 s para abrir as duas conexões). Guardar o último
//   estado NÃO-parado por ~2 s evita o botão piscar de volta para "parado"
//   no meio do clique.
'use strict';

(function () {
  const _N = Nucleo._le('ponte');

  // Quanto tempo um estado não-parado recente continua valendo, em ms.
  const VALIDADE_MS = 2500;

  const ROTULO = {
    parado: 'parado',
    ligando: 'ligando…',
    ligado: 'ligado',
    falhou: 'falhou',
    desconhecido: '—',
  };

  // (dados normalizados do contrato, agora_ms, memoria) -> {estado, rotulo, erro}
  // `memoria` (opcional) é mutada: {estado, rotulo, erro, em}.
  function derivar(e, agora = Date.now(), memoria = null) {
    // `ponte` já vem normalizado pelo contrato: boolean.
    const leitura = !!(e && e.ponte);
    const erro = (e && e.ponteErro) || null;
    let estado;

    if (leitura && e.ativo === true) estado = 'ligado';
    else if (e && e.pendente) estado = 'ligando';      // comando enviado, sem resposta
    else if (leitura) estado = 'ligando';              // conexões abertas, regra ainda aquecendo
    else if (erro) estado = 'falhou';
    else if (!e) estado = 'desconhecido';
    else estado = 'parado';

    if (memoria) {
      const recente = memoria.em && (agora - memoria.em) < VALIDADE_MS;
      if (estado === 'parado' && recente && memoria.estado !== 'parado') {
        // O push ainda é o de antes do clique: o core leva ~1 s para abrir.
        return { estado: memoria.estado, rotulo: memoria.rotulo, erro: memoria.erro };
      }
    }
    const r = { estado, rotulo: ROTULO[estado], erro };
    if (memoria) {
      memoria.estado = r.estado;
      memoria.rotulo = r.rotulo;
      memoria.erro = r.erro;
      memoria.em = agora;
    }
    return r;
  }

  // O que o clique faz. O botão é um só: parado -> liga; ligado -> para.
  // Shift no clique continua sendo o caminho do modo REAL (com CONFIRMO) —
  // inclusive com a operação já ligada em paper, para trocar de modo.
  function acao(estado, comShift = false) {
    if (comShift) return { cmd: 'ligar', modo: 'real', shifts: true };
    if (estado === 'ligado' || estado === 'ligando') return { cmd: 'parar' };
    return { cmd: 'ligar', modo: 'paper' };
  }

  _N._publica('operacao', {
    VALIDADE_MS, ROTULO, derivar, acao,
  });
})();
