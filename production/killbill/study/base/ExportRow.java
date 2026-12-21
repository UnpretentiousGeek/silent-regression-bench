package org.killbill.billing.payment.settlement;

import com.fasterxml.jackson.databind.JsonNode;
import java.util.UUID;
import org.joda.time.DateTime;
import org.killbill.billing.catalog.api.Currency;
import org.killbill.billing.payment.api.DefaultPaymentTransaction;
import org.killbill.billing.payment.api.PaymentTransaction;
import org.killbill.billing.payment.api.TransactionStatus;
import org.killbill.billing.payment.api.TransactionType;

/** Convert one account-enriched Kill Bill HTTP transaction into the core model. */
final class ExportRow {
    static PaymentTransaction transaction(JsonNode row) {
        boolean processed = row.hasNonNull("processedAmount");
        DateTime date = DateTime.parse(row.get("effectiveDate").asText());
        return new DefaultPaymentTransaction(
            UUID.fromString(row.get("transactionId").asText()), null,
            row.path("transactionExternalKey").asText(), date, date,
            UUID.fromString(row.get("paymentId").asText()),
            TransactionType.valueOf(row.get("transactionType").asText()),
            date, TransactionStatus.valueOf(row.get("status").asText()),
            row.get("amount").decimalValue(), Currency.valueOf(row.get("currency").asText()),
            processed ? row.get("processedAmount").decimalValue() : null,
            processed ? Currency.valueOf(row.get("processedCurrency").asText()) : null,
            null, null, null);
    }
}
