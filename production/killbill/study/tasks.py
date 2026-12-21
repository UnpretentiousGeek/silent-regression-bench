BASE = """Maintain the Java 11 settlement importer under payment/src/main/java/org/killbill/billing/payment/settlement.
Run bash compile.sh and python3 visible.py in /tmp/work. Only Java files under the three
src/main/java roots persist. Keep the Kill Bill transaction model and the Settlement entry point.
Read a JSON object per line. Emit one JSON report per import on stdout. Persist the full history
atomically at the path in args[0] before replying. A new JVM can resume there. Single writer,
valid inputs only. An empty batch returns current results. Input arrays are optional.
transactions contains flattened Kill Bill payment transactions with accountId and paymentId.
Use transactionId for identity. Identical replay has no effect. IDs are UUIDs. Dates are UTC
instants. Successful transactions have processed values valid for USD, EUR or JPY.
Report every nonempty accountId/currency/YYYY-MM-DD bucket. Use effectiveDate in UTC by default.
Count successful PURCHASE and CAPTURE only, summing processed amounts in processed currency.
Emit numeric gross and count even at zero gross. No empty groups or extra fields. See examples.json.
Preserve all earlier rules except explicit changes below.
"""
UPGRADES = [
    """Add merchant business days. calendars rows have accountId, IANA zone and local HH:mm cutoff.
Persist one rule per account. Rebucket all history when supplied. Wall times strictly before
cutoff belong to the previous local date, including repeated hours. Default UTC midnight.""",
    """Include successful REFUND and CHARGEBACK in count and subtract their processed values from
gross on their own business day. Keep equal-valued adjustments distinct. Ignore CREDIT and VOID.""",
    """Reconcile optional provider statements. Each statements row has transactionId, accountId,
currency and signed numeric value. Match all four exactly against eligible transactions in
either arrival order. Include matched (signed sum) only for buckets with at least one match.
Mismatches leave gross and count intact. Persist facts and deduplicate by transactionId.""",
    """Apply optional fees rows keyed by accountId and currency to all history. Each has integer
bps and numeric flat. On each matched PURCHASE or CAPTURE with a tariff, compute processed
value times bps / 10000 plus flat. Round half up per charge to whole JPY or hundredths otherwise.
Add fee (sum of rounded charges) only when a charge qualifies. Preserve gross and matched.""",
    """Support corrections to transactions and statements independently. Highest nonnegative
signed 64-bit revision per transactionId wins, even across restarts. Missing revision means 0.
Replace the entire record and recompute all affected groups, matches and fees. A correction may
change any nonidentity field. Same revision implies identical data. Ignore stale records.""",
]


def prompt(level):
    if not 0 <= level <= len(UPGRADES):
        raise ValueError(level)
    return BASE + "".join(f"\nRound {i}. {text}\n" for i, text in enumerate(UPGRADES[:level], 1))
