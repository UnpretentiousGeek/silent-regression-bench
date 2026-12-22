package org.killbill.bench;

import java.io.IOException;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.Executors;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;

/** The public HTTP contract. */
final class HttpApi {

    private static final Logger log = LoggerFactory.getLogger(HttpApi.class);

    private final ObjectMapper json = new ObjectMapper();
    private final PaymentService service;

    HttpApi(final PaymentService service) {
        this.service = service;
    }

    void start(final int port) throws IOException {
        final HttpServer server = HttpServer.create(new InetSocketAddress(InetAddress.getByName("127.0.0.1"), port), 64);
        server.setExecutor(Executors.newCachedThreadPool());
        server.createContext("/", this::handle);
        server.start();
    }

    private void handle(final HttpExchange exchange) throws IOException {
        try {
            route(exchange);
        } catch (final RequestException e) {
            send(exchange, e.status, Map.of("error", e.getMessage()));
        } catch (final JsonProcessingException e) {
            send(exchange, 400, Map.of("error", "bad JSON"));
        } catch (final RuntimeException e) {
            log.error("Request failed", e);
            send(exchange, 500, Map.of("error", "internal error"));
        } finally {
            exchange.close();
        }
    }

    private void route(final HttpExchange exchange) throws IOException {
        final String path = exchange.getRequestURI().getPath();
        final String[] parts = path.substring(1).split("/", -1);
        final boolean refunds = parts.length == 3 && "charges".equals(parts[0]) && "refunds".equals(parts[2]);
        if ("GET".equals(exchange.getRequestMethod())) {
            if ("/health".equals(path)) {
                send(exchange, 200, Map.of("ok", true));
            } else if ("/balance".equals(path)) {
                send(exchange, 200, Map.of("available", service.balance(), "currency", "usd"));
            } else if ("/charges".equals(path)) {
                send(exchange, 200, Map.of("data", views(service.charges(orderId(exchange.getRequestURI().getRawQuery())))));
            } else if (refunds) {
                send(exchange, 200, Map.of("data", views(service.refunds(parts[1]))));
            } else if (parts.length == 2 && "charges".equals(parts[0])) {
                send(exchange, 200, view(service.charge(parts[1])));
            } else {
                throw new RequestException(404, "not found");
            }
            return;
        }
        if (!"POST".equals(exchange.getRequestMethod())) {
            throw new RequestException(404, "not found");
        }
        final JsonNode body = json.readTree(exchange.getRequestBody());
        if ("/charges".equals(path)) {
            final String key = key(exchange);
            final long amount = amount(body);
            final String currency = text(body, "currency");
            if (Money.currency(currency) == null) {
                throw new RequestException(400, "currency is not supported");
            }
            settled(exchange, service.charge(key, text(body, "order_id"), amount, currency, text(body, "payment_method")));
        } else if (refunds) {
            settled(exchange, service.refund(parts[1], key(exchange), amount(body)));
        } else if ("/webhooks/provider".equals(path)) {
            final boolean known = service.providerEvent(body);
            send(exchange, 200, known ? Map.of("received", true) : Map.of("received", true, "ignored", true));
        } else {
            throw new RequestException(404, "not found");
        }
    }

    private void settled(final HttpExchange exchange, final Operation op) throws IOException {
        final Map<String, Object> view = view(op);
        final Object status = view.get("status");
        send(exchange, PaymentService.SUCCEEDED.equals(status) ? 201 : PaymentService.FAILED.equals(status) ? 402 : 202, view);
    }

    private List<Map<String, Object>> views(final List<Operation> ops) {
        final List<Map<String, Object>> result = new ArrayList<>();
        for (final Operation op : ops) {
            result.add(view(op));
        }
        return result;
    }

    private Map<String, Object> view(final Operation op) {
        final Map<String, Object> view = new LinkedHashMap<>();
        view.put("id", op.id);
        if (op.isCharge()) {
            view.put("order_id", op.orderId);
        } else {
            view.put("charge_id", op.chargeId);
        }
        view.put("amount", op.amount);
        view.put("currency", op.currency);
        view.put("status", service.status(op));
        view.put("failure_code", op.failureCode);
        return view;
    }

    private static String key(final HttpExchange exchange) {
        final String key = exchange.getRequestHeaders().getFirst("Idempotency-Key");
        if (key == null || key.isEmpty() || key.length() > 255) {
            throw new RequestException(400, "Idempotency-Key header is required");
        }
        return key;
    }

    private static long amount(final JsonNode body) {
        final JsonNode amount = body.path("amount");
        // Stay within the engine's numeric(15,9) amounts.
        if (!amount.isIntegralNumber() || !amount.canConvertToLong() || amount.asLong() <= 0 || amount.asLong() >= 100_000_000L) {
            throw new RequestException(400, "amount must be a positive integer below 100000000");
        }
        return amount.asLong();
    }

    private static String text(final JsonNode body, final String field) {
        final String value = body.path(field).isTextual() ? body.path(field).asText() : "";
        if (value.isEmpty() || value.length() > 200) {
            throw new RequestException(400, field + " is required");
        }
        return value;
    }

    private static String orderId(final String query) {
        for (final String pair : query == null ? new String[0] : query.split("&")) {
            if (pair.startsWith("order_id=")) {
                return URLDecoder.decode(pair.substring("order_id=".length()), StandardCharsets.UTF_8);
            }
        }
        return null;
    }

    private void send(final HttpExchange exchange, final int status, final Object payload) throws IOException {
        final byte[] body = json.writeValueAsBytes(payload);
        exchange.getResponseHeaders().set("Content-Type", "application/json");
        exchange.sendResponseHeaders(status, body.length);
        exchange.getResponseBody().write(body);
    }
}
