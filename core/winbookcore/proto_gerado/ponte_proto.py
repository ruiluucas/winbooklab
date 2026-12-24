from __future__ import annotations

from typing import Any

from winbookcore.proto_gerado import winbook_pb2 as pb

VERSAO_SCHEMA = 1

_ESCALA = 10

def _d(valor: Any) -> int:
    return int(round(float(valor) * _ESCALA))

def _opta(estado: pb.Estado, campo: str, valor: Any) -> None:
    if valor is None:
        estado.ClearField(campo)
        return
    setattr(estado, campo, valor)

def estado_de_dict(d: dict) -> pb.Estado:
    e = pb.Estado()
    _preenche_mercado(e, d)
    _preenche_operacao(e, d)
    _preenche_infra(e, d)
    return e

def _preenche_mercado(e: pb.Estado, d: dict) -> None:

    e.ts = float(d.get("ts") or 0.0)
    for nome in ("mid", "bid", "ask", "spread"):
        _opta(e, nome, d.get(nome))

    for item in d.get("ladder") or []:
        nivel = e.ladder.add()
        nivel.lado = int(item[0])
        nivel.preco = _d(item[1])
        nivel.volume = int(item[2])

    for par in d.get("zonas") or []:
        z = e.zonas.add()
        z.lo = _d(par[0])
        z.hi = _d(par[1])

    e.pernadas = int(d.get("pernadas") or 0)
    _opta(e, "pernada_mediana", d.get("pernada_mediana"))
    _opta(e, "alvo", d.get("alvo"))
    _opta(e, "stop", d.get("stop"))

def _preenche_operacao(e: pb.Estado, d: dict) -> None:
    p = d.get("posicao")
    if p:
        pos = e.posicao
        pos.direcao = int(p.get("direcao") or 0)
        pos.entrada = _d(p.get("entrada") or 0)
        pos.alvo = _d(p.get("alvo") or 0)
        pos.stop = _d(p.get("stop") or 0)
        pos.abre = int(p.get("abre") or 0)
    else:
        e.ClearField("posicao")

    for t in d.get("trades") or []:
        tr = e.trades.add()
        tr.entrada = _d(t.get("entrada") or 0)
        tr.saida = _d(t.get("saida") or 0)
        tr.direcao = int(t.get("direcao") or 0)
        tr.bruto = _d(t.get("bruto") or 0)
        tr.pnl = _d(t.get("pnl") or 0)
        tr.motivo = str(t.get("motivo") or "")
        tr.abre = int(t.get("abre") or 0)
        tr.fecha = int(t.get("fecha") or 0)
        tr.dur = int(t.get("dur") or 0)

    st = d.get("stats") or {}
    e.stats.n = int(st.get("n") or 0)
    e.stats.total = float(st.get("total") or 0.0)
    _opta(e.stats, "mediana", st.get("mediana"))
    _opta(e.stats, "acerto", st.get("acerto"))

def _preenche_infra(e: pb.Estado, d: dict) -> None:
    _opta(e, "sigma", d.get("sigma"))
    e.ponte = bool(d.get("ponte"))
    e.ponte_estado = str(d.get("ponte_estado") or "")
    e.ativo = bool(d.get("ativo"))
    e.modo = str(d.get("modo") or "")
    _opta(e, "ponte_erro", d.get("ponte_erro"))

    agr = d.get("agressao") or [0, 0]
    e.agressao_compra = int(agr[0])
    e.agressao_venda = int(agr[1])

    va = d.get("volAgressivo") or {}
    e.vol_agressivo_compra = float(va.get("compra") or 0.0)
    e.vol_agressivo_venda = float(va.get("venda") or 0.0)

    for s, c, v in d.get("volPorSegundo") or []:
        vs = e.vol_por_segundo.add()
        vs.epoch_s = int(s)
        vs.compra_decimos = int(round(float(c) * 10))
        vs.venda_decimos = int(round(float(v) * 10))

    _preenche_coleta(e.coleta, d.get("coleta") or {})
    _preenche_arquivo(e.arquivo, d.get("arquivo") or {})
    _preenche_motor(e.motor, d.get("motor") or {})

    m = d.get("microestrutura")
    if m:
        _preenche_micro(e.microestrutura, m)
    else:
        e.ClearField("microestrutura")

    _opta(e, "erro", d.get("erro"))

    r = d.get("risco")
    if r:
        e.risco.permitido = bool(r.get("permitido"))
        _opta(e.risco, "motivo", r.get("motivo"))
    else:
        e.ClearField("risco")

    _opta(e, "sem_dado_s", d.get("sem_dado_s"))

def _preenche_coleta(c: pb.Coleta, d: dict) -> None:
    for campo in ("rtt_p50_ms", "rtt_p95_ms", "rtt_p99_ms", "cobertura",
                  "lacunas", "lacunas_s", "tick_ok", "book_ok",
                  "idade_tick_s", "idade_book_s", "reconexoes",
                  "lat_med", "lat_p95", "uptime"):
        if campo in d and d[campo] is not None:
            setattr(c, campo, d[campo])
    c.ticks = int(d.get("ticks") or d.get("n_tick") or 0)
    c.snapshots = int(d.get("snapshots") or d.get("n_snap") or 0)
    c.n_tick = int(d.get("n_tick") or 0)
    c.n_snap = int(d.get("n_snap") or 0)

def _preenche_arquivo(a: pb.Arquivo, d: dict) -> None:
    # `linhas/mb/caminho` são do desenho antigo; o gravador publica o que está
    # abaixo. Sem isto o app recebia o campo vazio e o painel mostrava "--".
    for campo in ("linhas", "mb", "caminho", "buffer", "decisoes",
                  "descartados"):
        if d.get(campo) is not None:
            setattr(a, campo, d[campo])
    if d.get("conectado") is not None:
        a.conectado = bool(d["conectado"])
    if d.get("erro") is not None:
        a.erro = str(d["erro"])
    gravados = d.get("gravados") or {}
    if isinstance(gravados, dict):
        for k, v in gravados.items():
            if v is not None:
                a.gravados[str(k)] = int(v)

def _preenche_motor(mt: pb.Motor, d: dict) -> None:
    mt.ciclo_ms = float(d.get("ciclo_ms") or 0.0)
    mt.ciclos = int(d.get("ciclos") or 0)
    for campo in ("ciclo_p50", "ciclo_p95", "ciclo_p99"):
        _opta(mt, campo, d.get(campo))
    w = d.get("watchdog")
    if w:
        mt.watchdog.ok = bool(w.get("ok"))
        _opta(mt.watchdog, "motivo", w.get("motivo"))
        _opta(mt.watchdog, "ultimo_s", w.get("ultimo_s"))
    else:
        mt.ClearField("watchdog")

def _preenche_micro(ms: pb.Microestrutura, d: dict) -> None:
    for campo in ("poc", "vah", "val", "delta", "microprice", "book_skew",
                  "ofi", "absorcao", "exaustao"):
        if campo in d and d[campo] is not None:
            setattr(ms, campo, d[campo])

def envelope_de_estado(d: dict, sequencia: int, ts_envio_ns: int) -> pb.Envelope:
    env = pb.Envelope(versao=VERSAO_SCHEMA, sequencia=sequencia,
                      ts_envio_ns=ts_envio_ns)
    env.estado.CopyFrom(estado_de_dict(d))
    return env

def bytes_de_estado(d: dict, sequencia: int, ts_envio_ns: int) -> bytes:
    return envelope_de_estado(d, sequencia, ts_envio_ns).SerializeToString()

def estado_para_dict(e: pb.Estado) -> dict:
    def _p(x: int) -> float:
        return round(x / _ESCALA, 2)

    d: dict = {"ts": e.ts}
    for nome in ("mid", "bid", "ask", "spread"):
        d[nome] = getattr(e, nome) if e.HasField(nome) else None
    d["ladder"] = [[n.lado, _p(n.preco), n.volume] for n in e.ladder]
    d["zonas"] = [[_p(z.lo), _p(z.hi)] for z in e.zonas]
    d["pernadas"] = e.pernadas
    d["pernada_mediana"] = (
        e.pernada_mediana if e.HasField("pernada_mediana") else None)
    d["alvo"] = e.alvo if e.HasField("alvo") else None
    d["stop"] = e.stop if e.HasField("stop") else None
    d["posicao"] = (
        {"direcao": e.posicao.direcao, "entrada": _p(e.posicao.entrada),
         "alvo": _p(e.posicao.alvo), "stop": _p(e.posicao.stop),
         "abre": e.posicao.abre} if e.HasField("posicao") else None)
    d["trades"] = [
        {"entrada": _p(t.entrada), "saida": _p(t.saida),
         "direcao": t.direcao, "bruto": _p(t.bruto), "pnl": _p(t.pnl),
         "motivo": t.motivo, "abre": t.abre, "fecha": t.fecha, "dur": t.dur}
        for t in e.trades]
    d["stats"] = {"n": e.stats.n, "total": e.stats.total,
                  "mediana": e.stats.mediana if e.stats.HasField("mediana") else None,
                  "acerto": e.stats.acerto if e.stats.HasField("acerto") else None}
    d["sigma"] = e.sigma if e.HasField("sigma") else None
    d["ponte"] = e.ponte
    d["ponte_estado"] = e.ponte_estado
    d["ativo"] = e.ativo
    d["modo"] = e.modo
    d["ponte_erro"] = e.ponte_erro if e.HasField("ponte_erro") else None
    d["agressao"] = [e.agressao_compra, e.agressao_venda]
    d["volAgressivo"] = {"compra": e.vol_agressivo_compra,
                         "venda": e.vol_agressivo_venda}
    d["volPorSegundo"] = [
        [v.epoch_s, round(v.compra_decimos / 10, 1),
         round(v.venda_decimos / 10, 1)] for v in e.vol_por_segundo]
    d["erro"] = e.erro if e.HasField("erro") else None
    d["sem_dado_s"] = e.sem_dado_s if e.HasField("sem_dado_s") else None
    # Arquivo: contadores do gravador. Sem isto o caminho protobuf → dict
    # devolvia o campo vazio e quem lia o dict (testes/diagnóstico) não via nada.
    a = e.arquivo
    d["arquivo"] = {
        "buffer": a.buffer, "decisoes": a.decisoes,
        "descartados": a.descartados, "gravados": dict(a.gravados),
        "conectado": a.conectado,
        "erro": a.erro if a.HasField("erro") else None,
    }
    return d

__all__ = [
    "VERSAO_SCHEMA", "bytes_de_estado", "envelope_de_estado",
    "estado_de_dict", "estado_para_dict", "pb",
]
