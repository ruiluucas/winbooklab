PY = .venv/bin/python
DIAS ?=
RE ?=
FUNIL ?=

.PHONY: bench-gatilhos

bench-gatilhos:
	$(PY) research/bench.py \
		$(if $(DIAS),--dias $(DIAS),) \
		$(if $(RE),--re,) \
		$(if $(FUNIL),--funil,)
