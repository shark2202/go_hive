//go:build e2e

package e2e

// L3（真实 LLM + 真实 hive serve）的群邮闭环。
//
// 为什么用「女王工具」而不是 HTTP 路由发起：/api/queen-mail/* 只认
// per-conversation mail token，而 token = HMAC(每进程随机 secret, ref)，
// 进程外无法推导；女王工具 message_queen 走同一个 Mail.Send，不需要 token。
//
// 覆盖的闭环（每一步都有磁盘证据，不靠日志文案）：
//
//	女王 Ava 的真 LLM 回合
//	  → 调 message_queen("group:research")
//	  → sendGroup 扇出（跳过发送者）→ 在 Ivy 名下建 channel=queens 线程（peer=Ava）
//	  → queens/mail.jsonl 一条 kind=message, group=research, from=queen_ava, depth=1
//	  → Ivy 的真 LLM 跑一轮回合
//	  → 自动回程：queens/mail.jsonl 一条 kind=reply, from=queen_ivy, to=queen_ava,
//	    且 ToSession = Ava 的会话 id
//
// Opt-in（与 e2e 其余真实模型用例同一套开关）：
//
//	HIVE_REAL_LLM_E2E=1
//	HIVE_REAL_LLM_UPSTREAM=https://<openai-compatible>/v1
//	BROADTOKEN_API_KEY=<key>        （或用 HIVE_REAL_LLM_KEY_ENV 改名）
//	HIVE_REAL_LLM_MODEL=<model>     （可选，默认见 conceptLoadEnv）
//
// 未设置时 t.Skip —— 按仓库验收纪律，跳过 = UNVERIFIED，不能算证据。

import (
	"encoding/json"
	"fmt"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"github.com/shark2202/go_hive/go-hive/internal/hivehome"
)

const (
	qmGroupName      = "research"
	qmSenderQueen    = "queen_ava"
	qmRecipientQueen = "queen_ivy"
)

// qmWriteProfile 写一个最小女王档案（name/title 是 letter 文本要用的）。
func qmWriteProfile(t *testing.T, home hivehome.Home, queenID, name string) {
	t.Helper()
	dir := filepath.Join(home.QueensDir(), queenID)
	if err := os.MkdirAll(dir, 0o755); err != nil {
		t.Fatalf("create queen dir %s: %v", queenID, err)
	}
	body := fmt.Sprintf("name: %s\ntitle: Cartographer\n", name)
	if err := os.WriteFile(filepath.Join(dir, "profile.yaml"), []byte(body), 0o644); err != nil {
		t.Fatalf("write profile %s: %v", queenID, err)
	}
}

// qmReadAudit 读 queens/mail.jsonl，逐行解成对象。文件不存在时返回空。
func qmReadAudit(t *testing.T, home hivehome.Home) []map[string]any {
	t.Helper()
	raw, err := os.ReadFile(filepath.Join(home.QueensDir(), "mail.jsonl"))
	if err != nil {
		if os.IsNotExist(err) {
			return nil
		}
		t.Fatalf("read mail.jsonl: %v", err)
	}
	out := make([]map[string]any, 0)
	for _, line := range strings.Split(string(raw), "\n") {
		line = strings.TrimSpace(line)
		if line == "" {
			continue
		}
		var record map[string]any
		if err := json.Unmarshal([]byte(line), &record); err != nil {
			t.Fatalf("decode mail.jsonl line %q: %v", line, err)
		}
		out = append(out, record)
	}
	return out
}

// qmWaitAudit 轮询审计直到 pred 命中，超时则把已看到的记录打出来。
func qmWaitAudit(t *testing.T, home hivehome.Home, what string, timeout time.Duration, pred func([]map[string]any) (bool, string)) []map[string]any {
	t.Helper()
	deadline := time.Now().Add(timeout)
	var last string
	for time.Now().Before(deadline) {
		records := qmReadAudit(t, home)
		if ok, why := pred(records); ok {
			return records
		} else {
			last = why
		}
		time.Sleep(500 * time.Millisecond)
	}
	t.Fatalf("等待 %s 超时（%s）：mail.jsonl 当前记录 = %s", what, last, qmDumpRecords(t, home))
	return nil
}

func qmDumpRecords(t *testing.T, home hivehome.Home) string {
	t.Helper()
	encoded, err := json.MarshalIndent(qmReadAudit(t, home), "", "  ")
	if err != nil {
		return "<encode failed>"
	}
	return string(encoded)
}

// qmCreateSession 建一个女王 DM 会话并返回 session id。
func qmCreateSession(t *testing.T, base string, client *http.Client, queenID string) string {
	t.Helper()
	body, _ := json.Marshal(map[string]any{"queen_name": queenID})
	resp, err := client.Post(base+"/api/sessions", "application/json", strings.NewReader(string(body)))
	if err != nil {
		t.Fatalf("POST /api/sessions: %v", err)
	}
	defer resp.Body.Close()
	var decoded map[string]any
	if err := json.NewDecoder(resp.Body).Decode(&decoded); err != nil {
		t.Fatalf("decode create-session response (status %d): %v", resp.StatusCode, err)
	}
	if resp.StatusCode != http.StatusOK && resp.StatusCode != http.StatusCreated {
		t.Fatalf("create session status = %d body = %v", resp.StatusCode, decoded)
	}
	sessionID, _ := decoded["session_id"].(string)
	if sessionID == "" {
		t.Fatalf("create session returned no session_id: %v", decoded)
	}
	return sessionID
}

// qmSendChat 往会话里发一条用户消息（真模型会跑一轮）。
func qmSendChat(t *testing.T, base string, client *http.Client, sessionID, message string) {
	t.Helper()
	body, _ := json.Marshal(map[string]any{"message": message})
	resp, err := client.Post(base+"/api/sessions/"+sessionID+"/chat", "application/json", strings.NewReader(string(body)))
	if err != nil {
		t.Fatalf("POST /api/sessions/%s/chat: %v", sessionID, err)
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK && resp.StatusCode != http.StatusAccepted {
		var decoded any
		_ = json.NewDecoder(resp.Body).Decode(&decoded)
		t.Fatalf("chat status = %d body = %v", resp.StatusCode, decoded)
	}
}

// TestRealLLMQueenMailGroupFanoutAndReply 是群邮的唯一 L3 证据用例。
// Parity-exempt: L3 group-mail closure against a real LLM; the group feature has no upstream Python counterpart.
func TestRealLLMQueenMailGroupFanoutAndReply(t *testing.T) {
	env := conceptLoadEnv(t) // 未 opt-in 时 Skip

	homeDir := t.TempDir()
	home, err := hivehome.ResolveAt(homeDir)
	if err != nil {
		t.Fatalf("resolve hive home: %v", err)
	}
	if err := home.EnsureDirs(); err != nil {
		t.Fatalf("ensure hive dirs: %v", err)
	}
	qmWriteProfile(t, home, qmSenderQueen, "Ava")
	qmWriteProfile(t, home, qmRecipientQueen, "Ivy")

	proxyURL, _ := conceptProxy(t, env, filepath.Join(env.outRoot, "queen-mail-group.jsonl"))
	conceptWriteConfig(t, homeDir, proxyURL, env.model, map[string]any{
		"queen_mail": map[string]any{
			"enabled":     true,
			"queens":      []any{qmSenderQueen, qmRecipientQueen},
			"groups":      map[string]any{qmGroupName: []any{qmSenderQueen, qmRecipientQueen}},
			"daily_limit": 20,
			"max_depth":   4,
		},
	})

	serve := conceptStartServe(t, conceptBuildBinary(t), homeDir)

	// 1) 起点：Ava 的 DM 会话（不是建群 —— 群来自配置）。
	avaSession := qmCreateSession(t, serve.base, serve.client, qmSenderQueen)

	// 2) 让真模型调工具。指令写死目标与群名，减少自由发挥。
	qmSendChat(t, serve.base, serve.client, avaSession,
		`Call the message_queen tool exactly once with queen_id="group:`+qmGroupName+
			`" and message="Ava here. Please reply in one short sentence." `+
			`Do not call any other tool, and do not call message_queen again afterwards.`)

	// 3) 去程：必须出现一条群发审计，且 depth=1、group 正确、收件人是 Ivy。
	records := qmWaitAudit(t, home, "去程群发审计（kind=message）", 3*time.Minute,
		func(records []map[string]any) (bool, string) {
			for _, record := range records {
				if record["kind"] == "message" && record["group"] == qmGroupName &&
					record["from"] == qmSenderQueen && record["to"] == qmRecipientQueen {
					return true, ""
				}
			}
			return false, "还没有 group=" + qmGroupName + " 的 message 记录（模型可能没调工具）"
		})
	t.Logf("去程审计：\n%s", qmDumpRecords(t, home))

	var messageRecord map[string]any
	for _, record := range records {
		if record["kind"] == "message" && record["group"] == qmGroupName {
			messageRecord = record
		}
	}
	if depth, _ := messageRecord["depth"].(float64); depth != 1 {
		t.Fatalf("群发 depth = %v，期望 1（一次扇出 = 一跳）", messageRecord["depth"])
	}
	if batch, _ := messageRecord["batch"].(string); batch == "" {
		t.Fatalf("群发记录缺 batch：%v", messageRecord)
	}

	// 4) 线程会话必须落在 Ivy 名下，且被 claim 成 channel=queens / peer=Ava。
	threadDir := qmFindThreadSession(t, home, qmRecipientQueen, qmSenderQueen, 2*time.Minute)
	t.Logf("Ivy 的群线程会话：%s", threadDir)

	// 5) 回程：Ivy 真跑一轮后，自动回程必须落回 Ava 的会话。
	records = qmWaitAudit(t, home, "回程审计（kind=reply）", 5*time.Minute,
		func(records []map[string]any) (bool, string) {
			for _, record := range records {
				if record["kind"] == "reply" && record["from"] == qmRecipientQueen &&
					record["to"] == qmSenderQueen && record["dropped"] == nil {
					return true, ""
				}
			}
			return false, "还没有 Ivy 的有效 reply 记录（她可能仍在跑，或自动回程失败了）"
		})
	t.Logf("全量审计：\n%s", qmDumpRecords(t, home))

	var replyRecord map[string]any
	for _, record := range records {
		if record["kind"] == "reply" && record["from"] == qmRecipientQueen {
			replyRecord = record
		}
	}
	if replyRecord == nil {
		t.Fatalf("没有 Ivy 的 reply 记录")
	}
	if toSession, _ := replyRecord["to_session"].(string); toSession != avaSession {
		t.Fatalf("回程 to_session = %q，期望 %q（应落回 Ava 的会话）", replyRecord["to_session"], avaSession)
	}
	if chars, _ := replyRecord["chars"].(float64); chars <= 0 {
		t.Fatalf("回程 chars = %v，期望 > 0（必须是真模型产出的文本）", replyRecord["chars"])
	}

	// 6) 证据落盘，便于人工复核模型说的话。
	evidence := map[string]any{
		"model":        env.model,
		"group":        qmGroupName,
		"ava_session":  avaSession,
		"ivy_thread":   threadDir,
		"message_hops": messageRecord,
		"reply_hop":    replyRecord,
		"audit":        records,
	}
	encoded, _ := json.MarshalIndent(evidence, "", "  ")
	evidencePath := filepath.Join(env.outRoot, "queen-mail-group-evidence.json")
	if err := os.WriteFile(evidencePath, encoded, 0o644); err != nil {
		t.Fatalf("write evidence: %v", err)
	}
	t.Logf("证据已写入 %s", evidencePath)
}

// qmFindThreadSession 在 queenID 名下找 channel=queens 且 peer=writer 的线程会话。
func qmFindThreadSession(t *testing.T, home hivehome.Home, queenID, writer string, timeout time.Duration) string {
	t.Helper()
	sessionsDir := filepath.Join(home.QueensDir(), queenID, "sessions")
	deadline := time.Now().Add(timeout)
	var seen []string
	for time.Now().Before(deadline) {
		seen = seen[:0]
		entries, err := os.ReadDir(sessionsDir)
		if err == nil {
			for _, entry := range entries {
				if !entry.IsDir() {
					continue
				}
				metaPath := filepath.Join(sessionsDir, entry.Name(), "meta.json")
				raw, readErr := os.ReadFile(metaPath)
				if readErr != nil {
					continue
				}
				var meta map[string]any
				if json.Unmarshal(raw, &meta) != nil {
					continue
				}
				channel, _ := meta["channel"].(string)
				peer, _ := meta["peer"].(string)
				seen = append(seen, fmt.Sprintf("%s{channel=%q,peer=%q}", entry.Name(), channel, peer))
				if channel == "queens" && peer == writer {
					return filepath.Join(sessionsDir, entry.Name())
				}
			}
		}
		time.Sleep(500 * time.Millisecond)
	}
	t.Fatalf("%s 名下没有 channel=queens peer=%s 的线程会话；看到的会话 = %v", queenID, writer, seen)
	return ""
}
