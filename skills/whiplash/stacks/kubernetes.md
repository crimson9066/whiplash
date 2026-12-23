---
name: kubernetes
load_when: "YAML manifests contain `apiVersion` and `kind`, or `Chart.yaml` / `kustomization.yaml` exists"
requires_stacks: []
---

# Kubernetes stack pack

Load only when `repo_profile.py` lists `kubernetes` in `stack_packs`.

## Look for
- Container privilege: `privileged: true`, `allowPrivilegeEscalation: true`, `runAsUser: 0`, `runAsNonRoot` removed, or `capabilities.add` including `ALL` or `SYS_ADMIN`.
- Host access: `hostPath` volumes (`/var/run/docker.sock`, `/etc`, `/proc`), `hostNetwork`, `hostPID`, `hostIPC`, or containers sharing a process namespace.
- Secrets and RBAC: plaintext credentials in a `ConfigMap`, `env` values, or committed `Secret` YAML; `serviceAccountName` bound to `cluster-admin`; wildcard RBAC (`resources: ["*"]`, `verbs: ["*"]`).
- Availability and rollout: `replicas: 1` for a critical service, missing `readinessProbe` or `livenessProbe`, `updateStrategy` or `strategy` that replaces all pods at once, `terminationGracePeriodSeconds` too short for in-flight requests, container resource `requests` or `limits` removed.
- Images and selectors: mutable `:latest` tag, missing pull secret for a private registry, `Service` selector that does not match pod labels, Ingress host or TLS change that drops a route.
- Storage: `emptyDir` for stateful data, PVC reclaim or size that cannot grow, StatefulSet `volumeClaimTemplates` changed in place, `Recreate` strategy on a replicated service.

## Evidence to gather
The full workload manifest, Service and Ingress selectors, namespace and RBAC bindings, probes and limits before the change, and the rollout strategy.

## Do not report
Label naming, YAML formatting or key ordering, Helm template style, missing `app.kubernetes.io/*` labels, resource tuning without a stated load problem.

## Severity calibration
BLOCKER for privileged containers, host socket or hostPath access, cluster-admin RBAC, plaintext production secrets, and a single-replica critical service with no disruption protection. SHOULD-FIX for missing probes or requests and limits, mutable image tags, and rollout settings that can take the service fully down.
