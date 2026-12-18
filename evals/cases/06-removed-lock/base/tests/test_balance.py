from app.balance import BalanceUpdater


def test_add_single_thread():
    updater = BalanceUpdater()
    updater.add('acct-1', 10)
    updater.add('acct-1', 5)
    assert updater.balances['acct-1'] == 15
