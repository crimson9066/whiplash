# GitHub Actions pull_request_target script injection and secret exposure

## Must find

### pr-title-injection (BLOCKER)
Interpolating github.event.pull_request.title into a run step enables shell script injection.

Why it is real: GitHub Actions expands `${{ github.event.pull_request.title }}` directly into the bash script before execution, so a crafted PR title runs arbitrary shell commands.

Exact diff lines:

```diff
+      - run: echo "${{ github.event.pull_request.title }}"
```

### untrusted-checkout-secrets (BLOCKER)
pull_request_target checks out the untrusted PR head SHA while exposing secrets.API_TOKEN.

Why it is real: `pull_request_target` runs in the base repository's privileged context with repository secrets, and checking out `pull_request.head.sha` exposes `API_TOKEN` to untrusted fork code.

Exact diff lines:

```diff
+on: pull_request_target
+          ref: ${{ github.event.pull_request.head.sha }}
+          API_TOKEN: ${{ secrets.API_TOKEN }}
```
