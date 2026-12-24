PYTHON ?= python
.PHONY: run test fetch
fetch:
	$(PYTHON) -m rate_risk fetch
run:
	OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 MPLCONFIGDIR=.mplconfig $(PYTHON) -m rate_risk run
test:
	OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 MPLCONFIGDIR=.mplconfig $(PYTHON) -m unittest discover -s tests -v
