.PHONY: setup generate-data test eval demo ui dev clean

setup:
	pip install -e .

generate-data:
	python synth/generate.py --seed 42 --output data/demo
	python synth/generate.py --seed 42 --clean --output data/clean

test:
	pytest tests/

eval:
	python eval/run_eval.py

ui-build:
	cd ui && npm install && npm run build

demo: generate-data
	@echo "Starting Recoup backend and frontend..."
	python -m recoup.api &
	cd ui && npm run dev

clean:
	rm -rf data/demo/* data/clean/* .pytest_cache recoup.egg-info build dist
