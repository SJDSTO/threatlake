package de.threatlake.api.error;

/** Ein abgeleiteter Speicher (Trino-Lake oder OpenSearch) ist nicht erreichbar oder noch leer. */
public class BackendUnavailableException extends RuntimeException {

    private final String backend;

    public BackendUnavailableException(String backend, String detail, Throwable cause) {
        super(detail, cause);
        this.backend = backend;
    }

    public String backend() {
        return backend;
    }
}
