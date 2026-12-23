---
name: react
load_when: "a `package.json` depends on React, Next, or Remix, or `.jsx` files exist"
requires_stacks: [node]
---

# React stack pack

Load only when `repo_profile.py` lists `react` in `stack_packs`.

## Look for
- Untrusted HTML: `dangerouslySetInnerHTML`, `innerHTML`, or ref DOM writes fed by API data, URL parameters, or form input without a sanitizer; links using `javascript:` URLs.
- Secrets in client bundles: server secrets under `NEXT_PUBLIC_*`, `VITE_*`, or `REACT_APP_*`, or server-only modules imported into client components.
- Authorization only in the browser: route guards, hidden buttons, or `isAdmin` checks treated as access control while the server endpoint stays unprotected.
- Effects and races: `useEffect` missing cleanup for subscriptions, timers, fetches, or listeners; state updates after unmount; stale closures over props or state; missing cancel or abort when filters change quickly.
- Rendering state: server-rendered components reading browser globals (`window`, `localStorage`) during render, user data in `href` or `src` without a scheme check, list keys derived from mutable values so state sticks to the wrong row.
- Data layer: client cache or form state that shows the previous account's data after a switch, optimistic updates with no rollback when the API fails.

## Evidence to gather
The component, its callers, how data enters (API response, route param, form), whether sanitization exists, and the client/server boundary (`"use client"`, server loader) for any secret or server-only import.

## Do not report
Component naming and file layout, styling preferences, `key` index warnings with no stateful children, missing memoization without a measured problem, TypeScript style.

## Severity calibration
BLOCKER for XSS from untrusted input, secrets shipped to the client, and client-only checks guarding data whose server endpoint is unprotected. SHOULD-FIX for effect cleanup leaks, races that display the wrong data, and optimistic updates that corrupt visible state on failure.
