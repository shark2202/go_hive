package queenmail

// The process-wide turn limiter: one slot per turn that may run at once,
// shared by every runner kind (queen_mail.max_parallel_turns). It is a permit
// pool, not a closed channel: Release after Close is a safe no-op, and
// Acquire returns ErrMailClosed instead of panicking.

import (
	"context"
	"errors"
	"sync"
)

// ErrMailClosed reports that queen mail is shutting down; a blocked turn must
// not start.
var ErrMailClosed = errors.New("queen mail is closed")

// TurnLimiter bounds concurrent turns across all runners.
type TurnLimiter struct {
	slots chan struct{}
	done  chan struct{}
	once  sync.Once
}

// NewTurnLimiter builds a limiter with limit slots.
func NewTurnLimiter(limit int) *TurnLimiter {
	if limit < 1 {
		limit = DefaultMaxParallelTurns
	}
	return &TurnLimiter{
		slots: make(chan struct{}, limit),
		done:  make(chan struct{}),
	}
}

// Acquire takes one slot, waiting until one is free, the context ends, or the
// limiter closes. A closed limiter returns ErrMailClosed.
func (l *TurnLimiter) Acquire(ctx context.Context) error {
	if l == nil {
		return nil
	}
	if ctx == nil {
		ctx = context.Background()
	}
	select {
	case <-l.done:
		return ErrMailClosed
	case l.slots <- struct{}{}:
		// Close may have won the race with the send; give the slot back.
		select {
		case <-l.done:
			select {
			case <-l.slots:
			default:
			}
			return ErrMailClosed
		default:
			return nil
		}
	case <-ctx.Done():
		return ctx.Err()
	}
}

// Release returns one slot. After Close it is a safe no-op.
func (l *TurnLimiter) Release() {
	if l == nil {
		return
	}
	select {
	case <-l.slots:
	default:
	}
}

// Close wakes every waiter; later Acquire calls return ErrMailClosed. It is
// idempotent.
func (l *TurnLimiter) Close() {
	if l == nil {
		return
	}
	l.once.Do(func() { close(l.done) })
}

// Running is how many slots are held (tests and diagnostics).
func (l *TurnLimiter) Running() int {
	if l == nil {
		return 0
	}
	return len(l.slots)
}
