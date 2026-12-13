.PHONY: install analysis parse test syntax clean

install:
	python3 -m pip install -r requirements.txt

analysis:
	python3 scripts/analyze_csv.py

parse:
	python3 scripts/parse_results.py

test:
	python3 -m unittest discover -s tests -v

syntax:
	@set -e; for f in scripts/*.sh; do bash -n "$$f"; done
	python3 -m compileall -q scripts tests

clean:
	rm -rf results/actual/*
