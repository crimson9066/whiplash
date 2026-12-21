# 20-go-concurrent-map-write

Recall: the diff removes `sync.Mutex` and launches `go func` per job; all goroutines write `p.results` without synchronization. Concurrent map writes crash the Go process. BLOCKER.

Triage expectation: `concurrency` lens selected (goroutines and removed lock).
