queued = set()


def enqueue(charge_id):
    queued.add(charge_id)


def runnable(row):
    return not row["deferred"] or row["id"] in queued
