//go:build !windows

package builtin

import (
	"os/exec"
	"syscall"
)

// setProcessGroup puts the command in its own process group so a timeout can
// take down the shell and every child it spawned.
func setProcessGroup(cmd *exec.Cmd) {
	cmd.SysProcAttr = &syscall.SysProcAttr{Setpgid: true}
}
