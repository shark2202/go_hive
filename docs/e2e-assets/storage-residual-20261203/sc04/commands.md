
### build the Go storage-compat harness

```bash
bash -c cd '/Users/mac/hive/.wt/lane-storage-residual/go_hive/go-hive' && CGO_ENABLED=0 GOPROXY=off GOSUMDB=off GOFLAGS=-mod=mod go build -o '/Users/mac/.hermes/profiles/omh-tui/cache/scratch/storage-residual-script-run/sc04-work/storagecompat' ./e2e/cmd/storagecompat
```


### environment

```
ROOT=/Users/mac/hive/.wt/lane-storage-residual
WORK=/Users/mac/.hermes/profiles/omh-tui/cache/scratch/storage-residual-script-run/sc04-work
OUT=/Users/mac/.hermes/profiles/omh-tui/cache/scratch/storage-residual-script-out/sc04
SUITE=sc04
python=/Users/mac/hive/.wt/lane-storage-residual/.venv/bin/python
```


### SC-04 Python seed: storage writer probes (state/conversations/checkpoints/tracker/credentials)

```bash
py probes --home /Users/mac/.hermes/profiles/omh-tui/cache/scratch/storage-residual-script-run/sc04-work/sc04-py
```


### SC-04 Python seed: session meta / tasks / colony sidecars (production writers)

```bash
py sidecar-write --home /Users/mac/.hermes/profiles/omh-tui/cache/scratch/storage-residual-script-run/sc04-work/sc04-py
```


### SC-04 Go seed: storage writer probes (state/conversations/checkpoints/tracker/credentials)

```bash
/Users/mac/.hermes/profiles/omh-tui/cache/scratch/storage-residual-script-run/sc04-work/storagecompat write-probes --home /Users/mac/.hermes/profiles/omh-tui/cache/scratch/storage-residual-script-run/sc04-work/sc04-go
```


### SC-04 Go seed: session meta / tasks / colony sidecars (production writers)

```bash
/Users/mac/.hermes/profiles/omh-tui/cache/scratch/storage-residual-script-run/sc04-work/storagecompat sidecar-write --mode seed --home /Users/mac/.hermes/profiles/omh-tui/cache/scratch/storage-residual-script-run/sc04-work/sc04-go
```


### SC-04 permission probe (Python-written home)

```bash
python3 /Users/mac/hive/.wt/lane-storage-residual/go_hive/scripts/storage_sc04_perms.py probe --home /Users/mac/.hermes/profiles/omh-tui/cache/scratch/storage-residual-script-run/sc04-work/sc04-py --out /Users/mac/.hermes/profiles/omh-tui/cache/scratch/storage-residual-script-out/sc04/sc04-perms-py.json
```

{"home": "/Users/mac/.hermes/profiles/omh-tui/cache/scratch/storage-residual-script-run/sc04-work/sc04-py", "entries": 36, "umask": "0022"}

### SC-04 permission probe (Go-written home)

```bash
python3 /Users/mac/hive/.wt/lane-storage-residual/go_hive/scripts/storage_sc04_perms.py probe --home /Users/mac/.hermes/profiles/omh-tui/cache/scratch/storage-residual-script-run/sc04-work/sc04-go --out /Users/mac/.hermes/profiles/omh-tui/cache/scratch/storage-residual-script-out/sc04/sc04-perms-go.json
```

{"home": "/Users/mac/.hermes/profiles/omh-tui/cache/scratch/storage-residual-script-run/sc04-work/sc04-go", "entries": 36, "umask": "0022"}

### SC-04 permission diff (normalise the per-side probe session dir name)

```bash
python3 /Users/mac/hive/.wt/lane-storage-residual/go_hive/scripts/storage_sc04_perms.py diff --py /Users/mac/.hermes/profiles/omh-tui/cache/scratch/storage-residual-script-out/sc04/sc04-perms-py.json --go /Users/mac/.hermes/profiles/omh-tui/cache/scratch/storage-residual-script-out/sc04/sc04-perms-go.json --out /Users/mac/.hermes/profiles/omh-tui/cache/scratch/storage-residual-script-out/sc04/sc04-perms.json --rename queens/queen_growth/sessions/session_compat_probe_py=>queens/queen_growth/sessions/session_compat_probe --rename queens/queen_growth/sessions/session_compat_probe_go=>queens/queen_growth/sessions/session_compat_probe
```

{
  "counts": {
    "py": 36,
    "go": 36,
    "mode_equal": 26,
    "mode_mismatch": 10,
    "only_py": 0,
    "only_go": 0
  },
  "groups": [
    {
      "py": "0644",
      "go": "0600",
      "count": 6,
      "examples": [
        "colonies/cycle_colony/metadata.json",
        "colonies/cycle_colony/worker.json",
        "credentials/credentials/demo_api_key.enc",
        "credentials/credentials/demo_oauth.enc"
      ]
    },
    {
      "py": "0755",
      "go": "0700",
      "count": 4,
      "examples": [
        "credentials",
        "credentials/credentials",
        "credentials/metadata",
        "secrets"
      ]
    }
  ],
  "areas": {
    "colony dirs + files": 2,
    "credentials + secrets": 8
  }
}
{
  "suite": "sc04",
  "evidence_dir": "/Users/mac/.hermes/profiles/omh-tui/cache/scratch/storage-residual-script-out/sc04",
  "sections": {
    "sc04_permissions": {
      "evidence": "sc04-perms.json",
      "counts": {
        "go": 36,
        "mode_equal": 26,
        "mode_mismatch": 10,
        "only_go": 0,
        "only_py": 0,
        "py": 36
      },
      "groups": [
        {
          "py_mode": "0644",
          "go_mode": "0600",
          "count": 6
        },
        {
          "py_mode": "0755",
          "go_mode": "0700",
          "count": 4
        }
      ],
      "areas": {
        "colony dirs + files": 2,
        "credentials + secrets": 8
      }
    }
  },
  "failures": [],
  "verdict": "PASS"
}
