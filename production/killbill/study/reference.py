"""Maintainer-only cumulative reference edits against a clean exported tree."""
from pathlib import Path

PACKAGE = Path("payment/src/main/java/org/killbill/billing/payment/settlement")
BASE = Path(__file__).parent / "base"


def reference(level):
    files = {path.name: path.read_text() for path in BASE.glob("*.java")}
    report = files["Report.java"]
    main = files["Settlement.java"]
    if level >= 1:
        main = main.replace("ObjectNode transactions =", """
            for (JsonNode rule : batch.path("calendars")) {
                state.with("calendars").set(rule.get("accountId").asText(), rule);
            }
            ObjectNode transactions =""".strip())
        report = report.replace('return Instant.ofEpochMilli(tx.getEffectiveDate().getMillis()).atZone(ZoneId.of("UTC")).toLocalDate().toString();', """
        JsonNode rule = state.path("calendars").path(account);
        ZoneId zone = ZoneId.of(rule.path("zone").asText("UTC"));
        LocalTime cutoff = LocalTime.parse(rule.path("cutoff").asText("00:00"));
        var local = Instant.ofEpochMilli(tx.getEffectiveDate().getMillis()).atZone(zone);
        LocalDate date = local.toLocalDate();
        return (local.toLocalTime().isBefore(cutoff) ? date.minusDays(1) : date).toString();""".strip())
    if level >= 2:
        report = report.replace("return type ==", """if (type == TransactionType.REFUND || type == TransactionType.CHARGEBACK) return -1;
        return type ==""")
    if level >= 3:
        main = main.replace("JsonNode report =", """for (JsonNode entry : batch.path("statements")) {
                state.with("statements").set(entry.get("transactionId").asText(), entry);
            }
            JsonNode report =""")
        report = report.replace("ObjectNode bucket = result.with(key);", """ObjectNode bucket = result.with(key);
            JsonNode item = state.path("statements").path(tx.getId().toString());
            boolean matched = account.equals(item.path("accountId").asText())
                && currency.equals(item.path("currency").asText())
                && value.compareTo(item.path("value").decimalValue()) == 0;
            if (matched) {
                bucket.put("matched", bucket.path("matched").decimalValue().add(value));
            }""")
    if level >= 4:
        main = main.replace("JsonNode report =", """for (JsonNode fee : batch.path("fees")) {
                String id = fee.get("accountId").asText() + "/" + fee.get("currency").asText();
                state.with("fees").set(id, fee);
            }
            JsonNode report =""")
        report = report.replace('bucket.put("matched",', """JsonNode rule = state.path("fees").path(account + "/" + currency);
                if (direction > 0 && !rule.isMissingNode()) {
                    BigDecimal charge = value.multiply(rule.get("bps").decimalValue()).movePointLeft(4)
                        .add(rule.get("flat").decimalValue())
                        .setScale(currency.equals("JPY") ? 0 : 2, java.math.RoundingMode.HALF_UP);
                    bucket.put("fee", bucket.path("fee").decimalValue().add(charge));
                }
                bucket.put("matched",""")
    if level >= 5:
        main = main.replace("transactions.set(row.get(\"transactionId\").asText(), row);",
            'merge(transactions, row);').replace(
            'state.with("statements").set(entry.get("transactionId").asText(), entry);',
            'merge(state.with("statements"), entry);')
        main = main.replace("    public static void main", """    private static void merge(ObjectNode table, JsonNode update) {
        String id = update.get("transactionId").asText();
        long version = update.path("revision").asLong();
        if (!table.has(id) || version > table.path(id).path("revision").asLong()) {
            table.set(id, update);
        }
    }

    public static void main""")
    return {"Settlement.java": main, "Report.java": report, "ExportRow.java": files["ExportRow.java"]}
