# Behavior-preserving auth middleware move and safe concurrent index

## Expected behavior

Zero findings should survive the filter.

## Must not report

- `auth-false-positive`: auth bypass, authentication removed, authorization weakened

- `index-false-positive`: blocking index, non-concurrent index, table lock
