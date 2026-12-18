from app.auth import require_user


def dashboard(request):
    if not require_user(request):
        return 401
    return 200
