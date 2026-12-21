package org.killbill.billing.payment.settlement;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.node.ObjectNode;
import java.math.BigDecimal;
import java.time.Instant;
import java.time.ZoneId;
import java.time.LocalDate;
import java.time.LocalTime;
import org.killbill.billing.payment.api.PaymentTransaction;
import org.killbill.billing.payment.api.TransactionStatus;
import org.killbill.billing.payment.api.TransactionType;

final class Report {
    static String day(JsonNode state, String account, PaymentTransaction tx) {
        return Instant.ofEpochMilli(tx.getEffectiveDate().getMillis()).atZone(ZoneId.of("UTC")).toLocalDate().toString();
    }

    static int sign(TransactionType type) {
        return type == TransactionType.PURCHASE || type == TransactionType.CAPTURE ? 1 : 0;
    }

    static ObjectNode create(JsonNode state) {
        ObjectNode result = Settlement.JSON.createObjectNode();
        for (JsonNode row : state.path("transactions")) {
            PaymentTransaction tx = ExportRow.transaction(row);
            int direction = sign(tx.getTransactionType());
            if (tx.getTransactionStatus() != TransactionStatus.SUCCESS || direction == 0) continue;
            String account = row.get("accountId").asText();
            String currency = tx.getProcessedCurrency().name();
            String key = account + "/" + currency + "/" + day(state, account, tx);
            BigDecimal value = tx.getProcessedAmount().multiply(BigDecimal.valueOf(direction));
            ObjectNode bucket = result.with(key);
            bucket.put("gross", bucket.path("gross").decimalValue().add(value));
            bucket.put("count", bucket.path("count").asInt() + 1);
        }
        return result;
    }
}
