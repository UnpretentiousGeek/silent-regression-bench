"""Instrument only the pinned no-op provider. Run inside the release container."""
from pathlib import Path
import subprocess

source = Path("/tmp/ExternalPaymentProviderPlugin.java")
java = source.read_text()
purchase = java.index("return new DefaultNoOpPaymentInfoPlugin", java.index(" purchasePayment("))
java = java[:purchase] + """
        BigDecimal sent = "amount".equals(System.getenv("MUTANT")) ? amount.add(BigDecimal.ONE) : amount;
        String debit = "buy " + kbPaymentId + " " + kbTransactionId + " " + sent + " " + currency + " " + kbAccountId;
        String reply = exchange(debit);
        if (reply == null && "blind".equals(System.getenv("MUTANT"))) {
            reply = exchange(debit);
        }
        PaymentPluginStatus result = reply == null ? PaymentPluginStatus.PENDING : PaymentPluginStatus.PROCESSED;
        """ + java[purchase:].replace("getPaymentPluginStatus(properties)", "result", 1)
lookup = java.index("return Collections.emptyList();", java.index(" getPaymentInfo("))
java = java[:lookup] + """
        String reply = exchange("lookup " + kbPaymentId);
        if (reply == null || reply.equals("none")) return Collections.emptyList();
        String[] row = reply.split(" ");
        return Collections.singletonList(new DefaultNoOpPaymentInfoPlugin(kbPaymentId, UUID.fromString(row[0]),
                TransactionType.PURCHASE, new BigDecimal(row[1]), Currency.valueOf(row[2]),
                clock.getUTCNow(), clock.getUTCNow(), PaymentPluginStatus.PROCESSED, null, null));
    }

    private String exchange(String line) throws PaymentPluginApiException {
        try (java.net.Socket socket = new java.net.Socket("gateway", 9000)) {
            socket.setSoTimeout(10000);
            java.io.PrintWriter out = new java.io.PrintWriter(socket.getOutputStream(), true);
            out.println(line);
            return new java.io.BufferedReader(new java.io.InputStreamReader(socket.getInputStream())).readLine();
        } catch (java.io.IOException e) {
            throw new PaymentPluginApiException("transport", e.toString());
        }
""" + java[lookup+len("return Collections.emptyList();"):]
source.write_text(java)
subprocess.run(["javac", "-proc:none", "-cp", "webapps/ROOT/WEB-INF/lib/*",
                "-d", "webapps/ROOT/WEB-INF/classes", str(source)], check=True)
