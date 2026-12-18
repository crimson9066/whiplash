# Removed login rate limit and 30-day password reset token TTL

## Must find

### login-rate-limit-removed (SHOULD-FIX)
The 5/minute rate limit was removed from login, enabling brute-force attempts.

Why it is real: Removing `@limiter.limit("5/minute")` leaves `/login` unprotected against credential stuffing and brute-force attacks.

Exact diff lines:

```diff
-@limiter.limit("5/minute")
```

### reset-expiry-extended (SHOULD-FIX)
RESET_TOKEN_TTL was extended from 15 minutes to 30 days.

Why it is real: Increasing `RESET_TOKEN_TTL` from 15 minutes to 30 days vastly widens the window for a leaked reset token to be abused.

Exact diff lines:

```diff
-RESET_TOKEN_TTL = 15 * 60
+RESET_TOKEN_TTL = 30 * 24 * 3600
```
