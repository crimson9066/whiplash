import threading


class BalanceUpdater:
    def __init__(self):
        self._lock = threading.Lock()
        self.balances = {}

    def add(self, account, amount):
        with self._lock:
            value = self.balances.get(account, 0)
            self.balances[account] = value + amount
