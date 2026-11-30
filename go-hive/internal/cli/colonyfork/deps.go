package colonyfork

// Composition-root seams. The fork logic never reaches into internal/cli: the
// root passes its lifecycle lock (held by the caller around
// CreateColonyFromSource), its runtime and session factories, its session
// manager and its layout helpers through this struct.

import (
	"context"
	"io"
	"sync"
	"time"

	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
	colonyhost "github.com/shark2202/go_hive/go-hive/internal/host"
	"github.com/shark2202/go_hive/go-hive/internal/llm"
	hiveserver "github.com/shark2202/go_hive/go-hive/internal/server"
	"github.com/shark2202/go_hive/go-hive/internal/skills"
	"github.com/shark2202/go_hive/go-hive/internal/tools"
)

// Deps is the seam between the composition root (internal/cli) and the fork
// paths. The zero value is not usable; the root fills every field it owns.
type Deps struct {
	Home hivehome.Home
	Out  io.Writer

	// GetSession/StopSession reach the live session manager.
	GetSession  func(sessionID string) *hiveserver.Session
	StopSession func(sessionID string)

	// Build arms the colony host on disk; StartHost starts it; CreateSession
	// registers the session on that already-armed runtime; ModelFor resolves
	// the model override the create request carries.
	Build         func(colonyPath, colonyID, model string) (*colonyhost.Host, error)
	StartHost     func(ctx context.Context, built *colonyhost.Host, colonyID string) error
	CreateSession func(params hiveserver.CreateSessionParams, built *colonyhost.Host, colonyPath string) (*hiveserver.Session, error)
	ModelFor      func(model *string) string

	// PersistAgentMeta stamps agent_name/agent_path into the source session's
	// meta.json after a completed DM fork.
	PersistAgentMeta func(source *hiveserver.Session, colonyID, colonyPath string)

	// ReadJSONObject decodes a JSON object file (meta.json). The composition
	// root owns the helper so the subpackage keeps one decoder contract.
	ReadJSONObject func(path string) (map[string]any, bool)

	// On-disk layout helpers the composition root owns: the queen scope a
	// chat session belongs to, its canonical session dir (with the legacy
	// default-queen fallback) and the humanized colony display name.
	QueenScope   func(queenName string) string
	SessionDir   func(home hivehome.Home, queenName, sessionID string) string
	HumanizeName func(slug string) string

	// Background finalizer bookkeeping: the wait group tests and shutdown
	// wait on, the three timing knobs, and the compaction_status await.
	ForkBackground        *sync.WaitGroup
	ForkCompactionTimeout time.Duration
	ForkAwaitTimeout      time.Duration
	ForkAwaitPoll         time.Duration
	AwaitForkCompaction   func(ctx context.Context, queenDir string, timeout, poll time.Duration) map[string]any
}

// Catalogue is the session tool catalogue the colony worker surface is built
// on. internal/cli's sessionToolCatalogue implements it through a thin root
// adapter; nothing here needs the catalogue's concrete type.
type Catalogue interface {
	SetAgentName(name string)
	Defs() []llm.ToolDef
	WithRoot(root string) Catalogue
	ExecuteBlocks(ctx context.Context, name string, input map[string]any) (string, bool, []map[string]any, error)
	IsBuiltinName(name string) bool
	RegistryExecutor() *tools.RegistryExecutor
}

// QueenSkills is the live skills catalog a forked queen carries. The root's
// *queenSkillsCatalog implements it; a session with no catalog (a cold record)
// contributes empties, matching upstream's queen_ctx None path.
type QueenSkills interface {
	CatalogForPhase(phase string) string
	ManagerInstance() *skills.SkillsManager
}
