package org.killbill.bench;

import java.lang.reflect.InvocationHandler;
import java.lang.reflect.Proxy;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import org.killbill.billing.ObjectType;
import org.killbill.billing.callcontext.InternalTenantContext;
import org.killbill.billing.payment.dao.PaymentDao;
import org.killbill.billing.payment.dao.PaymentTransactionModelDao;
import org.killbill.billing.payment.plugin.api.PaymentPluginApi;
import org.killbill.billing.payment.plugin.api.PaymentPluginStatus;
import org.killbill.billing.payment.plugin.api.PaymentTransactionInfoPlugin;
import org.killbill.billing.payment.provider.DefaultNoOpPaymentInfoPlugin;
import org.killbill.billing.util.callcontext.InternalCallContextFactory;
import org.killbill.billing.util.callcontext.TenantContext;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;

/**
 * Payment plugin for the provider's HTTP API. An engine transaction carries its operation id as external key.
 */
final class GatewayPlugin {

    static final String NAME = "http-gateway";

    private static final Logger log = LoggerFactory.getLogger(GatewayPlugin.class);

    private final ObjectMapper json = new ObjectMapper();
    private final HttpClient http = HttpClient.newBuilder().version(HttpClient.Version.HTTP_1_1).build();
    private final String url;
    private final Duration timeout;
    private final OperationStore store;
    private final PaymentDao paymentDao;
    private final InternalCallContextFactory contexts;

    GatewayPlugin(final String url, final Duration timeout, final OperationStore store,
                  final PaymentDao paymentDao, final InternalCallContextFactory contexts) {
        this.url = url;
        this.timeout = timeout;
        this.store = store;
        this.paymentDao = paymentDao;
        this.contexts = contexts;
    }

    /** Exposes the supported subset of the plugin API. */
    PaymentPluginApi api() {
        final InvocationHandler handler = (proxy, method, args) -> {
            switch (method.getName()) {
                case "purchasePayment":
                case "refundPayment":
                    return execute((UUID) args[1], (UUID) args[2], (TenantContext) args[7]);
                case "getPaymentInfo":
                    return paymentInfo((UUID) args[1], (TenantContext) args[3]);
                case "addPaymentMethod":
                case "setDefaultPaymentMethod":
                case "deletePaymentMethod":
                    return null;
                case "hashCode":
                    return System.identityHashCode(proxy);
                case "equals":
                    return proxy == args[0];
                case "toString":
                    return NAME;
                default:
                    throw new UnsupportedOperationException(method.getName());
            }
        };
        return (PaymentPluginApi) Proxy.newProxyInstance(PaymentPluginApi.class.getClassLoader(),
                                                         new Class<?>[]{PaymentPluginApi.class}, handler);
    }

    private PaymentTransactionInfoPlugin execute(final UUID paymentId, final UUID transactionId, final TenantContext context) {
        final PaymentTransactionModelDao transaction = paymentDao.getPaymentTransaction(transactionId, internal(paymentId, context));
        return resolve(transaction);
    }

    /** Called by the engine's janitor to find out what happened to a transaction. */
    private List<PaymentTransactionInfoPlugin> paymentInfo(final UUID paymentId, final TenantContext context) {
        final List<PaymentTransactionInfoPlugin> result = new ArrayList<>();
        for (final PaymentTransactionModelDao transaction : paymentDao.getTransactionsForPayment(paymentId, internal(paymentId, context))) {
            result.add(resolve(transaction));
        }
        return result;
    }

    private InternalTenantContext internal(final UUID paymentId, final TenantContext context) {
        return contexts.createInternalTenantContext(paymentId, ObjectType.PAYMENT, context);
    }

    /** Reports the recorded outcome, or asks the provider again with the same key. */
    private PaymentTransactionInfoPlugin resolve(final PaymentTransactionModelDao transaction) {
        Operation op = store.byId(transaction.getTransactionExternalKey());
        if (op.gatewayStatus == null) {
            submit(op);
            op = store.byId(op.id);
        }
        final PaymentPluginStatus status;
        if (op.gatewayStatus == null) {
            // The provider may have moved the money. UNDEFINED keeps the transaction open for the janitor.
            status = PaymentPluginStatus.UNDEFINED;
        } else {
            status = "succeeded".equals(op.gatewayStatus) ? PaymentPluginStatus.PROCESSED : PaymentPluginStatus.ERROR;
        }
        return new DefaultNoOpPaymentInfoPlugin(transaction.getPaymentId(), transaction.getId(), transaction.getTransactionType(),
                                                Money.toEngine(op.amount), Money.currency(op.currency),
                                                transaction.getEffectiveDate(), transaction.getCreatedDate(),
                                                status, op.failureCode, op.failureCode);
    }

    private void submit(final Operation op) {
        final Map<String, Object> body;
        if (op.isCharge()) {
            body = Map.of("amount", op.amount, "currency", op.currency, "payment_method", op.paymentMethod, "reference", op.orderId);
        } else {
            body = Map.of("charge", store.byId(op.chargeId).gatewayId, "amount", op.amount, "reference", op.id);
        }
        try {
            final HttpRequest request = HttpRequest.newBuilder(URI.create(url + (op.isCharge() ? "/v1/charges" : "/v1/refunds")))
                                                   .timeout(timeout)
                                                   .header("Content-Type", "application/json")
                                                   .header("Idempotency-Key", "svc-" + op.id)
                                                   .POST(HttpRequest.BodyPublishers.ofByteArray(json.writeValueAsBytes(body)))
                                                   .build();
            final HttpResponse<byte[]> response = http.send(request, HttpResponse.BodyHandlers.ofByteArray());
            if (response.statusCode() >= 500) {
                log.warn("Gateway answered {} for {}", response.statusCode(), op.id);
                return;
            }
            if (response.statusCode() >= 400) {
                store.recordOutcome(op.id, "failed", null, "gateway_rejected");
                return;
            }
            record(op, json.readTree(response.body()));
        } catch (final InterruptedException e) {
            Thread.currentThread().interrupt();
        } catch (final java.io.IOException e) {
            log.warn("No answer from the gateway for {}: {}", op.id, e.toString());
        }
    }

    /** Also used for provider events. */
    void record(final Operation op, final JsonNode outcome) {
        final String status = outcome.path("status").asText();
        if ("succeeded".equals(status) || "failed".equals(status)) {
            store.recordOutcome(op.id, status, outcome.path("id").asText(null), outcome.path("failure_code").asText(null));
        }
    }
}
