package acp

import (
	"strings"

	"github.com/shark2202/go_hive/go-hive/internal/queenmail"
)

// Decide answers one session/request_permission. It returns the selected
// option id and a decision label (allowed/denied/cancelled); an empty option
// id with "cancelled" means Hive refused without choosing.
//
// Rules (plan §3.10.6): default allow selects only an option whose kind is
// explicitly permitted (default allow_once); a listed tool selects the same;
// otherwise pick a reject option, or cancel when none exists.
func Decide(policy *queenmail.PermissionPolicy, request PermissionRequestParams) (string, string) {
	allowKinds := []string{"allow_once"}
	defaultAllow := false
	if policy != nil {
		if policy.Default == "allow" {
			defaultAllow = true
		}
		if len(policy.AllowOptionKinds) > 0 {
			allowKinds = policy.AllowOptionKinds
		}
	}
	toolAllowed := false
	if policy != nil {
		for _, name := range policy.AllowTools {
			if name == request.ToolCall.Title || name == request.ToolCall.Kind {
				toolAllowed = true
				break
			}
		}
	}
	if defaultAllow || toolAllowed {
		for _, option := range request.Options {
			for _, kind := range allowKinds {
				if option.Kind == kind {
					return option.OptionID, "allowed"
				}
			}
		}
	}
	for _, option := range request.Options {
		if strings.HasPrefix(option.Kind, "reject") {
			return option.OptionID, "denied"
		}
	}
	return "", "cancelled"
}
