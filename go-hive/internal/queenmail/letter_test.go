package queenmail

import (
	"strings"
	"testing"
)

// Parity-exempt: queen mail groups (gohive extension)
func TestAuditRoundTripKeepsGroupAndBatch(t *testing.T) {
	letter := Letter{ID: "hop_1", Kind: KindMessage, From: "queen_ava", To: "queen_ivy", Group: "research", Batch: "hop_batch"}
	record := letter.auditRecord()
	if record.Group != "research" || record.Batch != "hop_batch" {
		t.Fatalf("record = %#v", record)
	}
	back := letterFromAudit(record)
	if back.Group != "research" || back.Batch != "hop_batch" {
		t.Fatalf("back = %#v", back)
	}
}

// Parity-exempt: queen mail groups (gohive extension)
func TestLetterTextForAddsGroupHint(t *testing.T) {
	plain := LetterText("Ava", "queen_ava", "hello")
	if strings.Contains(plain, "group") {
		t.Fatalf("plain letter mentions group: %q", plain)
	}
	grouped := LetterTextFor("Ava", "queen_ava", "research", "hello")
	if !strings.Contains(grouped, `group:research`) {
		t.Fatalf("grouped letter missing hint: %q", grouped)
	}
}
