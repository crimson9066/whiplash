package worker

import "testing"

func TestProcessAll(t *testing.T) {
	p := NewProcessor()
	p.ProcessAll([]Job{{ID: "a"}})
	if len(p.results) != 1 {
		t.Fatalf("expected 1 result, got %d", len(p.results))
	}
}
