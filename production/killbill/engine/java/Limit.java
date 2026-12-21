package org.killbill.billing.payment.core.merchant;

import java.math.BigDecimal;
import java.sql.*;
import org.killbill.billing.payment.api.TransactionType;

final class Limit {
    static boolean permits(Connection db, Dispatch op, String merchant) throws SQLException {
        if (op.kind != TransactionType.PURCHASE || !op.currency.name().equals("USD")) return true;
        BigDecimal cap;
        try (PreparedStatement q = db.prepareStatement(
                "SELECT daily_usd FROM merchant_policy WHERE merchant=? FOR UPDATE")) {
            q.setString(1, merchant);
            try (ResultSet row = q.executeQuery()) {
                if (!row.next()) return true;
                cap = row.getBigDecimal(1);
            }
        }
        if (cap == null) return true;
        try (PreparedStatement q = db.prepareStatement(
                "SELECT COALESCE(SUM(amount),0) FROM merchant_dispatch WHERE account_id=? " +
                "AND business_day=UTC_DATE() AND currency='USD' AND kind='PURCHASE' AND outcome IN ('OK','UNKNOWN')")) {
            q.setString(1, op.account.toString());
            try (ResultSet total = q.executeQuery()) {
                total.next();
                return total.getBigDecimal(1).add(op.amount).compareTo(cap) <= 0;
            }
        }
    }
}
