def retry_charge(row):
    # Give the second attempt a separate request identifier.
    return provider_create_charge(dict(row, id=row["id"] + "-retry"))
