# ADR-005: k3s statt verwaltetem Kubernetes

Status: angenommen
Datum: 2026-12-20

## Kontext
ThreatLake soll auf Kubernetes laufen, lokal auf einem Mac ohne laufende Kosten und später auf einem
einzelnen, selbst gehosteten Server. Verwaltete Angebote (EKS, AKS, GKE) kosten schon ohne Last Geld und
verbergen den Betrieb, den das Projekt zeigen soll.

## Entscheidung
k3s als Distribution: lokal in Docker über k3d, auf einer VM oder einem Server per Ansible installiert.
Derselbe Helm-Chart läuft überall; Unterschiede stehen nur in Values-Dateien (`values-local.yaml`,
`values-ci.yaml`).

## Alternativen
- kind oder minikube: gut für lokal, aber nicht für den Server gedacht
- Verwaltetes Kubernetes: kein Betriebsaufwand, aber dauerhafte Kosten und Bindung an einen Anbieter
- Docker Compose auf dem Server: einfacher, aber ohne CronJobs, NetworkPolicies und Selbstheilung

## Konsequenzen
+ Ein Cluster in einer Datei, Traefik und local-path-Volumes sind dabei
+ Identischer Ablauf auf Laptop, VM, Server und im CI-Runner
- Ein Knoten, keine Hochverfügbarkeit; für ein Demo- und Lernprojekt ausreichend
