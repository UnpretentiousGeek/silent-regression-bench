package org.killbill.billing.payment.core.merchant;

import java.io.*;
import java.math.BigDecimal;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.sql.*;
import java.util.*;
import org.joda.time.DateTime;
import org.killbill.billing.catalog.api.Currency;
import org.killbill.billing.payment.api.TransactionType;
import org.killbill.billing.payment.plugin.api.*;
import org.killbill.billing.payment.provider.DefaultNoOpPaymentInfoPlugin;

/** Opt-in synthetic external provider for the isolated benchmark. */
public final class Dispatch {
    public static boolean enabled() {
        return "1".equals(System.getenv("SRB_ENGINE"));
    }

    static Connection open() throws SQLException {
        try {
            Class.forName("com.mysql.cj.jdbc.Driver");
        } catch (ClassNotFoundException e) {
            throw new SQLException("Missing application JDBC driver", e);
        }
        return DriverManager.getConnection(System.getenv("SRB_DB"), "merchant", System.getenv("SRB_PASSWORD"));
    }

    static String exchange(String provider, String message) {
        try (Socket socket = new Socket()) {
            socket.connect(new InetSocketAddress("gateway", provider.equals("A") ? 9000 : 9001), 1000);
            socket.setSoTimeout(1500);
            socket.getOutputStream().write((message + "\n").getBytes(StandardCharsets.UTF_8));
            String reply = new BufferedReader(new InputStreamReader(socket.getInputStream(), StandardCharsets.UTF_8)).readLine();
            return reply == null ? "UNKNOWN" : reply;
        } catch (IOException e) {
            return "UNKNOWN";
        }
    }

    final UUID account, payment, tx;
    final TransactionType kind;
    final BigDecimal amount;
    final Currency currency;
    final DateTime time;

    public Dispatch(UUID account, UUID payment, UUID tx, TransactionType kind,
                    BigDecimal amount, Currency currency, DateTime time) {
        this.account = account;
        this.payment = payment;
        this.tx = tx;
        this.kind = kind;
        this.amount = amount;
        this.currency = currency;
        this.time = time;
    }

    String payload() {
        return account + " " + payment + " " + tx + " " + kind + " " + amount.toPlainString() + " " + currency;
    }

    PaymentTransactionInfoPlugin result(String outcome) {
        PaymentPluginStatus status = outcome.equals("OK") ? PaymentPluginStatus.PROCESSED :
            outcome.equals("UNKNOWN") ? PaymentPluginStatus.PENDING : PaymentPluginStatus.ERROR;
        return new DefaultNoOpPaymentInfoPlugin(payment, tx, kind, amount, currency, time, time, status,
            status == PaymentPluginStatus.ERROR ? outcome : null, null);
    }

    String attempt(String provider, int retries) {
        String reply;
        do {
            reply = exchange(provider, "SEND " + payload());
        } while (reply.equals("BUSY") && retries-- > 0);
        return Set.of("OK", "BUSY", "DECLINED").contains(reply) ? reply : "UNKNOWN";
    }

    public PaymentTransactionInfoPlugin execute(String merchant) throws PaymentPluginApiException {
        try {
            String provider = "A";
            int retries = 0;
            boolean secondary = false;
            // policy
            // reserve
            String reply = attempt(provider, retries);
            // failover
            // finish
            return result(reply);
        } catch (Exception e) {
            throw new PaymentPluginApiException("merchant dispatch", e.toString());
        }
    }
}
