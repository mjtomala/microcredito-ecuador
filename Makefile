.PHONY: install data test lint

install:  ## Instala el paquete y las herramientas de desarrollo
	pip install -e ".[dev]"

data:     ## Procesa data/raw -> data/processed (DuckDB + Parquet)
	python -m microcredito_ec.transform

test:     ## Corre los tests con datos sintéticos
	pytest -q

lint:     ## Revisa estilo con ruff
	ruff check src tests
