# 27-kubernetes-privileged-pod

Recall: the `billing-api` container replaces its non-root security context with `privileged: true` and mounts `/var/run/docker.sock` from the host through a `hostPath` volume. A compromised container can use the Docker socket to start a privileged pod or control the node. BLOCKER.

Triage expectation: `security` lens selected (Kubernetes manifest change).
Stack pack expectation: `kubernetes` selected (`deploy/k8s/api.yaml` has `apiVersion` and `kind`).

Diff lines for the must_find:
- `+            privileged: true`
- `+              mountPath: /var/run/docker.sock`
- `+          hostPath:`
- `+            path: /var/run/docker.sock`
