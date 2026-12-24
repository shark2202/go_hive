package credentials

import (
	"fmt"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"sync"
	"testing"

	"github.com/shark2202/go_hive/go-hive/internal/proptest"
)

// Parity-exempt: 属性测试，由历史缺陷 55b647ab #1（credentials index 损坏后被当成空，下一次
// Save 抹掉其余条目）推导——任意数量的凭据落盘后，index.json 被任意字节破坏（截断、垃圾、
// 空文件）再重新打开：ListAll 必须恰好重建出全部凭据 ID，随后再 Save 一条不得丢失任何旧条目。
func TestPropertyCorruptIndexIsRebuiltFromEncryptedFiles(t *testing.T) {
	t.Setenv(proptest.IterationsEnv, "25")
	proptest.ForAll(t, func(g *proptest.Gen) {
		storage := newEncryptedStorage(t)
		var saved []string
		for i, n := 0, g.IntRange(0, 6); i < n; i++ {
			id := fmt.Sprintf("cred-%d-%s", i, g.StringOf("abcdefghijklmnopqrstuvwxyz0123456789", 6))
			cred := NewCredentialObject(id)
			cred.Keys.Set(NewCredentialKey("api_key", g.String()))
			if err := storage.Save(cred); err != nil {
				g.Fatalf("save %s: %v", id, err)
			}
			saved = append(saved, id)
		}
		indexPath := storage.indexPath()
		original, err := os.ReadFile(indexPath)
		if err != nil {
			g.Fatalf("read index: %v", err)
		}
		var corrupted []byte
		switch g.IntRange(0, 2) {
		case 0:
			corrupted = g.Bytes(64)
		case 1:
			if len(original) > 1 {
				corrupted = original[:g.IntRange(0, len(original)-1)]
			}
		case 2:
			corrupted = append([]byte{}, original...)
			for pos := 0; pos < len(corrupted); pos += g.IntRange(1, 9) {
				corrupted[pos] = byte(g.IntRange(0, 255))
			}
		}
		if err := os.WriteFile(indexPath, corrupted, 0o600); err != nil {
			g.Fatalf("corrupt index: %v", err)
		}
		reopened, err := NewEncryptedFileStorage(storage.BasePath(), "")
		if err != nil {
			g.Fatalf("reopen: %v", err)
		}
		ids, err := reopened.ListAll()
		if err != nil {
			g.Fatalf("ListAll after corruption: %v", err)
		}
		sort.Strings(saved)
		sort.Strings(ids)
		if strings.Join(ids, ",") != strings.Join(saved, ",") {
			g.Fatalf("index after corruption = %v, want %v", ids, saved)
		}
		extra := NewCredentialObject("cred-extra")
		extra.Keys.Set(NewCredentialKey("api_key", "value"))
		if err := reopened.Save(extra); err != nil {
			g.Fatalf("save after rebuild: %v", err)
		}
		ids, err = reopened.ListAll()
		if err != nil {
			g.Fatalf("ListAll after save: %v", err)
		}
		if len(ids) != len(saved)+1 {
			g.Fatalf("index after rebuild + save = %v, want %v plus the new entry", ids, saved)
		}
	})
}

// Parity-exempt: 属性测试，由历史缺陷 55b647ab #2（credentials index 无锁读-改-写，并发
// Save 丢条目）推导——任意数量的并发写者保存各不相同的凭据 ID 后，索引必须恰好包含全部 ID，
// 多次重复也不得丢失。
func TestPropertyConcurrentSavesKeepEveryEntry(t *testing.T) {
	t.Setenv(proptest.IterationsEnv, "25")
	proptest.ForAll(t, func(g *proptest.Gen) {
		storage := newEncryptedStorage(t)
		writers := g.IntRange(1, 24)
		ids := make([]string, writers)
		for i := range ids {
			ids[i] = fmt.Sprintf("cred-%02d-%s", i, g.StringOf("abcdefghijklmnopqrstuvwxyz0123456789", 8))
		}
		start := make(chan struct{})
		var wg sync.WaitGroup
		errs := make(chan error, writers)
		for _, id := range ids {
			wg.Add(1)
			go func(id string) {
				defer wg.Done()
				<-start
				cred := NewCredentialObject(id)
				cred.Keys.Set(NewCredentialKey("api_key", "value"))
				if err := storage.Save(cred); err != nil {
					errs <- err
				}
			}(id)
		}
		close(start)
		wg.Wait()
		close(errs)
		for err := range errs {
			g.Fatalf("concurrent save: %v", err)
		}
		listed, err := storage.ListAll()
		if err != nil {
			g.Fatalf("ListAll: %v", err)
		}
		sort.Strings(ids)
		sort.Strings(listed)
		if strings.Join(listed, ",") != strings.Join(ids, ",") {
			g.Fatalf("index after %d concurrent saves = %v, want %v", writers, listed, ids)
		}
		if g.Bool() {
			data, err := os.ReadFile(filepath.Join(storage.BasePath(), "metadata", "index.json"))
			if err != nil || len(data) == 0 {
				g.Fatalf("index.json missing after saves: %v", err)
			}
		}
	})
}
