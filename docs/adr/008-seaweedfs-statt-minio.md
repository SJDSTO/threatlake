# ADR-008: SeaweedFS statt MinIO als Objektspeicher

Status: angenommen
Datum: 2026-12-21

## Kontext
Iceberg braucht S3-kompatiblen Speicher für Daten- und Metadatendateien. Er soll lokal in Docker und auf
k3s laufen, ohne Lizenzkosten und ohne Cloud-Konto. MinIO war lange die übliche Wahl, hat die
Community-Edition 2025 aber weitgehend eingestellt (keine offiziellen Images mehr, Weiterentwicklung nur
noch in der kommerziellen Variante) und steht unter AGPL.

## Entscheidung
SeaweedFS stellt die S3-Schnittstelle bereit (`seaweedfs:8333`). Ein eigener Einstiegspunkt legt beim Start
Zugangsdaten aus der `.env` bzw. dem Kubernetes-Secret an. Lakekeeper und PyIceberg sprechen ihn mit
Pfad-Adressierung (`path-style`) an, der Bucket heißt `warehouse` (`LAKE_BUCKET`).

## Alternativen
- MinIO: bekannt und gut dokumentiert, aber unsichere Zukunft der freien Version
- Garage: schlank, aber weniger S3-Funktionen (z. B. bei Multipart und Versionierung)
- Echter Cloud-Speicher (S3, R2): kostet Geld und widerspricht ADR-007 (lokal zuerst)

## Konsequenzen
+ Apache-2.0-Lizenz, aktive Entwicklung, läuft als ein einziger Container
+ Bei einem späteren Umzug auf echten S3 ändern sich nur Endpunkt und Zugangsdaten
- Kleinere Community als MinIO; Fehlermeldungen sind manchmal knapp
