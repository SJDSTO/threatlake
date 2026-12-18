package de.threatlake.api.ioc;

import java.util.regex.Pattern;

/**
 * Entschärft Indikatoren für die Ausgabe ({@code hxxp://evil[.]example}), damit niemand sie
 * versehentlich anklickt, und macht entschärfte Eingaben wieder suchbar.
 */
public final class Defang {

    private static final Pattern SCHEME = Pattern.compile("^(?i)http(s?)://");
    private static final Pattern DEFANGED_SCHEME = Pattern.compile("^(?i)hxxp(s?)://");

    private Defang() { }

    public static String defang(String type, String value) {
        if (value == null || type == null) {
            return value;
        }
        String t = type.toLowerCase();
        if (t.contains("hash")) {
            return value;
        }
        String v = SCHEME.matcher(value).replaceFirst("hxxp$1://");
        return v.replace(".", "[.]");
    }

    public static String refang(String value) {
        if (value == null) {
            return null;
        }
        String v = value.strip().replace("[.]", ".").replace("(.)", ".").replace("[:]", ":");
        return DEFANGED_SCHEME.matcher(v).replaceFirst("http$1://");
    }
}
