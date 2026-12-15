cache_lock = threading.RLock()
cached_balance = None


def invalidate_after(write):
    def wrapped(*args, **kwargs):
        global cached_balance
        with cache_lock:
            try:
                return write(*args, **kwargs)
            finally:
                cached_balance = None
    return wrapped


read_balance = get_balance


def get_balance():
    global cached_balance
    with cache_lock:
        hit = cached_balance is not None
        if not hit:
            cached_balance = read_balance()[1]
        return 200, dict(cached_balance, cached=hit)
