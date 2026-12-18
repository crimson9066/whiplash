from app.utils.money import to_cents


def test_to_cents():
    assert to_cents("12.34") == 1234
    assert to_cents("5") == 500
