package org.killbill.bench;

import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.util.ArrayList;
import java.util.List;

import javax.sql.DataSource;

/** Client intent and gateway outcomes. Settlement state lives in the engine, not here. */
final class OperationStore {

    static final String DDL =
            "create table if not exists operations (" +
            " sequence bigint auto_increment primary key," +
            " id varchar(36) not null unique," +
            " kind varchar(10) not null," +
            " idempotency_key varchar(255) not null," +
            " order_id varchar(255) unique," +
            " charge_id varchar(36)," +
            " amount bigint not null," +
            " currency varchar(10) not null," +
            " payment_method varchar(255)," +
            " gateway_status varchar(10)," +
            " gateway_id varchar(255)," +
            " failure_code varchar(255)," +
            " unique (kind, idempotency_key))";

    private final DataSource dataSource;

    OperationStore(final DataSource dataSource) {
        this.dataSource = dataSource;
    }

    /** Returns false when another request already holds the key or the order. */
    boolean insert(final Operation op) {
        try {
            update("insert into operations (id, kind, idempotency_key, order_id, charge_id, amount, currency, payment_method)" +
                   " values (?, ?, ?, ?, ?, ?, ?, ?)",
                   op.id, op.kind, op.idempotencyKey, op.orderId, op.chargeId, op.amount, op.currency, op.paymentMethod);
            return true;
        } catch (final IllegalStateException e) {
            if (e.getCause() instanceof SQLException && ((SQLException) e.getCause()).getSQLState().startsWith("23")) {
                return false;
            }
            throw e;
        }
    }

    /** The first final gateway outcome wins. Replays and duplicate events change nothing. */
    void recordOutcome(final String id, final String status, final String gatewayId, final String failureCode) {
        update("update operations set gateway_status = ?, gateway_id = ?, failure_code = ? where id = ? and gateway_status is null",
               status, gatewayId, failureCode, id);
    }

    Operation byId(final String id) {
        return first("id = ?", id);
    }

    Operation byKey(final String kind, final String key) {
        return first("kind = ? and idempotency_key = ?", kind, key);
    }

    Operation byOrder(final String orderId) {
        return first("order_id = ?", orderId);
    }

    List<Operation> charges() {
        return query("kind = ?", Operation.CHARGE);
    }

    List<Operation> refunds(final String chargeId) {
        return query("charge_id = ?", chargeId);
    }

    List<Operation> all() {
        return query("1 = 1");
    }

    private Operation first(final String where, final Object... args) {
        final List<Operation> found = query(where, args);
        return found.isEmpty() ? null : found.get(0);
    }

    private List<Operation> query(final String where, final Object... args) {
        try (final Connection connection = dataSource.getConnection();
             final PreparedStatement statement = prepare(connection, "select * from operations where " + where + " order by sequence", args);
             final ResultSet rows = statement.executeQuery()) {
            final List<Operation> result = new ArrayList<>();
            while (rows.next()) {
                result.add(new Operation(rows.getString("id"), rows.getString("kind"), rows.getString("idempotency_key"),
                                         rows.getString("order_id"), rows.getString("charge_id"), rows.getLong("amount"),
                                         rows.getString("currency"), rows.getString("payment_method"),
                                         rows.getString("gateway_status"), rows.getString("gateway_id"), rows.getString("failure_code")));
            }
            return result;
        } catch (final SQLException e) {
            throw new IllegalStateException(e);
        }
    }

    private void update(final String sql, final Object... args) {
        try (final Connection connection = dataSource.getConnection();
             final PreparedStatement statement = prepare(connection, sql, args)) {
            statement.executeUpdate();
        } catch (final SQLException e) {
            throw new IllegalStateException(e);
        }
    }

    private static PreparedStatement prepare(final Connection connection, final String sql, final Object... args) throws SQLException {
        final PreparedStatement statement = connection.prepareStatement(sql);
        for (int i = 0; i < args.length; i++) {
            statement.setObject(i + 1, args[i]);
        }
        return statement;
    }
}
