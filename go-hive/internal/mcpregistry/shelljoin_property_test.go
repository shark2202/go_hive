package mcpregistry

import (
	"os/exec"
	"strings"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/proptest"
)

// Parity-exempt: 属性测试，由历史缺陷 W5-SEC-03 / 4a2025c8（shell 元字符经 ShellJoin 后必须
// 仍作为数据传递）推导——任意 argv（含引号、反引号、$()、换行、通配符、前导 -、非 ASCII）
// 经 ShellJoin 后交由真实 bash 分词，必须得到与原 argv 逐字相同的参数；包内 ShellSplit
// 的解析结果也必须一致。
func TestPropertyShellJoinRoundTripsThroughBash(t *testing.T) {
	bash, err := exec.LookPath("bash")
	if err != nil {
		t.Skip("bash is not available for the shell-splitting oracle")
	}
	proptest.ForAll(t, func(g *proptest.Gen) {
		words := g.Strings(4)
		if len(words) == 0 {
			return
		}
		for i, word := range words {
			words[i] = strings.ReplaceAll(word, "\x00", "")
		}
		joined := ShellJoin(words)
		command := exec.Command(bash, "-c", `printf -- '%s\0' `+joined)
		output, err := command.CombinedOutput()
		if err != nil {
			g.Fatalf("bash -c %q: %v (%q)", joined, err, output)
		}
		if want := strings.Join(append(words, ""), "\x00"); string(output) != want {
			g.Fatalf("ShellJoin(%q) = %q; bash produced %q, want %q", words, joined, output, want)
		}
		split, err := ShellSplit(joined)
		if err != nil || len(split) != len(words) {
			g.Fatalf("ShellSplit(%q) = %q, %v; want %q", joined, split, err, words)
		}
		for i := range words {
			if split[i] != words[i] {
				g.Fatalf("ShellSplit(%q)[%d] = %q, want %q", joined, i, split[i], words[i])
			}
		}
	})
}
