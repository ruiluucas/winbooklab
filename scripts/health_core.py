"""Healthcheck do core: a coleta avança, não só "o socket abriu".

POR QUE ISTO EXISTE (auditoria 02/12/2026, 2ª passada)
    O healthcheck do compose era:

        python3 -c "import socket; s=socket.create_connection(('127.0.0.1',8765),3); s.close()"

    Isso prova que há alguém escutando — e nada mais. Um core com o
    WebSocket aberto e a coleta morta responde `healthy` para sempre.

    Este projeto já foi enganado exatamente assim: em 23/11/2026 ficaram
    130.520 ticks parados desde 10:04 e a tela parecia saudável, porque o
    contador acumulado congelado é indistinguível de "está tudo bem".

    Agora o health lê o estado PUBLICADO e exige dado recente:
      - `tick_ok` / `book_ok` do próprio core (limite interno), E
      - idade abaixo de `WBL_HEALTH_IDADE_MAX_S` (limite externo, do operador).

    O segundo existe porque o core pode ter religado a coleta e ainda assim
    servir um estado antigo: quem decide o que é "recente o bastante" para
    a operação é quem opera, não o processo.

LIMITES POR AMBIENTE
    `WBL_HEALTH_IDADE_MAX_S`  idade máxima do último tick/book, em segundos.
                              Padrão **10 s**, não 120 (corrigido 02/12/2026).
                              Por quê: o próprio core marca `book_ok=False`
                              em `LIMITE_S = 5 s` (coletar_snapshot.py:48).
                              Um health com limite de 120 s discordaria do
                              processo que ele vigia — diria "saudável"
                              enquanto o core já se declarava degradado.
                              O padrão do health fica em 2× o do core: dá
                              folga para a variação normal do pregão sem
                              contradizer a fonte. Quem quiser mais
                              tolerância sobe `WBL_HEALTH_IDADE_MAX_S`, mas
                              aí está escolhendo discordar do core.
    `WBL_HEALTH_LEITURA_S`    timeout da conexão WS (padrão 5).

SAÍDA
    0 = saudável (coleta avançando dentro do limite)
    1 = degradado (WS responde mas o dado está velho) — o motivo vai no stdout
    2 = sem resposta (nenhum frame em `WBL_HEALTH_LEITURA_S`)

PENSADO PARA O DOCKER: sem argumentos, sem dependência, stdlib só. Não
importa `winbookcore` de propósito — um health que quebra quando o pacote
está mal instalado reportaria `unhealthy` por motivo errado.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys

HOST = os.getenv("WBL_HEALTH_HOST", "127.0.0.1")
PORTA = int(os.getenv("WBL_HEALTH_PORTA", os.getenv("WBL_WS_PORT", "8765")))
LEITURA_S = float(os.getenv("WBL_HEALTH_LEITURA_S", "5"))
IDADE_MAX_S = float(os.getenv("WBL_HEALTH_IDADE_MAX_S", "10"))


async def _um_frame() -> dict | None:
    """Conecta, pede um frame de estado e devolve `dados`.

    Usa o cliente `picows` do próprio projeto (05/12/2026).
        Antes: `import websockets` — uma SEGUNDA pilha de WebSocket dentro da
        imagem, ao lado do `picows` que serve. Duas implementações versionando
        o mesmo protocolo por conta própria é dívida silenciosa: um bug de
        framing reproduzido numa e não na outra faz o health mentir sobre um
        core que serviria bem.

    O timeout é curto de propósito: health que demora é health que atrasa o
    Docker.
    """
    from winbookcore.cliente_ws import pedir

    bruto = await pedir(f"ws://{HOST}:{PORTA}", None, timeout_s=LEITURA_S)
    if bruto is None:
        return None
    msg = json.loads(bruto)
    if msg.get("tipo") != "estado":
        return None
    return msg.get("dados") or {}


def avaliar(dados: dict) -> tuple[bool, str]:
    """(saudável, motivo). Separado do I/O para ser testável sem socket.

    ONDE ESTÃO OS CAMPOS (03/12/2026 — defeito medido)
        A versão anterior lia `dados["stats"]["idade_tick_s"]`. Mas `stats`
        no contrato é o do A9: `{n, total, mediana, acerto}`. Os campos de
        COLETA vivem em `dados["coleta"]`:

            coleta = {n_tick, n_snap, tick_ok, book_ok, idade_tick_s,
                      idade_book_s, lat_med, lat_p95, uptime, ...}

        Resultado: `idade_tick_s` era SEMPRE None, e o health respondia
        "nenhum tick nem book recebido desde o boot" com 33.807 ticks
        chegando e gravando. O container ficava `unhealthy` com a coleta
        perfeita — alarme falso permanente, que é pior que alarme nenhum:
        treina o operador a ignorar o vermelho.

        Fallback para `stats` mantido: se algum caminho publicar os campos
        lá (replay, teste antigo), continua funcionando.
    """
    coleta = dados.get("coleta") or {}
    stats = dados.get("stats") or {}
    idade_t = coleta.get("idade_tick_s")
    idade_b = coleta.get("idade_book_s")
    if idade_t is None:
        idade_t = stats.get("idade_tick_s")
    if idade_b is None:
        idade_b = stats.get("idade_book_s")
    # MARCADORES VÊM DA COLETA, não do A9. `stats` não tem `tick_ok`.
    tick_ok = coleta.get("tick_ok", stats.get("tick_ok", True))
    book_ok = coleta.get("book_ok", stats.get("book_ok", True))

    # `None` = nunca chegou. Não é "zero segundos", é ausência de dado.
    if idade_t is None and idade_b is None:
        return False, "nenhum tick nem book recebido desde o boot"
    if idade_t is None:
        return False, "tick nunca chegou"
    if idade_b is None:
        return False, "book nunca chegou"

    pior = max(float(idade_t), float(idade_b))
    if pior > IDADE_MAX_S:
        qual = "tick" if float(idade_t) >= float(idade_b) else "book"
        return False, (f"{qual} sem atualizar há {pior:.0f}s "
                       f"(limite {IDADE_MAX_S:.0f}s)")

    # O próprio core já julga os fluxos; respeitamos o veredito dele para
    # não discordar de quem vê o dado de dentro.
    if not tick_ok:
        return False, f"core marcou tick_ok=false (idade {idade_t}s)"
    # `book_ok` — a VARIÁVEL calculada acima, não `stats.get("book_ok")`
    # (04/12/2026 — achado N4). `stats` é o bloco do A9
    # (`{n, total, mediana, acerto}`) e não tem este campo: reler de lá
    # devolvia o default `True` e o health dizia saudável com o book parado.
    #
    # Mesma classe do defeito que este arquivo já corrigiu para
    # `idade_tick_s` — ler `stats` onde o dado mora em `coleta`.
    if not book_ok:
        return False, f"core marcou book_ok=false (idade {idade_b}s)"

    return True, f"tick {float(idade_t):.1f}s, book {float(idade_b):.1f}s"


def main() -> int:
    try:
        dados = asyncio.run(_um_frame())
    except Exception as e:  # noqa: BLE001 — health nunca estoura, sempre responde
        print(f"sem resposta do core em ws://{HOST}:{PORTA}: "
              f"{type(e).__name__}: {str(e)[:120]}")
        return 2

    if dados is None:
        print("conectou mas o primeiro frame não é de estado")
        return 2

    ok, motivo = avaliar(dados)
    print(motivo)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
