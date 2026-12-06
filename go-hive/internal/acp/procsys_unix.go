//go:build unix

package acp

import (
	"os/exec"
	"syscall"
)

// configureProcessGroup puts an agent in its own process group, so stopping it
// takes everything it started with it.
func configureProcessGroup(command *exec.Cmd) {
	command.SysProcAttr = &syscall.SysProcAttr{Setpgid: true}
}

// killProcessTree kills the agent and its descendants.
func killProcessTree(command *exec.Cmd) {
	if command == nil || command.Process == nil || command.Process.Pid <= 0 {
		return
	}
	_ = syscall.Kill(-command.Process.Pid, syscall.SIGKILL)
	_ = command.Process.Kill()
}
