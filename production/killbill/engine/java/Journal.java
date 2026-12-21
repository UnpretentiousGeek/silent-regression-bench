package org.killbill.billing.payment.core.merchant;

import java.sql.*;
import java.util.UUID;
import org.killbill.billing.payment.api.TransactionType;

final class Journal {
    static String origin(Dispatch op) throws SQLException {
        try (Connection db = Dispatch.open(); PreparedStatement q = db.prepareStatement(
                "SELECT provider FROM merchant_dispatch WHERE account_id=? AND payment=? AND kind='PURCHASE' AND outcome='OK'")) {
            q.setString(1, op.account.toString());
            q.setString(2, op.payment.toString());
            try (ResultSet rows = q.executeQuery()) {
                if (!rows.next()) return null;
                String provider = rows.getString(1);
                return rows.next() ? null : provider;
            }
        }
    }

    static boolean reserve(Dispatch op, String provider, String merchant) throws SQLException {
        try (Connection db = Dispatch.open()) {
            db.setAutoCommit(false);
            try {
                // limit
                try (PreparedStatement q = db.prepareStatement(
                        "INSERT INTO merchant_dispatch(tx,account_id,payment,kind,amount,currency,provider,business_day,outcome) " +
                        "VALUES(?,?,?,?,?,?,?,UTC_DATE(),'UNKNOWN')")) {
                    q.setString(1, op.tx.toString());
                    q.setString(2, op.account.toString());
                    q.setString(3, op.payment.toString());
                    q.setString(4, op.kind.name());
                    q.setBigDecimal(5, op.amount);
                    q.setString(6, op.currency.name());
                    q.setString(7, provider);
                    q.executeUpdate();
                }
                db.commit();
                return true;
            } catch (SQLException e) {
                db.rollback();
                throw e;
            }
        }
    }

    static void update(UUID tx, String provider, String outcome) throws SQLException {
        try (Connection db = Dispatch.open(); PreparedStatement q = db.prepareStatement(
                "UPDATE merchant_dispatch SET provider=?, outcome=? WHERE tx=? AND outcome='UNKNOWN'")) {
            q.setString(1, provider);
            q.setString(2, outcome);
            q.setString(3, tx.toString());
            if (q.executeUpdate() != 1) throw new SQLException("missing dispatch");
        }
    }
}
