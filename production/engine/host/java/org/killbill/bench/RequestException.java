package org.killbill.bench;

/** A request the client has to change. */
final class RequestException extends RuntimeException {

    private static final long serialVersionUID = 1L;

    final int status;

    RequestException(final int status, final String message) {
        super(message);
        this.status = status;
    }
}
