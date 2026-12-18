package de.threatlake.api.cve;

/** Filter der CVE-Liste. {@code vendor} trifft KEV-Hersteller und CPE-Hersteller, ohne Groß/klein und Satzzeichen. */
public record CveQuery(String vendor, Severity severity, boolean kevOnly, Double minEpss, CveSort sort,
                       int page, int size) { }
