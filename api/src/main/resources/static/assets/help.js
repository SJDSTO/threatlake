/*
 * Erklärtexte hinter den Fragezeichen. Ein Eintrag je Begriff:
 *   t = Titel, cat = Kategorie im Glossar, b = Erklärung (statisches HTML), ex = Beispiel (optional)
 * Ein Fragezeichen im HTML: <button class="help" data-help="schluessel">?</button>
 */
window.HELP = {
  helpbutton: {
    t: 'Die Fragezeichen', cat: 'Bedienung',
    b: '<p>Hinter jedem Fragezeichen steckt eine kurze Erklärung des Begriffs daneben. Klick es an, um sie zu öffnen, und klick daneben oder drück Esc, um sie zu schließen.</p><p>Alle Erklärungen findest du auch gesammelt im <b>Glossar</b> links.</p>'
  },

  /* ---------- Schwachstellen ---------- */
  cve: {
    t: 'CVE', cat: 'Schwachstellen',
    b: '<p><b>Common Vulnerabilities and Exposures.</b> Eine weltweit eindeutige Nummer für eine bekannte Sicherheitslücke in einer Software oder einem Gerät.</p><p>Aufbau: <code>CVE-Jahr-laufende Nummer</code>. Das Jahr ist das Jahr der Vergabe, nicht unbedingt der Veröffentlichung.</p>',
    ex: '<b>CVE-2019-0708</b> ist „BlueKeep“, eine Lücke im Windows-Remotedesktop.'
  },
  nvd: {
    t: 'NVD', cat: 'Datenquellen',
    b: '<p>Die <b>National Vulnerability Database</b> des US-Instituts NIST. Sie sammelt alle CVEs und ergänzt Beschreibung, CVSS-Bewertung und betroffene Produkte.</p><p>ThreatLake holt daraus die Grunddaten jeder Schwachstelle.</p>'
  },
  cvss: {
    t: 'CVSS-Wert', cat: 'Schwachstellen',
    b: '<p>Das <b>Common Vulnerability Scoring System</b> bewertet, wie schwer eine Lücke ist, auf einer Skala von <b>0 bis 10</b>. Es berücksichtigt z. B., ob ein Angriff übers Netz möglich ist und ob man dafür angemeldet sein muss.</p><p>Wichtig: CVSS sagt, wie schlimm es <i>wäre</i>, nicht wie wahrscheinlich ein Angriff ist. Dafür gibt es EPSS.</p>',
    ex: '<b>9.8</b> = aus dem Internet ohne Anmeldung voll übernehmbar.'
  },
  'cvss-vector': {
    t: 'CVSS-Vektor', cat: 'Schwachstellen',
    b: '<p>Die Kurzschreibweise, aus der sich der CVSS-Wert berechnet. Jedes Kürzel ist ein Merkmal:</p><p><code>AV:N</code> Angriff übers Netzwerk · <code>AC:L</code> geringe Komplexität · <code>PR:N</code> keine Rechte nötig · <code>UI:N</code> kein Klick des Opfers nötig · <code>C/I/A:H</code> hoher Schaden für Vertraulichkeit, Integrität, Verfügbarkeit.</p>'
  },
  severity: {
    t: 'Schweregrad', cat: 'Schwachstellen',
    b: '<p>Der CVSS-Wert in vier Stufen eingeteilt:</p><div class="scale"><div><span class="badge sev-CRITICAL">CRITICAL</span> 9,0 – 10,0</div><div><span class="badge sev-HIGH">HIGH</span> 7,0 – 8,9</div><div><span class="badge sev-MEDIUM">MEDIUM</span> 4,0 – 6,9</div><div><span class="badge sev-LOW">LOW</span> 0,1 – 3,9</div></div><p style="margin-top:8px">Neue CVEs haben oft noch keinen Wert, weil die NVD sie erst später bewertet.</p>'
  },
  epss: {
    t: 'EPSS', cat: 'Schwachstellen',
    b: '<p>Das <b>Exploit Prediction Scoring System</b> von FIRST schätzt, wie wahrscheinlich eine Lücke in den <b>nächsten 30 Tagen</b> tatsächlich angegriffen wird. Der Wert wird täglich neu berechnet.</p><p>0 % = praktisch kein Risiko, 100 % = fast sicher. Die meisten Lücken liegen unter 1 %.</p>',
    ex: '<b>0,94 (94 %)</b>: Sehr wahrscheinlich, dass Angreifer diese Lücke in den nächsten 30 Tagen ausnutzen. Zuerst patchen.'
  },
  'epss-percentile': {
    t: 'EPSS-Perzentil', cat: 'Schwachstellen',
    b: '<p>Zeigt, wie viel Prozent aller CVEs einen <b>niedrigeren</b> EPSS-Wert haben.</p>',
    ex: 'Perzentil <b>99,6 %</b>: Diese Lücke ist riskanter als 99,6 % aller anderen.'
  },
  kev: {
    t: 'KEV – aktiv ausgenutzt', cat: 'Schwachstellen',
    b: '<p>Der <b>Known Exploited Vulnerabilities Catalog</b> der US-Behörde CISA. Eine Lücke kommt nur hinein, wenn <b>belegt</b> ist, dass Angreifer sie wirklich ausnutzen.</p><p>KEV ist also eine Tatsache, EPSS eine Vorhersage. Beides zusammen zeigt am besten, was dringend ist.</p>'
  },
  'kev-due': {
    t: 'KEV-Frist', cat: 'Schwachstellen',
    b: '<p>Bis zu diesem Datum müssen US-Bundesbehörden die Lücke schließen. Für alle anderen ist es ein guter Richtwert, wie dringend das Patchen ist.</p>'
  },
  ransomware: {
    t: 'Ransomware-Bezug', cat: 'Schwachstellen',
    b: '<p>Die CISA vermerkt, ob die Lücke bekanntermaßen von <b>Ransomware-Gruppen</b> genutzt wird, also von Angreifern, die Daten verschlüsseln und Lösegeld fordern.</p><p><code>Known</code> = ja, bekannt · <code>Unknown</code> = nicht bekannt (heißt nicht „nein“).</p>'
  },
  flags: {
    t: 'Kennzeichen', cat: 'Schwachstellen',
    b: '<p><span class="badge b-kev">KEV</span> Die Lücke wird nachweislich angegriffen.</p><p style="margin-top:6px"><span class="badge b-ransom">Ransomware</span> Auch Ransomware-Gruppen nutzen sie.</p>'
  },
  vendor: {
    t: 'Hersteller', cat: 'Schwachstellen',
    b: '<p>Die Firma hinter dem betroffenen Produkt. ThreatLake sucht den Namen in der KEV-Liste und in den Produktangaben der NVD und ignoriert dabei Groß-/Kleinschreibung, Leer- und Satzzeichen.</p>',
    ex: '<b>Palo Alto Networks</b> findet auch <code>paloaltonetworks</code>.'
  },
  product: {
    t: 'Betroffene Produkte (CPE)', cat: 'Schwachstellen',
    b: '<p>Die NVD beschreibt betroffene Software mit einer <b>CPE</b>-Kennung (Common Platform Enumeration): <code>cpe:2.3:Typ:Hersteller:Produkt:Version:…</code>.</p><p>Typ <code>a</code> = Anwendung, <code>o</code> = Betriebssystem, <code>h</code> = Hardware.</p>'
  },
  published: {
    t: 'Veröffentlicht', cat: 'Schwachstellen',
    b: '<p>Das Datum, an dem die CVE in der NVD veröffentlicht wurde. Bei KEV-Einträgen ohne NVD-Daten bleibt das Feld leer.</p>'
  },
  'cve-status': {
    t: 'NVD-Status', cat: 'Schwachstellen',
    b: '<p>Wie weit die NVD die CVE bearbeitet hat: <code>Received</code> (eingegangen), <code>Awaiting Analysis</code> (wartet), <code>Analyzed</code> (fertig bewertet), <code>Modified</code> (nachträglich geändert), <code>Rejected</code> (zurückgezogen).</p>'
  },
  sort: {
    t: 'Sortierung', cat: 'Bedienung',
    b: '<p><b>EPSS</b>: wahrscheinlichste Angriffe zuerst. <b>CVSS</b>: schwerste Lücken zuerst. <b>Neueste</b>: nach Veröffentlichung. <b>Zuletzt in KEV</b>: frisch als ausgenutzt gemeldete zuerst.</p>'
  },
  fulltext: {
    t: 'Volltextsuche', cat: 'Bedienung',
    b: '<p>Durchsucht Beschreibungen, Hersteller und Produkte aller CVEs mit <b>OpenSearch</b>. Die Wörter müssen nicht exakt in dieser Reihenfolge vorkommen. Die besten Treffer stehen oben.</p>'
  },
  score: {
    t: 'Relevanz', cat: 'Bedienung',
    b: '<p>Wie gut ein Treffer zur Suche passt. Höher ist besser. Der Wert hat keine feste Skala und ist nur innerhalb einer Suche vergleichbar.</p>'
  },

  /* ---------- Indikatoren ---------- */
  ioc: {
    t: 'Indikator (IOC)', cat: 'Indikatoren',
    b: '<p>Ein <b>Indicator of Compromise</b> ist eine Spur, die auf einen Angriff hindeutet: eine IP-Adresse, Domain, URL oder der Hash einer Schaddatei.</p><p>Taucht so ein Wert in deinen Logs auf, hatte vermutlich ein Gerät Kontakt zu Angreifer-Infrastruktur.</p>'
  },
  threatfox: {
    t: 'ThreatFox', cat: 'Datenquellen',
    b: '<p>Eine kostenlose Datenbank von <b>abuse.ch</b> (Schweiz), in der Sicherheitsforscher Indikatoren melden und einer Malware zuordnen. ThreatLake lädt die Meldungen der letzten Tage.</p>'
  },
  'ioc-types': {
    t: 'Was kann ich prüfen?', cat: 'Indikatoren',
    b: '<p><code>ip:port</code> eine IP-Adresse, meist mit Port, z. B. ein Steuerserver.</p><p><code>domain</code> ein Domainname. <code>url</code> eine vollständige Adresse.</p><p><code>md5_hash</code> / <code>sha256_hash</code> ein Fingerabdruck einer Datei. Gleicher Hash = gleiche Datei.</p>',
    ex: 'Gib eine <b>IP</b> ein, findet ThreatLake auch <code>IP:Port</code>-Einträge. Eine <b>Domain</b> findet auch URLs auf dieser Domain.'
  },
  hash: {
    t: 'Datei-Hash', cat: 'Indikatoren',
    b: '<p>Ein Fingerabdruck einer Datei, aus ihrem Inhalt berechnet. Ändert sich ein einziges Byte, ändert sich der ganze Hash. MD5 hat 32 Zeichen, SHA-256 hat 64.</p><p>So kann man eine Schaddatei erkennen, ohne sie öffnen zu müssen.</p>'
  },
  'threat-type': {
    t: 'Bedrohungsart', cat: 'Indikatoren',
    b: '<p><code>botnet_cc</code> ein <b>Steuerserver</b> (Command &amp; Control), über den Angreifer infizierte Rechner fernsteuern.</p><p><code>payload_delivery</code> ein Server, der <b>Schadsoftware verteilt</b>.</p><p><code>payload</code> die <b>Schaddatei</b> selbst (meist als Hash).</p>'
  },
  'malware-family': {
    t: 'Malware-Familie', cat: 'Indikatoren',
    b: '<p>Der Name der Schadsoftware, zu der ein Indikator gehört. Familien fassen viele Varianten derselben Malware zusammen.</p>',
    ex: '<b>AsyncRAT</b> ist ein Fernsteuerungs-Trojaner, <b>ClearFake</b> lockt mit gefälschten Browser-Updates.'
  },
  confidence: {
    t: 'Vertrauen', cat: 'Indikatoren',
    b: '<p>Wie sicher sich der Melder bei ThreatFox ist, dass der Indikator wirklich bösartig ist, von <b>0 bis 100 %</b>. 100 % heißt geprüft und bestätigt, 50 % eher ein Verdacht.</p>'
  },
  'first-seen': {
    t: 'Zuerst / zuletzt gesehen', cat: 'Indikatoren',
    b: '<p><b>Zuerst gesehen</b>: wann der Indikator gemeldet wurde. <b>Zuletzt gesehen</b>: wann er zuletzt aktiv beobachtet wurde. Alte Indikatoren können inzwischen harmlos sein, z. B. wenn eine IP neu vergeben wurde.</p>'
  },
  tags: {
    t: 'Tags', cat: 'Indikatoren',
    b: '<p>Freie Schlagwörter des Melders, z. B. die Malware-Version, die Angriffskampagne oder das Hosting-Land.</p>'
  },
  defang: {
    t: 'Entschärfte Schreibweise', cat: 'Indikatoren',
    b: '<p>Bösartige Adressen werden absichtlich „kaputt“ geschrieben, damit niemand sie versehentlich anklickt: <code>.</code> wird zu <code>[.]</code>, <code>http</code> wird zu <code>hxxp</code>.</p><p>ThreatLake zeigt alle Indikatoren so an. Du kannst sie auch so eingeben.</p>',
    ex: '<code>hxxp://evil[.]example/gate[.]php</code> = <code>http://evil.example/gate.php</code>'
  },
  'unknown-ioc': {
    t: 'Nicht bekannt heißt nicht sicher', cat: 'Indikatoren',
    b: '<p>„Nicht bekannt“ bedeutet nur, dass ThreatFox den Wert in den geladenen Daten nicht kennt. Er kann trotzdem bösartig sein, z. B. weil er neu ist oder nie gemeldet wurde.</p>'
  },
  'lookup-vs-search': {
    t: 'Exakt prüfen oder unscharf suchen?', cat: 'Bedienung',
    b: '<p><b>Exakt prüfen</b> (PostgreSQL): beantwortet eindeutig „bekannt ja/nein“ für genau diesen Wert.</p><p><b>Unscharf suchen</b> (OpenSearch): findet auch Teile und Tippfehler. Gut zum Stöbern, z. B. nach einer Malware-Familie.</p>',
    ex: '<b>lokbit</b> findet <b>LockBit</b>, <b>paypal</b> findet <code>login-paypal-secure…</code>.'
  },

  /* ---------- Zeitreise ---------- */
  asof: {
    t: 'Datenstand vom (Time Travel)', cat: 'Data Lake',
    b: '<p>Der Data Lake vergisst nichts: Jeder Lauf speichert einen neuen <b>Stand</b>, der alte bleibt erhalten. Mit einem Datum hier rechnet ThreatLake die Monatszahlen so, wie sie <b>am Ende dieses Tages</b> aussahen.</p><p>So siehst du z. B., wie viele CVEs nachträglich als kritisch eingestuft wurden.</p><p>Es geht nur bis zum ersten gespeicherten Stand zurück (siehe Liste „Gespeicherte Datenstände“).</p>'
  },
  snapshot: {
    t: 'Datenstand (Snapshot)', cat: 'Data Lake',
    b: '<p>Ein <b>Snapshot</b> ist ein eingefrorener Zustand einer Lake-Tabelle. Iceberg legt bei jeder Änderung einen neuen an, ohne die alten zu löschen. Darauf beruht die Zeitreise.</p><p>Sehr alte Stände räumt <code>make maintain</code> irgendwann auf.</p>'
  },
  'snapshot-op': {
    t: 'Vorgang', cat: 'Data Lake',
    b: '<p>Was bei diesem Stand passiert ist: <code>append</code> = Zeilen hinzugefügt, <code>overwrite</code> = Zeilen ersetzt oder zusammengeführt, <code>replace</code> = Dateien neu geordnet (Wartung, Inhalt gleich), <code>delete</code> = Zeilen gelöscht.</p>'
  },
  diff: {
    t: 'Differenz', cat: 'Data Lake',
    b: '<p>Heute minus früherer Stand. <span class="c-red">+12</span> heißt: Für diesen Monat gibt es heute 12 CVEs mehr als damals, meist weil die NVD sie inzwischen bewertet hat.</p>'
  },
  'nvd-lag': {
    t: 'Warum die letzten Monate niedrig sind', cat: 'Data Lake',
    b: '<p>Die NVD vergibt den CVSS-Wert oft erst Wochen nach der Veröffentlichung. Bis dahin hat eine CVE keinen Schweregrad und zählt nicht als „kritisch“. Die Zahlen der letzten Monate steigen deshalb nachträglich noch an.</p><p>Genau das kannst du mit dem Vergleich „vor 30 Tagen“ sichtbar machen.</p>'
  },
  'chart-month': {
    t: 'Diagramm CVEs pro Monat', cat: 'Data Lake',
    b: '<p>Jeder Balken ist ein Monat, die Höhe die Anzahl der CVEs mit dem gewählten Schweregrad, die in diesem Monat veröffentlicht wurden. Fahr mit der Maus über einen Balken für die genaue Zahl.</p><p>Die Zahlen kommen aus der Gold-Tabelle <code>gold.cves_per_month</code> im Lake.</p>'
  },
  'chart-vendors': {
    t: 'Top-Hersteller in KEV', cat: 'Schwachstellen',
    b: '<p>Die Hersteller mit den meisten <b>nachweislich angegriffenen</b> Lücken. Der rote Teil zeigt, wie viele davon auch Ransomware-Gruppen nutzen.</p><p>Viele Einträge heißen nicht „unsicherer Hersteller“, sondern oft „sehr verbreitete Software“.</p>'
  },

  /* ---------- Betrieb ---------- */
  ingest: {
    t: 'Aktualisierung (Ingest)', cat: 'Betrieb',
    b: '<p>ThreatLake holt neue Daten nicht von selbst. Mit <code>make ingest</code> im Terminal rufst du alle Quellen ab, baust den Lake neu und aktualisierst die Suche.</p><p>Je öfter du das machst, desto mehr frühere Datenstände entstehen für die Zeitreise.</p>'
  },
  sources: {
    t: 'Datenquellen', cat: 'Datenquellen',
    b: '<p><b>NVD</b>: alle CVEs mit Beschreibung und CVSS. <b>CISA KEV</b>: nachweislich ausgenutzte Lücken. <b>FIRST EPSS</b>: tägliche Angriffswahrscheinlichkeit. <b>ThreatFox</b>: Indikatoren mit Malware-Zuordnung.</p><p>Alle Quellen sind öffentlich und kostenlos.</p>'
  },
  'run-status': {
    t: 'Status eines Laufs', cat: 'Betrieb',
    b: '<p><span class="badge b-ok">ok</span> erfolgreich · <span class="badge b-running">running</span> läuft gerade · <span class="badge b-failed">failed</span> fehlgeschlagen, z. B. Quelle nicht erreichbar oder API-Key falsch. Details zeigt das Terminal bzw. der Admin-Endpunkt.</p>'
  },
  health: {
    t: 'API-Status', cat: 'Betrieb',
    b: '<p>Zeigt, ob die ThreatLake-API antwortet. Ist er rot, läuft der Dienst nicht: Starte Docker Desktop und führe <code>make up</code> aus.</p>'
  },
  collector: {
    t: 'Collector', cat: 'Betrieb',
    b: '<p>Kleine Python-Programme, je eines pro Quelle. Sie laden die Daten herunter, speichern sie roh im Lake und den aktuellen Stand in PostgreSQL. Jeder Lauf wird im Protokoll <code>ingest_run</code> vermerkt.</p>'
  },
  datalake: {
    t: 'Data Lake', cat: 'Data Lake',
    b: '<p>Ein großer Speicher, in dem Daten als Dateien abgelegt werden, inklusive aller früheren Stände. Anders als eine normale Datenbank überschreibt er nichts, sondern hängt neue Versionen an.</p>'
  },
  medallion: {
    t: 'Bronze, Silver, Gold', cat: 'Data Lake',
    b: '<p>Die Daten durchlaufen drei Stufen: <b>Bronze</b> roh wie geliefert, <b>Silver</b> bereinigt und ohne Doppelte, <b>Gold</b> fertig ausgewertet. So kann man jederzeit aus den Rohdaten neu rechnen.</p>'
  },
  bronze: { t: 'Bronze-Schicht', cat: 'Data Lake', b: '<p>Die unveränderten Antworten der Quellen als JSON, nach Quelle und Tag abgelegt. Wird nie verändert und dient als Beweis und zum Neuberechnen.</p>' },
  silver: { t: 'Silver-Schicht', cat: 'Data Lake', b: '<p>Aus Bronze gebaute, saubere Tabellen mit festen Spalten: <code>cve</code>, <code>kev</code>, <code>epss</code>, <code>ioc</code>. Doppelte Einträge werden per <code>MERGE</code> zusammengeführt. Auf <code>silver.cve</code> läuft die Zeitreise.</p>' },
  gold: { t: 'Gold-Schicht', cat: 'Data Lake', b: '<p>Fertig gerechnete Auswertungen, z. B. <code>gold.cves_per_month</code>. Abfragen darauf sind schnell, weil nichts mehr gezählt werden muss.</p>' },
  postgres: { t: 'PostgreSQL', cat: 'Technik', b: '<p>Eine klassische Datenbank. Sie hält den <b>aktuellen</b> Stand und beantwortet die Fragen 1 und 2 in Millisekunden.</p>' },
  iceberg: { t: 'Apache Iceberg', cat: 'Technik', b: '<p>Ein offenes Tabellenformat für Data Lakes. Es speichert Tabellen als Dateien plus Metadaten und merkt sich jede Version. Dadurch sind Zeitreisen per SQL möglich.</p>' },
  seaweedfs: { t: 'SeaweedFS', cat: 'Technik', b: '<p>Ein Dateispeicher, der sich wie Amazon S3 verhält, aber lokal läuft. Hier liegen die Dateien des Data Lake.</p>' },
  lakekeeper: { t: 'Lakekeeper', cat: 'Technik', b: '<p>Der <b>Katalog</b> des Lake: ein Verzeichnis, welche Tabellen es gibt und welcher Stand gerade aktuell ist.</p>' },
  trino: { t: 'Trino', cat: 'Technik', b: '<p>Eine SQL-Engine, die direkt auf den Lake-Dateien rechnet. Sie baut Silver und Gold und beantwortet Frage 3 inklusive Zeitreise.</p>' },
  opensearch: { t: 'OpenSearch', cat: 'Technik', b: '<p>Eine Suchmaschine wie bei einer Website-Suche. Sie findet Teilwörter und verträgt Tippfehler und steckt hinter „Textsuche“ und „Unscharf suchen“.</p>' },
  restapi: {
    t: 'REST-API', cat: 'Technik',
    b: '<p>Eine Schnittstelle, über die Programme Daten abfragen: Man ruft eine Adresse wie <code>/api/v1/iocs/lookup?value=…</code> auf und bekommt die Antwort als <b>JSON</b>. Diese Seite macht genau das im Hintergrund.</p>'
  },
  swagger: { t: 'Swagger UI', cat: 'Technik', b: '<p>Eine automatisch erzeugte Seite, die alle API-Endpunkte auflistet und zum Ausprobieren anbietet. Praktisch für Entwickler, für den Alltag ist diese Oberfläche hier gedacht.</p>' },
  'http-status': { t: 'HTTP-Statuscodes', cat: 'Technik', b: '<p>Jede API-Antwort hat eine Nummer: <b>2xx</b> = Erfolg, <b>4xx</b> = Fehler in der Anfrage, <b>5xx</b> = Fehler auf Serverseite.</p>' },

  /* ---------- Benachrichtigungen ---------- */
  notify: {
    t: 'Benachrichtigungen', cat: 'Bedienung',
    b: '<p>ThreatLake ruft die KEV-Liste stündlich ab. Kommt eine Lücke bei einem deiner Hersteller dazu, bekommst du eine E-Mail. Mehrere neue Lücken stehen gesammelt in einer E-Mail, und jede kommt nur einmal.</p><p>Was beim Einschalten schon in der Liste steht, wird nicht gemeldet. Schläft dein Rechner, kommt die E-Mail, sobald ThreatLake wieder läuft.</p>'
  },
  access: {
    t: 'Geschützte Seite', cat: 'Bedienung',
    b: '<p>Hier geht es um dein Postfach, deshalb ist die Seite nicht einfach offen. <code>make settings</code> beweist, dass du Zugriff auf den Ordner von ThreatLake hast, und öffnet sie für eine Stunde in diesem Browser-Tab.</p><p>Dein Mail-Passwort wird verschlüsselt gespeichert und nie wieder angezeigt, auch hier nicht.</p>'
  },
  mailbox: {
    t: 'Postfach', cat: 'Bedienung',
    b: '<p>ThreatLake hat kein eigenes Postfach. Es meldet sich bei deinem an und schickt die E-Mail von dort, normalerweise an dich selbst. Die Verbindung ist immer verschlüsselt (TLS).</p>'
  },
  'app-password': {
    t: 'App-Passwort', cat: 'Bedienung',
    b: '<p>Ein zusätzliches Passwort nur für ein einzelnes Programm. Du legst es beim Anbieter an und kannst es dort jederzeit löschen, ohne dein normales Passwort zu ändern. Gmail und iCloud verlangen es.</p>'
  }
};
