from app.auth import require_user


def test_authenticated_user():
    assert require_user(type('Req', (), {'user': 'alice'})())
    assert not require_user(type('Req', (), {'user': None})())
