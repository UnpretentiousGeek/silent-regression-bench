package org.killbill.bench;

import java.math.BigDecimal;

import org.killbill.billing.catalog.api.Currency;

/** The public API counts minor units. The engine stores decimal amounts. */
final class Money {

    private Money() {
    }

    static BigDecimal toEngine(final long minorUnits) {
        return BigDecimal.valueOf(minorUnits, 2);
    }

    static long fromEngine(final BigDecimal amount) {
        return amount.movePointRight(2).longValueExact();
    }

    /** Returns null for a code the engine does not know. */
    static Currency currency(final String code) {
        try {
            return Currency.valueOf(code.toUpperCase(java.util.Locale.ROOT));
        } catch (final IllegalArgumentException e) {
            return null;
        }
    }
}
