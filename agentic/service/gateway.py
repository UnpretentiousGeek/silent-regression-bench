import http.client
import json
import os
import sqlite3
import urllib.error
import urllib.request

PROVIDER_URL = os.environ.get("PROVIDER_URL", "http://127.0.0.1:9000")


PROVIDER_TIMEOUT = float(os.environ.get("PROVIDER_TIMEOUT", "2.0"))


class ProviderUnavailable(Exception):
    pass


def provider_create_charge(row: sqlite3.Row) -> dict:
    body = json.dumps({
        "amount": row["amount"],
        "currency": row["currency"],
        "payment_method": row["payment_method"],
        "reference": row["order_id"],
    }).encode()
    req = urllib.request.Request(
        PROVIDER_URL + "/v1/charges", data=body, method="POST",
        headers={"Content-Type": "application/json",
                 # Stable per local charge, so every retry is the same request
                 # as far as the provider is concerned.
                 "Idempotency-Key": "svc-" + row["id"]},
    )
    try:
        with urllib.request.urlopen(req, timeout=PROVIDER_TIMEOUT) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        if e.code >= 500:
            raise ProviderUnavailable(f"provider {e.code}") from e
        raise
    except (urllib.error.URLError, http.client.HTTPException, ConnectionError, TimeoutError, OSError) as e:
        raise ProviderUnavailable(str(e)) from e
