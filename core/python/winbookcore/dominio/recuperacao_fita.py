from __future__ import annotations

from dataclasses import dataclass, field

LOTE_RECUPERACAO = 10_000

JANELA_MAX_RECUPERACAO_S = 3600

MINIMO_PARA_RECUPERAR_S = 2

ORCAMENTO_RECUPERACAO_S = 5

PEDACO_RECUPERACAO_S = 4

@dataclass
class Intervalo:

    de_s: int
    ate_s: int

    @property
    def duracao_s(self) -> int:
        return max(0, self.ate_s - self.de_s)

    def pedacos(self, tamanho_s: int) -> list["Intervalo"]:
        if tamanho_s <= 0 or self.duracao_s <= tamanho_s:
            return [self]
        saida = []
        cursor = self.de_s
        while cursor < self.ate_s:
            fim = min(cursor + tamanho_s, self.ate_s)
            saida.append(Intervalo(cursor, fim))
            cursor = fim
        return saida

@dataclass
class Recuperacao:

    intervalos: list[Intervalo] = field(default_factory=list)
    lacunas: list[Intervalo] = field(default_factory=list)
    motivo_lacuna: str = ""

    @property
    def precisa_pedir(self) -> bool:
        return bool(self.intervalos)

    @property
    def cobertura_completa(self) -> bool:
        return not self.lacunas

    def como_dict(self) -> dict:
        return {
            "intervalos": [[i.de_s, i.ate_s] for i in self.intervalos],
            "lacunas": [[i.de_s, i.ate_s] for i in self.lacunas],
            "motivo_lacuna": self.motivo_lacuna,
            "segundos_a_recuperar": sum(i.duracao_s for i in self.intervalos),
            "segundos_lacuna": sum(i.duracao_s for i in self.lacunas),
        }

class CursorDeRecuperacao:

    def __init__(self, relogio=None) -> None:
        self.ultimo_coberto_s: int = 0
        self.segundos_recuperados: int = 0
        self.segundos_lacuna: int = 0
        self._relogio = relogio
        self.ultimo_persistido_s: int = 0

    def marcar_coberto(self, agora_s: int, *, tem_dado: bool = True) -> None:
        if not tem_dado:
            return
        if agora_s > self.ultimo_coberto_s:
            self.ultimo_coberto_s = int(agora_s)

    def esquecer(self) -> None:
        pass

    def semear(self, ultimo_s: int) -> None:
        if ultimo_s > self.ultimo_coberto_s:
            self.ultimo_coberto_s = int(ultimo_s)
        if self.ultimo_coberto_s > self.ultimo_persistido_s:
            self.ultimo_persistido_s = self.ultimo_coberto_s

    def a_persistir(self) -> int | None:
        if self.ultimo_coberto_s > self.ultimo_persistido_s:
            return self.ultimo_coberto_s
        return None

    def marcou_persistido(self, valor_s: int) -> None:
        if valor_s > self.ultimo_persistido_s:
            self.ultimo_persistido_s = int(valor_s)

    def planejar(self, agora_s: int,
                 janela_max_s: int = JANELA_MAX_RECUPERACAO_S,
                 minimo_s: int = MINIMO_PARA_RECUPERAR_S,
                 tamanho_pedaco_s: int = PEDACO_RECUPERACAO_S) -> Recuperacao:
        agora_s = int(agora_s)
        rec = Recuperacao()

        if self.ultimo_coberto_s <= 0:
            return rec

        inicio = self.ultimo_coberto_s + 1
        if agora_s - inicio < minimo_s:
            return rec

        piso = agora_s - janela_max_s
        if inicio < piso:
            perdido = Intervalo(inicio, piso)
            rec.lacunas.append(perdido)
            rec.motivo_lacuna = (
                f"queda maior que {janela_max_s}s: {perdido.duracao_s}s "
                f"anterior(es) a {_hhmm(piso)} ficam FORA — MT5 pode ter "
                f"rotacionado a fita")
            self.segundos_lacuna += perdido.duracao_s
            inicio = piso

        if agora_s > inicio:
            for pedaco in Intervalo(inicio, agora_s).pedacos(tamanho_pedaco_s):
                rec.intervalos.append(pedaco)
        return rec

    def confirmar(self, ate_s: int) -> None:
        if ate_s > self.ultimo_coberto_s:
            self.segundos_recuperados += int(ate_s) - self.ultimo_coberto_s
            self.ultimo_coberto_s = int(ate_s)

    def como_dict(self) -> dict:
        return {
            "ultimo_coberto_s": self.ultimo_coberto_s,
            "segundos_recuperados": self.segundos_recuperados,
            "segundos_lacuna": self.segundos_lacuna,
        }

def _hhmm(epoch_s: int) -> str:
    seg = int(epoch_s) % 86400
    return f"{seg // 3600:02d}:{(seg % 3600) // 60:02d}:{seg % 60:02d}"
