@limiter.limit("5/minute")
def sign_in(credentials):
    return authenticate(credentials)
