from __future__ import annotations

import logging
import threading
import time

from ..aplicacao.coletar_snapshot import ColetarSnapshot, EstadoDeMercado
from ..aplicacao.sessao import SessaoA9
from ..dominio.cursor_fita import CursorFita
from ..dominio.recuperacao_fita import (
    CursorDeRecuperacao,
    LOTE_RECUPERACAO,
    ORCAMENTO_RECUPERACAO_S,
)

_CURSOR_RECUPERACAO = CursorDeRecuperacao()

def cursor_de_recuperacao() -> CursorDeRecuperacao:
    return _CURSOR_RECUPERACAO

def semear_cobertura(persistencia, simbolo: str, agora_s: int,
                     janela_max_s: int = 3600) -> int | None:
    try:
        lido = persistencia.ler_cobertura(simbolo)
    except Exception as e:  # noqa: BLE001
        log.warning("[cobertura] leitura no boot falhou: %s", str(e)[:120])
        return None
    if lido is None:
        log.info("[cobertura] sem registro no banco: primeira sessão")
        return None
    if lido > agora_s:
        log.error("[cobertura] registro no FUTURO (%ds a frente de agora): "
                  "ignorado — semear assim faria tudo parecer coberto", 
                  lido - agora_s)
        return None
    atraso = agora_s - lido
    if atraso > janela_max_s:
        log.warning("[cobertura] último coberto há %ds (> %ds): furo grande "
                    "demais para recuperar sozinho; será declarado lacuna",
                    atraso, janela_max_s)
        return None
    _CURSOR_RECUPERACAO.semear(lido)
    log.info("[cobertura] semeado em %d (%ds atrás): o furo desde então "
             "será recuperado ao ligar", lido, atraso)
    return lido

def zerar_recuperacao_para_teste() -> None:
    global _CURSOR_RECUPERACAO
    _CURSOR_RECUPERACAO = CursorDeRecuperacao()
from ..portas.fonte_mercado import ErroDeFonte

log = logging.getLogger("core.coletor")

INTERVALO_MS = 100
INTERVALO_TICK_S = 0.05
FALHAS_PARA_RECONECTAR = 3

SILENCIO_MAX_S = 60.0
SILENCIO_MAX_LOTES = max(1, int(SILENCIO_MAX_S / INTERVALO_TICK_S))
PRAZO_PARADA_S = 10.0

RECONEXAO_ESPERA_BASE_S = 2.0
RECONEXAO_ESPERA_TETO_S = 30.0

COOLDOWN_REASSINAR_S = 30.0

# Teto de espera continua por "MT5 ocupado" (timeout do gate, nao conexao
# morta). Passado o teto: alerta explicito + reconexao coordenada (uma vez).
TETO_OCUPADO_S = 30.0
ESPERA_OCUPADO_S = 0.2
# Cooldown entre tentativas de recuperacao: evita rajada de copy_ticks_range
# (lock 40 s) durante um engasgo, que trava o book.
COOLDOWN_RECUPERACAO_S = 60.0

class _Leitor(threading.Thread):

    def __init__(self, nome, aplica, fonte, parar: threading.Event,
                 filtro=None):
        super().__init__(name=nome, daemon=False)
        self.aplica = aplica
        self.fonte = fonte
        self.parar_ev = parar
        self.filtro = filtro
        self.falhas = 0
        self.cobertura = getattr(aplica, "cobertura", None)
        self.simbolo = getattr(aplica, "simbolo", "")
        self.janela_cobertura_s = getattr(aplica, "janela_cobertura_s", 3600)
        self.rotulo = nome
        self._espera_reconexao = RECONEXAO_ESPERA_BASE_S
        self._silencioso_junto = 0
        self._recuperar_no_proximo_poll = False
        self._ocupado_desde = 0.0
        self._ultima_recuperacao = 0.0

    def _reconectar(self):
        log.warning("[%s] %d falhas seguidas, reconectando (espera %.0fs)",
                    self.name, self.falhas, self._espera_reconexao)
        ok = getattr(self.fonte, "reconectar", None)
        if ok is None or not ok(parar=self.parar_ev):
            raise ErroDeFonte(f"{self.name}: reconexao esgotada")
        self.falhas = 0

        recupera = getattr(self, "_recupera_buraco", None)
        if callable(recupera):
            try:
                recupera()
            except Exception as e:  # noqa: BLE001
                log.warning("[%s] recuperar buraco falhou (%s): %s",
                            self.name, type(e).__name__, str(e)[:120])
                self._registra_erro(
                    f"{self.name}: recuperacao de lacuna falhou: {str(e)[:120]}")
        self._recuperar_no_proximo_poll = bool(callable(recupera))

    def _trata_falha(self, rotulo: str, e: Exception) -> bool:
        if "ocupado" in str(e).lower():
            return self._trata_ocupado()
        self.falhas += 1
        self._registra_erro(f"{rotulo}: {str(e)[:120]}")
        if self.falhas < FALHAS_PARA_RECONECTAR:
            self.parar_ev.wait(0.5)
            return True
        if self.parar_ev.wait(self._espera_reconexao):
            return False
        try:
            self._reconectar()
        except ErroDeFonte as e2:
            self.aplica.estado.erros.append(str(e2)[:200])
            del self.aplica.estado.erros[:-20]
            self.parar_ev.set()
            return False
        self._espera_reconexao = min(self._espera_reconexao * 2,
                                     RECONEXAO_ESPERA_TETO_S)
        return True

    def _trata_ocupado(self) -> bool:
        """Lock do gate negado (nao e conexao morta): nao zera nem escala.

        Espera curta e tenta de novo; so' escala para reconexao depois de
        TETO_OCUPADO_S de espera continua (alerta explicito).
        """
        agora = time.monotonic()
        if not self._ocupado_desde:
            self._ocupado_desde = agora
        decorrido = agora - self._ocupado_desde
        if decorrido < TETO_OCUPADO_S:
            self.parar_ev.wait(ESPERA_OCUPADO_S)
            return True
        log.error("[%s] MT5 ocupado por %.0fs (> %.0fs): reconexao "
                  "coordenada", self.name, decorrido, TETO_OCUPADO_S)
        self._ocupado_desde = 0.0
        self.falhas += 1
        self._registra_erro(f"{self.name}: ocupado {decorrido:.0f}s")
        try:
            self._reconectar()
        except ErroDeFonte as e2:
            self.aplica.estado.erros.append(str(e2)[:200])
            del self.aplica.estado.erros[:-20]
            return False
        return True

    def _sucesso(self, prefixo: str = "") -> None:
        self.falhas = 0
        self._ocupado_desde = 0.0
        self._espera_reconexao = RECONEXAO_ESPERA_BASE_S
        prefixo = prefixo or getattr(self, "rotulo", "")
        if not prefixo:
            return
        erros = self.aplica.estado.erros
        erros[:] = [e for e in erros if not e.startswith(f"{prefixo}:")]

    def _registra_erro(self, msg: str) -> None:
        erros = self.aplica.estado.erros
        if msg in erros:
            return
        erros.append(msg)
        if len(erros) > 20:
            del erros[:-20]

    def _espera(self, inicio_ns: int, periodo_s: float) -> None:
        resto = periodo_s - (time.time_ns() - inicio_ns) / 1e9
        if resto > 0:
            self.parar_ev.wait(resto)

class ThreadBook(_Leitor):

    def run(self):
        while not self.parar_ev.is_set():
            t0 = time.time_ns()
            try:
                snap = self.fonte.ler_book()
                t1 = time.time_ns()
                if snap is None:
                    self.parar_ev.wait(INTERVALO_MS / 1000)
                    continue
                self._sucesso()
                if self.filtro is None or self.filtro.aceita(snap.ts):
                    self.aplica.aplicar_snapshot(snap)
                self.aplica.estado.latencias_ms.append((t1 - t0) / 1e6)
            except ErroDeFonte as e:
                if not self._trata_falha("book", e):
                    return
                continue
            except Exception as e:  # noqa: BLE001
                log.exception("[book] erro inesperado")
                self.aplica.estado.erros.append(f"book inesperado: {str(e)[:120]}")
                self.parar_ev.wait(1.0)
                continue
            self._espera(t0, INTERVALO_MS / 1000)

class ThreadTick(_Leitor):

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.cursor = CursorFita(fallback_s=self._agora_do_servidor())
        self.recuperacao = cursor_de_recuperacao()
        self.recuperacao_pendente = False
        if not callable(getattr(self.fonte, "ler_ticks_janela", None)):
            raise ErroDeFonte(
                f"{type(self.fonte).__name__} nao implementa ler_ticks_janela: "
                f"o caminho de polling foi removido (perdia rajada no mesmo ms)")

    _offset_srv_s: int | None = None

    def _relogio_servidor(self) -> int:
        if self._offset_srv_s is None:
            agora_srv = self._agora_do_servidor()
            if agora_srv > 0:
                self._offset_srv_s = agora_srv - int(time.time())
            else:
                return int(time.time())
        return int(time.time()) + self._offset_srv_s

    def _agora_do_servidor(self) -> int:
        ler = getattr(self.fonte, "agora_servidor", None)
        if callable(ler):
            try:
                t = int(ler() or 0)  # type: ignore[arg-type]
                if t > 0:
                    return t
            except Exception:  # noqa: BLE001
                pass
        return int(time.time())

    def run(self):
        return self._run_janela()

    def _run_janela(self):  # noqa: PLR0912, PLR0915
        try:
            if getattr(self, "cobertura", None) is not None \
                    and self.recuperacao.ultimo_coberto_s <= 0:
                try:
                    semeado = semear_cobertura(self.cobertura, self.simbolo,
                                               self._relogio_servidor(),
                                               janela_max_s=self.janela_cobertura_s)
                    if semeado is not None:
                        self.recuperacao_pendente = True
                except Exception as e:  # noqa: BLE001
                    log.warning("[cobertura] semear falhou: %s", str(e)[:120])
            while not self.parar_ev.is_set():
                t0 = time.time_ns()
                try:
                    self.cursor.agora_s = self._relogio_servidor()
                    lote = self.fonte.ler_ticks_janela(self.cursor.desde(),
                                                       self.cursor.ultimo_msc)
                    self._silencioso_junto = 0 if (lote or []) else self._silencioso_junto + 1
                    if self._silencioso_junto > SILENCIO_MAX_LOTES:
                        self._silencioso_junto = 0
                        raise ErroDeFonte(
                            f"tick: {SILENCIO_MAX_LOTES} leituras vazias seguidas "
                            f"(ponte provavelmente morta)")
                    self._sucesso()
                    if getattr(self, "recuperacao_pendente", False):
                        self.recuperacao_pendente = False
                        try:
                            self._recupera_buraco()
                        except Exception as e:  # noqa: BLE001
                            log.warning("[tick] recuperacao de lacuna falhou: %s",
                                        str(e)[:120])
                            self._declara_buraco()
                    if getattr(self, "_recuperar_no_proximo_poll", False):
                        self._recuperar_no_proximo_poll = False
                        try:
                            self._recupera_buraco()
                        except Exception as e:  # noqa: BLE001
                            log.warning("[tick] recuperacao pos-poll falhou: %s",
                                        str(e)[:120])
                    self.recuperacao.marcar_coberto(
                        self.cursor.agora_s, tem_dado=bool(lote or []))
                    valor = self.recuperacao.a_persistir()
                    if valor is not None and getattr(self, "cobertura", None):
                        try:
                            self.cobertura.gravar_cobertura(self.simbolo, valor)
                            self.recuperacao.marcou_persistido(valor)
                        except Exception as e:  # noqa: BLE001
                            log.warning("[cobertura] gravar falhou: %s",
                                        str(e)[:120])
                    novos = self.cursor.novos(lote or [], agora_ns=t0)
                    for seq, linha in enumerate(novos, start=1):
                        t = self.fonte.tick_de_linha(linha, seq=seq)
                        if self.filtro is not None and not self.filtro.aceita(t.ts):
                            continue
                        self.aplica.aplicar_tick(t)
                    if novos:
                        self.cursor.atualizar_cobertura()
                    self.recuperacao.marcar_coberto(
                        self.cursor.coberto_ate_s(),
                        tem_dado=bool(lote or []))
                except ErroDeFonte as e:
                    if not self._trata_falha("tick", e):
                        return
                    self.cursor.esquecer()
                    self.recuperacao_pendente = True
                    continue
                except Exception as e:  # noqa: BLE001
                    log.exception("[tick] erro inesperado")
                    self.aplica.estado.erros.append(f"tick inesperado: {str(e)[:120]}")
                    self.parar_ev.wait(1.0)
                    continue
                self._espera(t0, INTERVALO_TICK_S)
        finally:
            if self.recuperacao.ultimo_coberto_s > 0:
                try:
                    self._declara_buraco()
                except Exception as e:  # noqa: BLE001
                    log.warning("[tick] declarar lacuna ao sair falhou: %s",
                                str(e)[:100])

    def _declara_buraco(self) -> None:
        try:
            agora = self._relogio_servidor()
            plano = self.recuperacao.planejar(agora)
        except Exception as e:  # noqa: BLE001
            log.warning("[tick] planejar lacuna falhou: %s", str(e)[:120])
            return

        perdeu = 0
        for intervalo in plano.intervalos:
            perdeu += intervalo.duracao_s
        for intervalo in plano.lacunas:
            perdeu += intervalo.duracao_s

        if perdeu > 0:
            msg = (f"fita: LACUNA de {perdeu}s (nao recuperavel sem misturar "
                   f"regime de amostragem)")
            self.aplica.estado.erros.append(msg)
            log.error("[tick] %s", msg)

        self.recuperacao.confirmar(agora)

    def _recupera_buraco(self) -> None:
        agora_mono = time.monotonic()
        if (agora_mono - self._ultima_recuperacao) < COOLDOWN_RECUPERACAO_S:
            return
        self._ultima_recuperacao = agora_mono
        try:
            agora = self._relogio_servidor()
            plano = self.recuperacao.planejar(agora)
        except Exception as e:  # noqa: BLE001
            log.warning("[tick] planejar recuperacao falhou: %s", str(e)[:120])
            return

        if plano.lacunas:
            self.aplica.estado.erros.append(
                f"fita: LACUNA de {plano.como_dict()['segundos_lacuna']}s — "
                f"{plano.motivo_lacuna}")
            log.error("[tick] %s", plano.motivo_lacuna)

        if not plano.precisa_pedir:
            return

        total = plano.como_dict()["segundos_a_recuperar"]
        n_pedacos = len(plano.intervalos)
        log.info("[tick] recuperando %ss de fita perdida em %s pedaco(s)",
                 total, n_pedacos)

        inicio = time.monotonic()
        recuperados = 0
        ticks_recuperados = 0
        for intervalo in plano.intervalos:
            if self.parar_ev.is_set():
                return
            gasto = time.monotonic() - inicio
            if gasto > ORCAMENTO_RECUPERACAO_S:
                log.warning(
                    "[tick] orcamento de %ss estourou apos %s/%s pedacos "
                    "(%.1fs); %ss ficam para a proxima reconexao",
                    ORCAMENTO_RECUPERACAO_S, recuperados, n_pedacos, gasto,
                    total - (intervalo.de_s - plano.intervalos[0].de_s))
                return
            try:
                leitor = getattr(self.fonte, "ler_ticks_range", None)
                lote: list = []
                if callable(leitor):
                    lote = list(leitor(intervalo.de_s, intervalo.ate_s) or [])  # type: ignore[arg-type]
                else:
                    lote = list(self.fonte.ler_ticks_janela(
                        intervalo.de_s, 0, count=LOTE_RECUPERACAO) or [])
            except Exception as e:  # noqa: BLE001
                log.warning("[tick] recuperacao [%s,%s] falhou apos %.1fs: %s",
                            intervalo.de_s, intervalo.ate_s,
                            time.monotonic() - inicio, str(e)[:100])
                return
            lote = lote or []
            for seq, linha in enumerate(lote, start=1):
                self.aplica.aplicar_tick(
                    self.fonte.tick_de_linha(linha, seq=seq))
            ticks_recuperados += len(lote)
            self.recuperacao.confirmar(intervalo.ate_s)
            recuperados += 1

        if ticks_recuperados == 0:
            msg = ("[tick] recuperacao cobriu %ss mas o MT5 devolveu 0 tick "
                   "— verifique cobertura.prior (`shared.cobertura`) e o "
                   "relogio do servidor" % total)
            log.error(msg)
            self.aplica.estado.erros.append(msg)

        log.info("[tick] recuperados %s/%s pedacos (%ss, %s ticks) em %.1fs",
                 recuperados, n_pedacos, total, ticks_recuperados,
                 time.monotonic() - inicio)

class Coletor:

    def __init__(self, simbolo, host=None, port=None, *,
                 cobertura=None, janela_cobertura_s: int = 3600,
                 fonte_book=None, fonte_tick=None, coletar=None, sessao=None,
                 filtro_sessao=None):
        self.simbolo = simbolo
        if filtro_sessao is None:
            from winbookcore.adaptadores.filtro_sessao import FiltroDeSessao
            filtro_sessao = FiltroDeSessao()
        self.filtro_sessao = filtro_sessao
        self.host, self.port = host, port
        self.sessao = sessao or SessaoA9(simbolo)
        self.estado = EstadoDeMercado(simbolo)
        self.coletar = coletar or ColetarSnapshot(self.estado, self.sessao)
        self.parar_ev = threading.Event()
        self._lock_ciclo = threading.RLock()
        self._threads: list[threading.Thread] = []
        self.cobertura = cobertura
        self.janela_cobertura_s = janela_cobertura_s
        self.erro: str | None = None
        self._fonte_book = fonte_book
        self._fonte_tick = fonte_tick
        self._ultima_reassinatura: dict[str, float] = {}

    def _constroi_fontes(self):
        if self._fonte_book is None or self._fonte_tick is None:
            from .mt5 import FonteMT5
            if self._fonte_book is None:
                self._fonte_book = FonteMT5(self.host, self.port, self.simbolo,
                                            com_book=True)
            if self._fonte_tick is None:
                self._fonte_tick = FonteMT5(self.host, self.port, self.simbolo,
                                            com_book=False)

    def prepara(self):
        self._constroi_fontes()
        try:
            self._fonte_book.abrir()
            self._espera_book(limite_s=1.0)
            self._fonte_tick.abrir()
        except ErroDeFonte:
            self._fecha_fontes()
            raise
        return self

    def _espera_book(self, limite_s: float = 1.0) -> bool:
        leitor = getattr(self._fonte_book, "ler_book", None)
        if not callable(leitor):
            time.sleep(limite_s)
            return False
        t0 = time.monotonic()
        while True:
            try:
                if leitor() is not None:
                    return True
            except Exception:  # noqa: BLE001 — book vazio, não queda
                pass
            if time.monotonic() - t0 >= limite_s:
                return False
            time.sleep(0.02)

    def _fecha_fontes(self):
        for f in (self._fonte_book, self._fonte_tick):
            if f is not None:
                try:
                    f.fechar()
                except Exception:  # noqa: BLE001
                    pass

    def iniciar(self):
        with self._lock_ciclo:
            return self._iniciar()

    def _iniciar(self):
        if self._threads:
            vivas = [t for t in self._threads if t.is_alive()]
            if vivas:
                nomes = ", ".join(sorted(t.name for t in vivas))
                self.erro = (f"iniciar recusado: thread(s) {nomes} ainda "
                             f"viva(s) de um parar() anterior")
                log.error("[coletor] %s", self.erro)
                return self
            self._threads = []
        self._constroi_fontes()
        self.parar_ev.clear()
        self._eventos = {"book": threading.Event(), "tick": threading.Event()}
        self._threads = [
            ThreadBook("book", self.coletar, self._fonte_book,
                       self._eventos["book"], self.filtro_sessao),
            ThreadTick("tick", self.coletar, self._fonte_tick,
                       self._eventos["tick"], self.filtro_sessao),
        ]
        for t in self._threads:
            t.start()
        log.info("coletor ativo: %s", self.simbolo)

    def reassinar(self, qual: str) -> dict:
        if qual not in ("book", "tick"):
            return {"ok": False, "qual": qual, "msg": "fluxo desconhecido"}
        with self._lock_ciclo:
            return self._reassinar(qual)

    def _reassinar(self, qual: str) -> dict:
        agora = time.time()
        ultimo = self._ultima_reassinatura.get(qual, 0.0)
        if agora - ultimo < COOLDOWN_REASSINAR_S:
            restante = COOLDOWN_REASSINAR_S - (agora - ultimo)
            return {"ok": False, "qual": qual,
                    "msg": f"cooldown: {restante:.0f}s restantes"}
        self._ultima_reassinatura[qual] = agora

        alvo = self._fonte_book if qual == "book" else self._fonte_tick
        if alvo is None:
            return {"ok": False, "qual": qual, "msg": "fonte nao construida"}

        antigas = [t for t in self._threads if t.name == qual]
        ev_antigo = self._eventos.get(qual) or threading.Event()
        ev_antigo.set()
        for t in antigas:
            t.join(PRAZO_PARADA_S)
        if any(t.is_alive() for t in antigas):
            log.error("[%s] nao terminou antes da reassinatura", qual)
            return {"ok": False, "qual": qual,
                    "msg": f"{qual} nao parou; reassinatura recusada"}

        try:
            alvo.fechar()
        except Exception:  # noqa: BLE001
            pass
        try:
            alvo.abrir()
            if qual == "book":
                time.sleep(1.0)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "qual": qual, "msg": f"reabrir falhou: {e}"}

        novo_ev = threading.Event()
        nova = (ThreadBook("book", self.coletar, self._fonte_book, novo_ev,
                           self.filtro_sessao)
                if qual == "book"
                else ThreadTick("tick", self.coletar, self._fonte_tick,
                                novo_ev, self.filtro_sessao))
        nova.start()
        self._threads = [t for t in self._threads if t.name != qual] + [nova]
        self._eventos[qual] = novo_ev
        log.info("reassinado: %s", qual)
        return {"ok": True, "qual": qual, "msg": f"{qual} reassinado"}

    def saudavel(self) -> bool:
        return self.coletar.saudavel()

    def parar(self, prazo: float = PRAZO_PARADA_S):
        with self._lock_ciclo:
            self._parar(prazo)

    def _parar(self, prazo: float) -> None:
        self.parar_ev.set()
        for ev in getattr(self, "_eventos", {}).values():
            ev.set()
        sobreviventes: list[threading.Thread] = []
        for t in self._threads:
            t.join(timeout=prazo)
            if t.is_alive():
                log.error("thread %s nao terminou em %.1fs — mantida no "
                          "registro (iniciar() recusa até ela sair)",
                          t.name, prazo)
                sobreviventes.append(t)
        self._threads = sobreviventes
        if sobreviventes:
            nomes = ", ".join(sorted(t.name for t in sobreviventes))
            self.erro = (f"parada incompleta: thread(s) {nomes} ainda viva(s) "
                         f"apos {prazo:.1f}s")
            log.error("[coletor] %s — fontes mantidas abertas", self.erro)
            return
        self.erro = None
        self._fecha_fontes()
        log.info("coletor parado: %s", self.estado.stats())

__all__ = ["Coletor", "ThreadBook", "ThreadTick"]
