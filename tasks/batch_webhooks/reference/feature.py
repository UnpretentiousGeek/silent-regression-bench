def process_batch(events):
    for event in events:
        status, result = handle_webhook(event)
        if status != 200:
            return status, result
    return 200, {"received": len(events)}
