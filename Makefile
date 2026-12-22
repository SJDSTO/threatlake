# ThreatLake – häufige Befehle. Einrückung mit Tab.
COMPOSE = docker compose -f deploy/compose/docker-compose.yml --env-file .env
TL      = cd collectors && uv run threatlake

# Sicherungsordner: BACKUP_DIR aus der Umgebung oder der .env, sonst ~/ThreatLake-Backups
BACKUP_DIR ?= $(shell sed -n 's/^BACKUP_DIR=//p' .env 2>/dev/null)
ifeq ($(strip $(BACKUP_DIR)),)
BACKUP_DIR := $(HOME)/ThreatLake-Backups
endif
BACKUP_UID ?= $(shell id -u)
export BACKUP_DIR BACKUP_UID
BACKUP  ?= latest

.PHONY: help env up down ps logs init ingest nvd-full transform index maintain test test-py test-java lint trino clean \
        backup backup-on backup-list backup-verify restore notify-on notify-test notify-vendors \
        k3d-up k3d-images helm-install k8s-run k3d-down vm-up vm-images ansible ansible-check vm-down infra-plan

help:      ## Diese Hilfe
	@grep -E '^[a-z0-9-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-14s %s\n", $$1, $$2}'

env:       ## .env mit Zufallswerten anlegen (API-Keys danach selbst eintragen)
	./scripts/make-env.sh

up:        ## Alle Dienste starten (PostgreSQL, Lake, Trino, OpenSearch, API) und Lake einrichten
	$(COMPOSE) up -d --build --wait postgres seaweedfs lakekeeper trino opensearch
	$(COMPOSE) run --rm flyway
	$(MAKE) init
	$(COMPOSE) up -d --build api
	@$(MAKE) backup-on || echo "WARNUNG: Automatische Sicherung läuft nicht (Ordner $(BACKUP_DIR) erreichbar?)"
	@$(MAKE) notify-on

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

# --- Sicherung, siehe docs/backup.md ------------------------------------------------------------
backup-on: ## Dienst für die tägliche Sicherung starten (macht "make up" von selbst)
	mkdir -p "$(BACKUP_DIR)" && chmod 700 "$(BACKUP_DIR)"
	$(COMPOSE) up -d --build --no-deps backup

backup:    ## Jetzt sichern: PostgreSQL, Iceberg-Katalog und Lake-Dateien
	mkdir -p "$(BACKUP_DIR)" && chmod 700 "$(BACKUP_DIR)"
	$(COMPOSE) run --rm --no-deps backup backup create

backup-list: ## Vorhandene Sicherungen anzeigen
	@$(COMPOSE) run --rm --no-deps backup backup list

backup-verify: ## Prüfsummen einer Sicherung prüfen, z. B. make backup-verify BACKUP=2026-12-22T090000Z
	$(COMPOSE) run --rm --no-deps backup backup verify $(BACKUP)

restore:   ## Datenstand zurückholen (Standard: neueste Sicherung), z. B. make restore BACKUP=2026-12-22T090000Z
	./scripts/restore.sh $(BACKUP)

# --- E-Mail bei neuen ausgenutzten Lücken, siehe docs/benachrichtigungen.md -----------------------
notify-on: ## Dienst für Benachrichtigungen (neu) starten, auch nach Änderungen in der .env
	$(COMPOSE) up -d --build --no-deps notify

notify-test: ## Testmail senden und Schreibweise der Hersteller prüfen
	@$(COMPOSE) run --rm --no-deps notify notify test

notify-vendors: ## Hersteller im KEV-Katalog anzeigen (Schreibweise für NOTIFY_VENDORS)
	@$(COMPOSE) run --rm --no-deps notify notify vendors

# --- Kubernetes lokal (Phase 6): k3s in Docker mit k3d, siehe docs/kubernetes-lokal.md ----------
K3D_CLUSTER ?= threatlake
K3S_IMAGE   ?= rancher/k3s:v1.37.4-k3s1
K3D_PORT    ?= 8080
NS          ?= threatlake
JOB         ?= kev

k3d-up:    ## Lokalen k3s-Cluster mit k3d anlegen (Port 8080 -> Ingress)
	k3d cluster create $(K3D_CLUSTER) --image $(K3S_IMAGE) --agents 0 \
	  -p "$(K3D_PORT):80@loadbalancer" --wait
	kubectl config use-context k3d-$(K3D_CLUSTER)
	kubectl get nodes

k3d-images: ## API- und Collector-Image bauen und in den k3d-Cluster laden
	docker build -t threatlake-api:local api
	docker build -f collectors/Dockerfile -t threatlake-collectors:local .
	k3d image import -c $(K3D_CLUSTER) threatlake-api:local threatlake-collectors:local

helm-install: ## ThreatLake per Helm in den aktuellen Cluster installieren oder aktualisieren
	./scripts/helm-install.sh $(HELM_EXTRA_ARGS)

k8s-run:   ## Einen Collector-Lauf im Cluster sofort starten, z. B. make k8s-run JOB=nvd
	kubectl -n $(NS) create job --from=cronjob/threatlake-collector-$(JOB) $(JOB)-$$(date +%s)
	@echo "Logs: kubectl -n $(NS) logs -f -l threatlake.io/job=$(JOB) --tail=100"

k3d-down:  ## Lokalen Cluster samt Daten löschen
	k3d cluster delete $(K3D_CLUSTER)

# --- Linux-Server lokal (Phase 7): VM mit Multipass, eingerichtet mit Ansible --------------------
vm-up:     ## Ubuntu-VM mit Multipass anlegen und Ansible-Inventar schreiben
	./infra/local-vm/vm-up.sh

vm-images: ## Images für die VM bauen und als Datei ablegen (Ansible lädt sie hoch)
	./infra/local-vm/save-images.sh

ansible:   ## VM härten, k3s installieren und ThreatLake ausrollen (zweiter Lauf: changed=0)
	cd infra/ansible && ansible-galaxy collection install -r requirements.yml >/dev/null \
	  && ansible-playbook -i inventory.ini site.yml

ansible-check: ## ansible-lint und Syntax-Check
	cd infra/ansible && ansible-lint && ansible-playbook -i inventory.example.ini site.yml --syntax-check

vm-down:   ## VM löschen
	multipass delete --purge threatlake

# --- Cloud-Server (optional, später): nur Code, nichts wird bestellt -----------------------------
infra-plan: ## Terraform prüfen, ohne etwas anzulegen (braucht keinen Cloud-Zugang)
	terraform -chdir=infra/terraform init -backend=false
	terraform -chdir=infra/terraform validate
