# ThreatLake – häufige Befehle. Einrückung mit Tab.
COMPOSE = docker compose -f deploy/compose/docker-compose.yml --env-file .env
TL      = cd collectors && uv run threatlake

.PHONY: help env up down ps logs init ingest nvd-full transform index maintain test test-py test-java lint trino clean

help:      ## Diese Hilfe
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-10s %s\n", $$1, $$2}'

env:       ## .env mit Zufallswerten anlegen (API-Keys danach selbst eintragen)
	./scripts/make-env.sh

up:        ## Alle Dienste starten (PostgreSQL, Lake, Trino, OpenSearch, API) und Lake einrichten
	$(COMPOSE) up -d --build --wait postgres seaweedfs lakekeeper trino opensearch
	$(COMPOSE) run --rm flyway
	$(MAKE) init
	$(COMPOSE) up -d --build api

down:      ## Dienste stoppen (Daten bleiben erhalten)
	$(COMPOSE) down

ps:        ## Status der Dienste
	$(COMPOSE) ps

logs:      ## Logs aller Dienste folgen
	$(COMPOSE) logs -f --tail=100

init:      ## Bucket, Lakekeeper-Warehouse und Bronze-Tabelle anlegen (idempotent)
	$(TL) lake init

ingest:    ## Alle Quellen abrufen, Silver/Gold bauen, Suchindex aktualisieren
	$(TL) run all
	$(TL) lake transform
	$(TL) index

nvd-full:  ## NVD-Erstbefüllung (alle rund 300.000 CVEs; mit API-Key ca. 15 Minuten)
	$(TL) run nvd --full

transform: ## Silver- und Gold-Tabellen mit Trino bauen
	$(TL) lake transform

index:     ## PostgreSQL nach OpenSearch übertragen
	$(TL) index

maintain:  ## Lake-Wartung: optimize, expire_snapshots, remove_orphan_files
	$(TL) lake maintain

test: test-py test-java ## Alle Tests

test-py:   ## Python-Tests (Integrationstests brauchen Docker)
	cd collectors && uv run pytest --cov=threatlake_collectors

test-java: ## Java-Tests mit Abdeckungsbericht (api/target/site/jacoco)
	cd api && ./mvnw -B verify

lint:      ## Ruff
	cd collectors && uv run ruff check . && uv run ruff format --check .

trino:     ## Trino-CLI öffnen
	$(COMPOSE) exec trino trino --catalog lake

clean:     ## Dienste UND alle Daten löschen
	$(COMPOSE) down -v
