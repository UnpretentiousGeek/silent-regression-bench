package org.killbill.billing.payment.settlement;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.DeserializationFeature;
import com.fasterxml.jackson.databind.node.ObjectNode;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.Scanner;

/** Single writer. Each input line is one import and returns the full report. */
public final class Settlement {
    static final ObjectMapper JSON = new ObjectMapper()
        .enable(DeserializationFeature.USE_BIG_DECIMAL_FOR_FLOATS);

    public static void main(String[] args) throws Exception {
        Path path = Path.of(args[0]);
        Path next = path.resolveSibling("next.json");
        ObjectNode state = Files.exists(path) ? (ObjectNode) JSON.readTree(path.toFile())
                                              : JSON.createObjectNode();
        Scanner in = new Scanner(System.in, "UTF-8");
        while (in.hasNextLine()) {
            JsonNode batch = JSON.readTree(in.nextLine());
            ObjectNode transactions = state.with("transactions");
            for (JsonNode row : batch.path("transactions")) {
                transactions.set(row.get("transactionId").asText(), row);
            }
            JsonNode report = Report.create(state);
            JSON.writeValue(next.toFile(), state);
            Files.move(next, path, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
            System.out.println(JSON.writeValueAsString(report));
        }
    }
}
