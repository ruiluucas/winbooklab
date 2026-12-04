"""Política de acesso ao WebSocket do core: origem permitida e token.

POR QUE (03/12/2026 — achado de segurança)
    `ServidorWS.iniciar()` fazia `def fabrica(_request): return _Cliente(self)`
    — o request era DESCARTADO. Qualquer processo local, e qualquer página
    aberta no navegador do usuário, abria um WebSocket em 127.0.0.1:8765 e
    recebia o estado do mercado e podia mandar comandos.

    Um WebSocket não respeita CORS: o navegador permite a conexão e cabe ao
    SERVIDOR recusar. Sem checar `Origin`, a única barreira era o loopback —
    e o loopback não protege contra uma página web.

MEDIÇÃO QUE DEFINIU A LISTA (não é suposição)
    Sondando o handshake com os Origin que cada caminho do app produz:

        http://localhost:5173     <- dev (app/main.js: loadURL)
        http://127.0.0.1:5173     <- dev, variante
        file://                   <- build (app/main.js: loadFile)
        null                      <- build, como o Chromium serializa file://
        https://evil.example      <- externo
        (ausente)                 <- healthcheck e scripts

O CASO `file://` / `null` — E POR QUE ELE EXIGE TOKEN
    `loadFile()` abre a página com esquema `file:`. O Chromium manda
    `Origin: null` (ou `file://`) nesse caso — e manda IGUAL para um iframe
    sandboxed, um `data:` ou um `blob:`. Aceitar `null` só pela origem
    aceitaria qualquer página que conseguisse se declarar nula: a lista
    viraria "aceita todo mundo que se esconde".

    Por isso: origem `file://`/`null` NÃO basta. Recebe `ACEITA_SEM_TOKEN`
    apenas quando o handshake traz o token combinado (`WBL_WS_TOKEN`).
    Origem http/https em lista de confiança (`localhost`) é aceita sem token:
    ali a origem prova alguma coisa, porque o navegador só a manda para
    páginas daquele sítio.

    Sem `WBL_WS_TOKEN` configurado, `file://`/`null` são RECUSADOS. É o modo
    seguro por omissão — o app em build precisa de token para funcionar, e
    quem não configurou recebe a recusa em vez do silêncio.
"""
from __future__ import annotations

import hmac
import os

#: Origens http/https que identificam o app com segurança.
#:
#: O navegador só envia o `Origin` de uma página daquele sítio, então uma
#: página externa não consegue forjá-lo. Estas são as do servidor de
#: desenvolvimento do Vite (`app/main.js: PORTA_DEV`, default 5173).
ORIGENS_CONFIAVEIS = frozenset({
    "http://localhost:5173",
    "http://127.0.0.1:5173",
})

#: Origens que o Chromium manda para páginas de esquema local.
#: NÃO identificam quem é: iframe sandboxed, `data:` e `blob:` mandam igual.
#: Aceitas SÓ com token.
ORIGENS_OPACAS = frozenset({"null", "file://"})

#: Nome do parâmetro de query que carrega o token.
#:
#: POR QUE QUERY E NÃO HEADER (03/12/2026 — medido no app)
#:   A API `WebSocket` do navegador NÃO aceita headers: `new WebSocket(url)`
#:   é a única forma, e `app/renderer/nucleo/reconexao.js:68` usa exatamente
#:   isso. Um token em header seria invisível para o único cliente que
#:   precisa dele.
#:
#:   Custo: a URL fica no histórico do processo e em log de proxy. Como é
#:   loopback e o tráfego não sai da máquina, o risco é aceitável — está
#:   registrado aqui para quem for revisar.
PARAM_TOKEN = "token"

#: Header, para clientes que CONSIGAM mandar (scripts, healthcheck com
#: biblioteca que permita headers). Fora de `Sec-*`: esses são reservados ao
#: protocolo e a página não os escreve.
HEADER_TOKEN = "x-wbl-token"

#: Nome da variável de ambiente com o token compartilhado.
ENV_TOKEN = "WBL_WS_TOKEN"


def token_esperado() -> str | None:
    """O token configurado, ou None. Lido a cada chamada: teste pode trocar."""
    valor = os.environ.get(ENV_TOKEN, "").strip()
    return valor or None


def normaliza_origem(origem: str | None) -> str | None:
    """Compara sem caixa e sem barra final. `None` continua `None`.

    NÃO usar `rstrip("/")` (03/12/2026 — defeito medido): `"file://"` vira
    `"file:"`, e a origem opaca nunca casa com a lista. Só a barra ÚNICA
    final de uma origem com host (`http://a:1/`) é removida.
    """
    if origem is None:
        return None
    limpo = origem.strip().lower()
    if limpo.endswith("/") and not limpo.endswith("//"):
        limpo = limpo[:-1]
    return limpo or None


def _token_confere(recebido: str | None) -> bool:
    """Comparação em tempo constante — `==` vaza o tamanho do prefixo certo."""
    esperado = token_esperado()
    if esperado is None:
        return False
    if not recebido:
        return False
    return hmac.compare_digest(recebido, esperado)


def _token_da_query(path: str | bytes | None) -> str | None:
    """Extrai `?token=...` do caminho do handshake.

    BYTES, NÃO STR (04/12/2026 — defeito medido em produção)
        O picows 2.3.2 entrega `request.path` como BYTES:

            path = b'/?token=abc123'

        A versão anterior chamava `urlparse(path)` direto. Com bytes, o
        `except ValueError` não cobria o caso e a função devolvia None
        SEMPRE no servidor real — o token que o app mandava era jogado fora
        e a conexão recusada com "origem opaca file:// sem token valido".

        Os testes não pegaram porque passavam `str`: a política era testada
        no formato que o teste escolhia, não no que o servidor recebia.
        Agora aceita os dois — nunca se sabe quem chama.
    """
    if not path:
        return None
    from urllib.parse import parse_qs, urlparse

    if isinstance(path, (bytes, bytearray)):
        try:
            path = bytes(path).decode("latin-1")
        except Exception:  # noqa: BLE001 — path corrompido é "sem token"
            return None
    try:
        q = parse_qs(urlparse(path).query)
    except (ValueError, TypeError):
        return None
    valores = q.get(PARAM_TOKEN)
    return valores[0] if valores else None


def avalia_handshake(headers: dict | None,
                     path: str | None = None) -> tuple[bool, str]:
    """(aceito, motivo). Nunca levanta — o chamador só recusa a conexão.

    Ordem de decisão:
      1. sem `Origin` -> aceita (healthcheck, scripts, cliente local direto).
         Um navegador SEMPRE manda Origin em WebSocket, então a ausência
         indica cliente que não é página; e se for um cliente hostil local, a
         origem não o barraria de qualquer forma.
      2. origem http/https em `ORIGENS_CONFIAVEIS` -> aceita sem token.
      3. origem opaca (`null`, `file://`) -> aceita SÓ com token válido.
      4. qualquer outra (inclusive http externo) -> recusa.
    """
    if not headers:
        return True, "sem headers: cliente nao-navegador"

    # O picows PRESERVA a capitalização ("Origin"), por isso normalizei para
    # minúsculas: ler `headers.get("origin")` devolvia None em silêncio e
    # fazia todo mundo parecer "sem Origin" (medido ao depurar este módulo).
    # Chaves E valores podem chegar em bytes (picows 2.3.2). Comparar bytes
    # com str dava "sem Origin" silencioso — o cliente parecia não-navegador.
    def _txt(v) -> str:
        return v.decode("latin-1") if isinstance(v, (bytes, bytearray)) else str(v)

    norm = {_txt(k).lower(): _txt(v) for k, v in dict(headers).items()}

    origem = normaliza_origem(norm.get("origin"))
    if origem is None:
        return True, "sem Origin: cliente nao-navegador"

    if origem in ORIGENS_CONFIAVEIS:
        return True, f"origem confiavel: {origem}"

    if origem in ORIGENS_OPACAS:
        # Token do header (scripts) OU da query (app build, que não tem header).
        token = norm.get(HEADER_TOKEN) or _token_da_query(path)
        if _token_confere(token):
            return True, f"origem opaca {origem} com token"
        if token_esperado() is None:
            return False, (
                f"origem opaca {origem} recusada: {ENV_TOKEN} nao configurado "
                f"(iframe sandboxed e data: mandam a mesma origem)")
        return False, f"origem opaca {origem} sem token valido"

    return False, f"origem externa recusada: {origem}"
