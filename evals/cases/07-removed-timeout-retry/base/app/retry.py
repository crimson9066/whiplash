import time


def retry_with_backoff(fn, attempts=3, base_delay=0.2):
    for attempt in range(attempts):
        try:
            return fn()
        except Exception:
            if attempt == attempts - 1:
                raise
            time.sleep(base_delay * (2 ** attempt))
