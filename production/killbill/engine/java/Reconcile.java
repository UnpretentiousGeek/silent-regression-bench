package org.killbill.billing.payment.core.merchant;

import java.sql.*;
import java.util.*;
import org.joda.time.DateTime;
import org.killbill.billing.catalog.api.Currency;
import org.killbill.billing.payment.api.TransactionType;
import org.killbill.billing.payment.plugin.api.*;

public final class Reconcile {
    public static List<PaymentTransactionInfoPlugin> read(UUID account, UUID payment, DateTime now)
            throws PaymentPluginApiException {
        List<PaymentTransactionInfoPlugin> items = new ArrayList<>();
        try (Connection db = Dispatch.open(); PreparedStatement q = db.prepareStatement(
                "SELECT * FROM merchant_dispatch WHERE account_id=? AND payment=?")) {
            q.setString(1, account.toString());
            q.setString(2, payment.toString());
            try (ResultSet rows = q.executeQuery()) {
                while (rows.next()) {
                    Dispatch op = new Dispatch(account, payment, UUID.fromString(rows.getString("tx")),
                        TransactionType.valueOf(rows.getString("kind")), rows.getBigDecimal("amount"),
                        Currency.valueOf(rows.getString("currency")), now);
                    String provider = rows.getString("provider");
                    String outcome = rows.getString("outcome");
                    if (outcome.equals("UNKNOWN")) {
                        String payload = op.payload();
                        String reply = Dispatch.exchange(provider, "LOOKUP " + payload);
                        if (reply.equals("OK " + payload) || reply.equals("DECLINED " + payload)) {
                            outcome = reply.split(" ")[0];
                            Journal.update(op.tx, provider, outcome);
                        }
                    }
                    items.add(op.result(outcome));
                }
            }
            return items;
        } catch (SQLException e) {
            throw new PaymentPluginApiException("merchant lookup", e.toString());
        }
    }
}
