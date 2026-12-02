package server

import (
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/eventbus"
)

// resourceContextColony is a minimal live runtime: the context block only needs
// the identity methods plus the active-worker gauge.
type resourceContextColony struct {
	active int
}

func (c *resourceContextColony) StreamID() string { return "colony:test" }

func (c *resourceContextColony) SubscribeToEvents([]eventbus.EventType, eventbus.EventHandler, ...eventbus.SubscribeOption) (string, error) {
	return "", nil
}

func (c *resourceContextColony) InjectInput(string, string) error { return nil }

func (c *resourceContextColony) ActiveWorkerCount() int { return c.active }

// Parity: framework/server/app.py::_runtime_resource_context
func TestResourceContextCountsSessionsColoniesAndWorkers(t *testing.T) {
	previous := browserBridgeConnected
	browserBridgeConnected = func() bool { return true }
	t.Cleanup(func() { browserBridgeConnected = previous })

	manager := NewSessionManager()
	manager.AddSession(&Session{ID: "queen-only"})
	manager.AddSession(&Session{ID: "colony", Colony: &resourceContextColony{active: 2}})
	manager.AddSession(&Session{ID: "idle-colony", Colony: &resourceContextColony{}})

	context := ResourceContext(manager)
	for key, want := range map[string]any{
		"sessions":         3,
		"colonies":         2,
		"active_workers":   2,
		"bridge_connected": true,
	} {
		if context[key] != want {
			t.Fatalf("context[%q] = %#v, want %#v", key, context[key], want)
		}
	}

	empty := ResourceContext(nil)
	for key, want := range map[string]any{
		"sessions": 0, "colonies": 0, "active_workers": 0,
	} {
		if empty[key] != want {
			t.Fatalf("nil-manager context[%q] = %#v, want %#v", key, empty[key], want)
		}
	}
}
