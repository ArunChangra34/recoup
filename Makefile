PYTHON ?= python3
export PYTHONPATH := .
.PHONY: setup generate-data test eval demo ui dev clean

setup:
	$(PYTHON) -m pip install -e .

generate-data:
	$(PYTHON) synth/generate.py --seed 42 --output data/demo
	$(PYTHON) synth/generate.py --seed 42 --clean --output data/clean
	$(PYTHON) synth/generate.py --seed 42 --noise 0.3 --output data/demo_noisy

generate-data-seed43:
	$(PYTHON) synth/generate.py --seed 43 --output data/demo_seed43
	$(PYTHON) synth/generate.py --seed 43 --clean --output data/clean_seed43
	$(PYTHON) synth/generate.py --seed 43 --noise 0.3 --output data/demo_noisy_seed43

generate-data-seed44:
	$(PYTHON) synth/generate.py --seed 44 --output data/demo_seed44
	$(PYTHON) synth/generate.py --seed 44 --clean --output data/clean_seed44
	$(PYTHON) synth/generate.py --seed 44 --noise 0.3 --output data/demo_noisy_seed44

test:
	$(PYTHON) -m pytest tests/

eval:
	$(PYTHON) eval/run_eval.py

record-agent:
	$(PYTHON) -m recoup.discovery.record

ui-build:
	cd ui && npm install && npm run build

clean:
	rm -rf data/demo/* data/clean/* data/demo_noisy/* .pytest_cache recoup.egg-info build dist
