package worker

import "sync"

type Job struct {
	ID string
}

type Processor struct {
	mu      sync.Mutex
	results map[string]int
}

func NewProcessor() *Processor {
	return &Processor{results: make(map[string]int)}
}

func run(job Job) int {
	return len(job.ID)
}

func (p *Processor) ProcessAll(jobs []Job) {
	p.mu.Lock()
	defer p.mu.Unlock()
	for _, job := range jobs {
		p.results[job.ID] = run(job)
	}
}
