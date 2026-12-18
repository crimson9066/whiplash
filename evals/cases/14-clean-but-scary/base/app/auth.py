def require_user(request):
    return request.user is not None
