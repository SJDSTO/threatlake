package de.threatlake.api.error;

import jakarta.validation.ConstraintViolationException;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.HttpStatusCode;
import org.springframework.http.ProblemDetail;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.context.request.WebRequest;
import org.springframework.web.method.annotation.HandlerMethodValidationException;
import org.springframework.web.servlet.mvc.method.annotation.ResponseEntityExceptionHandler;

/**
 * Einheitliches Fehlerformat (RFC 9457 Problem Details). Meldungen sagen, was falsch war und
 * wie es richtig geht, aber nie Stacktraces oder SQL.
 */
@RestControllerAdvice
public class ApiErrors extends ResponseEntityExceptionHandler {

    private static final Logger log = LoggerFactory.getLogger(ApiErrors.class);

    private static final String INVALID = "Ungültiger Parameter. Erwartet wird z. B. eine CVE-ID wie CVE-2024-3400, "
        + "severity LOW, MEDIUM, HIGH oder CRITICAL, minEpss zwischen 0 und 1 und Datumsangaben wie 2026-11-18.";

    @ExceptionHandler(NotFoundException.class)
    public ProblemDetail notFound(NotFoundException ex) {
        ProblemDetail pd = ProblemDetail.forStatusAndDetail(HttpStatus.NOT_FOUND, ex.getMessage());
        pd.setTitle(ex.title());
        return pd;
    }

    @ExceptionHandler(BadRequestException.class)
    public ProblemDetail badRequest(BadRequestException ex) {
        ProblemDetail pd = ProblemDetail.forStatusAndDetail(HttpStatus.BAD_REQUEST, ex.getMessage());
        pd.setTitle("Ungültige Anfrage");
        return pd;
    }

    @ExceptionHandler(ConstraintViolationException.class)
    public ProblemDetail invalid(ConstraintViolationException ex) {
        ProblemDetail pd = ProblemDetail.forStatusAndDetail(HttpStatus.BAD_REQUEST, INVALID);
        pd.setTitle("Ungültige Anfrage");
        return pd;
    }

    @ExceptionHandler(BackendUnavailableException.class)
    public ProblemDetail unavailable(BackendUnavailableException ex) {
        log.warn("{} nicht verfügbar: {}", ex.backend(), ex.getCause() == null ? ex.getMessage() : ex.getCause().toString());
        ProblemDetail pd = ProblemDetail.forStatusAndDetail(HttpStatus.SERVICE_UNAVAILABLE, ex.getMessage());
        pd.setTitle(ex.backend() + " nicht verfügbar");
        return pd;
    }

    @Override
    protected ResponseEntity<Object> handleHandlerMethodValidationException(HandlerMethodValidationException ex,
            HttpHeaders headers, HttpStatusCode status, WebRequest request) {
        ProblemDetail pd = ProblemDetail.forStatusAndDetail(HttpStatus.BAD_REQUEST, INVALID);
        pd.setTitle("Ungültige Anfrage");
        return ResponseEntity.badRequest().body(pd);
    }

    @Override
    protected ResponseEntity<Object> handleTypeMismatch(org.springframework.beans.TypeMismatchException ex,
            HttpHeaders headers, HttpStatusCode status, WebRequest request) {
        ProblemDetail pd = ProblemDetail.forStatusAndDetail(HttpStatus.BAD_REQUEST, INVALID);
        pd.setTitle("Ungültige Anfrage");
        return ResponseEntity.badRequest().body(pd);
    }
}
