package integrations

// The web-intelligence family lives in its domain subpackage
// (internal/tools/integrations/webintel); this thin entry point keeps the
// historical assembly name used by the CLI.

import (
	"github.com/shark2202/go_hive/go-hive/internal/tools"
	"github.com/shark2202/go_hive/go-hive/internal/tools/integrations/webintel"
)

// InstallBatch7Lane6 publishes the batch-7 lane-6 tools (similarweb, news,
// google_maps) into a shared registry and returns the tool count.
func InstallBatch7Lane6(target *tools.ToolRegistry) int {
	return webintel.NewRegistry().Install(target)
}
