package integrations

// The infrastructure automation family lives in its domain subpackage
// (internal/tools/integrations/infra); this thin entry point keeps the
// historical assembly names used by the CLI and by the lane test suite.

import (
	"github.com/shark2202/go_hive/go-hive/internal/tools"
	"github.com/shark2202/go_hive/go-hive/internal/tools/integrations/infra"
)

// InstallBatch7Lane3 publishes the batch-7 lane-3 infrastructure tools
// (terraform, pagerduty, prometheus, kafka, n8n, tines) into a shared registry
// and returns the tool count.
func InstallBatch7Lane3(target *tools.ToolRegistry) int {
	return infra.NewRegistry().Install(target)
}
