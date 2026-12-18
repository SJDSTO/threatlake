package de.threatlake.api.cve;

/** Sortierung der CVE-Liste; die SQL-Fragmente sind fest, nie aus Nutzereingaben gebaut. */
public enum CveSort {
    EPSS("e.score DESC NULLS LAST"),
    CVSS("c.cvss_score DESC NULLS LAST"),
    PUBLISHED("c.published DESC NULLS LAST"),
    KEV_ADDED("k.date_added DESC NULLS LAST");

    private final String orderBy;

    CveSort(String orderBy) {
        this.orderBy = orderBy;
    }

    public String orderBy() {
        return orderBy;
    }
}
