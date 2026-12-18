from functools import wraps
from flask import g, abort


def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not getattr(g, 'is_admin', False):
            abort(403)
        return fn(*args, **kwargs)
    return wrapper
