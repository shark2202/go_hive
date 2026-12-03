package storage

import (
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"sync"

	"github.com/shark2202/go_hive/go-hive/internal/atomicfs"
	"github.com/shark2202/go_hive/go-hive/internal/schemas"
)

type CheckpointStore struct {
	BasePath       string
	CheckpointsDir string
	IndexPath      string

	mu sync.Mutex
}

func NewCheckpointStore(basePath string) *CheckpointStore {
	base := filepath.Clean(basePath)
	dir := filepath.Join(base, "checkpoints")
	return &CheckpointStore{
		BasePath:       base,
		CheckpointsDir: dir,
		IndexPath:      filepath.Join(dir, "index.json"),
	}
}

func (s *CheckpointStore) SaveCheckpoint(checkpoint *schemas.Checkpoint) error {
	if err := os.MkdirAll(s.CheckpointsDir, 0o755); err != nil {
		return err
	}
	path := filepath.Join(s.CheckpointsDir, checkpoint.CheckpointID+".json")
	if err := atomicfs.WriteJSON(path, checkpoint, 0o600); err != nil {
		return err
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.updateIndexAdd(checkpoint)
}

func (s *CheckpointStore) LoadIndex() (*schemas.CheckpointIndex, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.loadIndexLocked()
}

// loadIndexLocked is LoadIndex for callers that already hold s.mu. A corrupt
// index.json is rebuilt from the cp_*.json files: the index is derived state,
// and returning nil would let the next save overwrite every prior entry.
func (s *CheckpointStore) loadIndexLocked() (*schemas.CheckpointIndex, error) {
	if _, err := os.Stat(s.IndexPath); err != nil {
		if errors.Is(err, os.ErrNotExist) {
			return nil, nil
		}
		return nil, err
	}
	var index schemas.CheckpointIndex
	if err := readJSONFile(s.IndexPath, &index); err != nil {
		return s.rebuildIndexLocked()
	}
	return &index, nil
}

func (s *CheckpointStore) rebuildIndexLocked() (*schemas.CheckpointIndex, error) {
	entries, err := os.ReadDir(s.CheckpointsDir)
	if err != nil {
		if errors.Is(err, os.ErrNotExist) {
			return nil, nil
		}
		return nil, err
	}
	names := make([]string, 0, len(entries))
	for _, entry := range entries {
		name := entry.Name()
		if entry.IsDir() || name == "index.json" || strings.HasPrefix(name, ".") || !strings.HasSuffix(name, ".json") {
			continue
		}
		names = append(names, name)
	}
	sort.Strings(names)

	index := &schemas.CheckpointIndex{Checkpoints: []schemas.CheckpointSummary{}}
	for _, name := range names {
		var cp schemas.Checkpoint
		if err := readJSONFile(filepath.Join(s.CheckpointsDir, name), &cp); err != nil {
			continue
		}
		if index.SessionID == "" {
			index.SessionID = cp.SessionID
		}
		index.AddCheckpoint(cp)
	}
	if err := atomicfs.WriteJSON(s.IndexPath, index, 0o600); err != nil {
		return nil, err
	}
	return index, nil
}

func (s *CheckpointStore) ListCheckpoints(checkpointType string, isClean *bool) ([]schemas.CheckpointSummary, error) {
	index, err := s.LoadIndex()
	if err != nil {
		return nil, err
	}
	if index == nil {
		return []schemas.CheckpointSummary{}, nil
	}
	out := []schemas.CheckpointSummary{}
	for _, cp := range index.Checkpoints {
		if checkpointType != "" && cp.CheckpointType != checkpointType {
			continue
		}
		if isClean != nil && cp.IsClean != *isClean {
			continue
		}
		out = append(out, cp)
	}
	return out, nil
}

func (s *CheckpointStore) updateIndexAdd(checkpoint *schemas.Checkpoint) error {
	index, _ := s.loadIndexLocked()
	if index == nil {
		index = &schemas.CheckpointIndex{SessionID: checkpoint.SessionID, Checkpoints: []schemas.CheckpointSummary{}}
	}
	index.AddCheckpoint(*checkpoint)
	if err := os.MkdirAll(s.CheckpointsDir, 0o755); err != nil {
		return err
	}
	return atomicfs.WriteJSON(s.IndexPath, index, 0o600)
}

func readJSONFile(path string, v any) error {
	data, err := os.ReadFile(path)
	if err != nil {
		return err
	}
	return json.Unmarshal(data, v)
}
