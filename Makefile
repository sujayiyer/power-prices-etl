# Local workflow. DuckDB is the default target; TARGET=bigquery uses your gcloud login.
SHELL := /bin/bash
TARGET ?= duckdb
RAW_DIR ?= data/raw
export ETL_DUCKDB_PATH ?= $(CURDIR)/data/warehouse.duckdb
export DBT_PROFILES_DIR := $(CURDIR)/dbt
DBT := cd dbt && uv run dbt

.PHONY: help setup extract validate load deps dbt-build freshness backfill docs report \
        lint test fixtures ci clean

help: ## List targets
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-12s %s\n", $$1, $$2}'

setup: ## Install Python deps, dbt packages and git hooks
	uv sync
	$(DBT) deps
	uv run pre-commit install

extract: ## Extract the last 3 days (or START=YYYY-MM-DD END=YYYY-MM-DD) to Parquet
	uv run etl extract $(if $(START),--start $(START) --end $(or $(END),$(START)),--last-days 3)

validate: ## Re-check every landed partition
	uv run etl validate --all

load: ## Full reload of the raw tables (TARGET=duckdb|bigquery)
	uv run etl load --target $(TARGET) --raw-dir $(RAW_DIR)

deps:
	$(DBT) deps

dbt-build: deps ## dbt build: models and tests in dependency order
	$(DBT) build --target $(TARGET)

freshness: ## dbt source freshness (warn after 36 hours)
	$(DBT) source freshness --target $(TARGET)

backfill: ## make backfill START=2023-01-01 END=2026-12-17: extract, validate, load, dbt build
	@test -n "$(START)" || (echo "usage: make backfill START=YYYY-MM-DD [END=YYYY-MM-DD]" && exit 1)
	uv run etl backfill --start $(START) --end $(or $(END),$(shell TZ=Europe/Berlin date -d yesterday +%F)) --target $(TARGET)
	$(MAKE) dbt-build TARGET=$(TARGET)

docs: deps ## Generate and serve dbt docs on localhost:8080
	$(DBT) docs generate --target $(TARGET)
	$(DBT) docs serve --port 8080

report: ## Static HTML findings report from DuckDB -> site/report/index.html
	uv run etl report --out site/report/index.html

lint: ## ruff + sqlfluff
	uv run ruff check .
	uv run ruff format --check .
	uv run sqlfluff lint dbt/models dbt/tests

test: ## pytest
	uv run pytest

fixtures: ## Rebuild tests/fixtures/raw from the recorded API responses
	uv run python scripts/build_fixtures.py

ci: ## What CI runs: lint, tests, dbt build on the 14-day fixtures
	$(MAKE) lint test
	ETL_DUCKDB_PATH=$(CURDIR)/data/ci.duckdb uv run etl load --target duckdb --raw-dir tests/fixtures/raw
	cd dbt && ETL_DUCKDB_PATH=$(CURDIR)/data/ci.duckdb uv run dbt build --target duckdb

clean:
	rm -rf dbt/target dbt/logs site data/*.duckdb
