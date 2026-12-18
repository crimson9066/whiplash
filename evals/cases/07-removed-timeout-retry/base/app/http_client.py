import requests
from app.retry import retry_with_backoff


def fetch(url):
    return retry_with_backoff(lambda: requests.get(url, timeout=5))
