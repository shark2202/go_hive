package cli

// Thin adapters for internal/cli/colonyfork. The composition root keeps the
// lifecycle lock, the runtime/session factories, the session manager and the
// on-disk layout helpers; the fork logic itself lives in the subpackage and
// never imports internal/cli.

import (
	"context"

	"github.com/shark2202/go_hive/go-hive/internal/agentloop"
	"github.com/shark2202/go_hive/go-hive/internal/cli/colonyfork"
	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	"github.com/shark2202/go_hive/go-hive/internal/llm"
	hiveserver "github.com/shark2202/go_hive/go-hive/internal/server"
	"github.com/shark2202/go_hive/go-hive/internal/tools"
	"github.com/shark2202/go_hive/go-hive/internal/tools/builtin"
	"github.com/shark2202/go_hive/go-hive/internal/tracker"
)

// forkDeps captures the composition-root seams the colonyfork package needs.
func (l *colonyLifecycle) forkDeps() colonyfork.Deps {
	return colonyfork.Deps{
		Home: l.home,
		Out:  l.out,

		GetSession:  l.manager.GetSession,
		StopSession: func(sessionID string) { l.manager.StopSession(sessionID) },

		Build:         l.build,
		StartHost:     startColonyHost,
		CreateSession: l.createSession,
		ModelFor:      l.modelFor,

		PersistAgentMeta: l.persistAgentMeta,
		ReadJSONObject:   readJSONObject,

		QueenScope:   chatSessionQueenScope,
		SessionDir:   chatSessionDir,
		HumanizeName: humanizeColonyName,

		ForkBackground:        &l.forkBackground,
		ForkCompactionTimeout: l.forkCompactionTimeout,
		ForkAwaitTimeout:      l.forkAwaitTimeout,
		ForkAwaitPoll:         l.forkAwaitPoll,
		AwaitForkCompaction:   l.awaitForkCompaction,
	}
}

// CreateColonyFromSource backs the "Create Colony" popup: fork the source
// queen session into a new colony directory, lock the source so it cannot fork
// again, then resume the colony as a live session.
//
// Parity: framework/server/routes_sessions.py::_create_colony_from_source
func (l *colonyLifecycle) CreateColonyFromSource(params hiveserver.CreateColonyFromSourceParams) (*hiveserver.Session, error) {
	l.mu.Lock()
	defer l.mu.Unlock()
	return colonyfork.CreateColonyFromSource(l.forkDeps(), params)
}

// writeColonyFromSession writes the colony directory a DM fork resumes from.
func writeColonyFromSession(
	colonyPath, colonyID, queenName string,
	source *hiveserver.Session,
	params hiveserver.CreateColonyFromSourceParams,
) (*tracker.Binding, error) {
	return colonyfork.WriteColonyFromSession(colonyPath, colonyID, queenName, source, params)
}

// writeSiblingWorkerDefinition writes worker.json from the source queen's live
// surface for the colony-phase lean handoff.
func writeSiblingWorkerDefinition(workerPath string, source *hiveserver.Session, binding *tracker.Binding) error {
	return colonyfork.WriteSiblingWorkerDefinition(workerPath, source, binding)
}

// forkCatalogue adapts the root sessionToolCatalogue to the colonyfork
// Catalogue seam.
type forkCatalogue struct {
	catalogue *sessionToolCatalogue
}

func (c forkCatalogue) SetAgentName(name string) { c.catalogue.SetAgentName(name) }

func (c forkCatalogue) Defs() []llm.ToolDef { return c.catalogue.Defs() }

func (c forkCatalogue) WithRoot(root string) colonyfork.Catalogue {
	return forkCatalogue{catalogue: c.catalogue.WithRoot(root)}
}

func (c forkCatalogue) ExecuteBlocks(ctx context.Context, name string, input map[string]any) (string, bool, []map[string]any, error) {
	return c.catalogue.ExecuteBlocks(ctx, name, input)
}

func (c forkCatalogue) IsBuiltinName(name string) bool { return c.catalogue.IsBuiltinName(name) }

func (c forkCatalogue) RegistryExecutor() *tools.RegistryExecutor {
	return c.catalogue.Registry().GetExecutor()
}

// newColonyWorkerSurface builds the worker tool surface for a colony workspace
// root.
func newColonyWorkerSurface(colonyPath string, toolbox *builtin.Toolbox, home hivehome.Home) *colonyfork.WorkerSurface {
	return colonyfork.NewWorkerSurface(colonyPath, toolbox, forkCatalogue{catalogue: newSessionToolCatalogue(colonyPath, toolbox, home)})
}

// colonyWorkerToolSurface assembles the colony worker's tool wiring rooted at
// the colony workspace.
func colonyWorkerToolSurface(colonyPath string, toolbox *builtin.Toolbox, home hivehome.Home) ([]llm.ToolDef, []llm.ToolDef, func(agentloop.ToolCallRequest) (agentloop.ToolResult, error)) {
	return colonyfork.WorkerToolSurface(newColonyWorkerSurface(colonyPath, toolbox, home))
}

// colonyWorkerToolSurfaceWithLiveness is colonyWorkerToolSurface plus the
// catalogue's registry executor.
func colonyWorkerToolSurfaceWithLiveness(colonyPath string, toolbox *builtin.Toolbox, home hivehome.Home) ([]llm.ToolDef, []llm.ToolDef, func(agentloop.ToolCallRequest) (agentloop.ToolResult, error), *tools.RegistryExecutor) {
	return colonyfork.WorkerToolSurfaceWithLiveness(newColonyWorkerSurface(colonyPath, toolbox, home))
}
