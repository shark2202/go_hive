
### build v1-rich fixture

```bash
python3 /Users/mac/hive/.wt/lane-g2-recheck/go_hive/scripts/g2_home_fixture.py --dest /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/templates/v1-rich --version v1-rich
```

{"built": "v1-rich", "dest": "/Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/templates/v1-rich", "files": 36}

### seed v1-rich credentials (fixed Fernet key)

```bash
py creds-save --home /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/templates/v1-rich
```

{
  "saved": [
    "demo_api_key",
    "demo_oauth"
  ],
  "key_path": "/Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/templates/v1-rich/secrets/credential_key"
}

### build v2-rich fixture

```bash
python3 /Users/mac/hive/.wt/lane-g2-recheck/go_hive/scripts/g2_home_fixture.py --dest /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/templates/v2-rich --version v2-rich
```

{"built": "v2-rich", "dest": "/Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/templates/v2-rich", "files": 94}

### seed v2-rich credentials (fixed Fernet key)

```bash
py creds-save --home /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/templates/v2-rich
```

{
  "saved": [
    "demo_api_key",
    "demo_oauth"
  ],
  "key_path": "/Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/templates/v2-rich/secrets/credential_key"
}

### fix v1-rich absolute paths (python copy)

```bash
python3 /Users/mac/hive/.wt/lane-g2-recheck/go_hive/scripts/g2_home_fixture.py --fix-paths /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v1-rich-py
```

{"fixed": 0}

### fix v1-rich absolute paths (go copy)

```bash
python3 /Users/mac/hive/.wt/lane-g2-recheck/go_hive/scripts/g2_home_fixture.py --fix-paths /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v1-rich-go
```

{"fixed": 0}

### freeze v1-rich summary/session mtimes (python copy)

```bash
python3 /Users/mac/hive/.wt/lane-g2-recheck/go_hive/scripts/g2_home_fixture.py --fresh-summaries /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v1-rich-py
```

{"summaries": 2}

### freeze v1-rich summary/session mtimes (go copy)

```bash
python3 /Users/mac/hive/.wt/lane-g2-recheck/go_hive/scripts/g2_home_fixture.py --fresh-summaries /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v1-rich-go
```

{"summaries": 2}

### migrate v1-rich with the Python implementation

```bash
py migrate --home /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v1-rich-py
```


### migrate v1-rich with the Go implementation

```bash
go_half migrate --home /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v1-rich-go
```


### read probes v1-rich (python): session lists/histories/colonies/tracker/sidecars/senders/skills/memories/credentials

```bash
py read-probes --home /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v1-rich-py
```


### read probes v1-rich (go): same view through the Go APIs

```bash
go_half read-probes --home /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v1-rich-go
```


### diff v1-rich read-probe output

```bash
python3 /Users/mac/hive/.wt/lane-g2-recheck/go_hive/scripts/g2_home_read_diff.py --py /Users/mac/hive/.wt/lane-g2-recheck/go_hive/docs/e2e-assets/g2-recheck-20261202/home-e2e/v1-rich-py-read.json --go /Users/mac/hive/.wt/lane-g2-recheck/go_hive/docs/e2e-assets/g2-recheck-20261202/home-e2e/v1-rich-go-read.json --out /Users/mac/hive/.wt/lane-g2-recheck/go_hive/docs/e2e-assets/g2-recheck-20261202/home-e2e/v1-rich-read-diff.json --label v1-rich
```

{
  "label": "v1-rich",
  "only_py": 0,
  "only_go": 0,
  "value_mismatches": 0,
  "equal": true
}

### credential cross-read v1-rich

```bash
go_half read-credential --all --dir /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v1-rich-py/credentials --key /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v1-rich-py/secrets/credential_key
py creds-load --home /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v1-rich-go
```


### credential cross-read v1-rich (go reads the python-written store)

```bash
go_half read-credential --all --dir /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v1-rich-py/credentials --key /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v1-rich-py/secrets/credential_key
```


### credential cross-read v1-rich (python reads the go copy's store)

```bash
py creds-load --home /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v1-rich-go
```

{"label": "v1-rich", "credentials_equal": true, "ids": ["demo_api_key", "demo_oauth"]}

### fix v2-rich absolute paths (python copy)

```bash
python3 /Users/mac/hive/.wt/lane-g2-recheck/go_hive/scripts/g2_home_fixture.py --fix-paths /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v2-rich-py
```

{"fixed": 4}

### fix v2-rich absolute paths (go copy)

```bash
python3 /Users/mac/hive/.wt/lane-g2-recheck/go_hive/scripts/g2_home_fixture.py --fix-paths /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v2-rich-go
```

{"fixed": 4}

### freeze v2-rich summary/session mtimes (python copy)

```bash
python3 /Users/mac/hive/.wt/lane-g2-recheck/go_hive/scripts/g2_home_fixture.py --fresh-summaries /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v2-rich-py
```

{"summaries": 7}

### freeze v2-rich summary/session mtimes (go copy)

```bash
python3 /Users/mac/hive/.wt/lane-g2-recheck/go_hive/scripts/g2_home_fixture.py --fresh-summaries /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v2-rich-go
```

{"summaries": 7}

### migrate v2-rich with the Python implementation

```bash
py migrate --home /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v2-rich-py
```


### migrate v2-rich with the Go implementation

```bash
go_half migrate --home /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v2-rich-go
```


### read probes v2-rich (python): session lists/histories/colonies/tracker/sidecars/senders/skills/memories/credentials

```bash
py read-probes --home /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v2-rich-py
```


### read probes v2-rich (go): same view through the Go APIs

```bash
go_half read-probes --home /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v2-rich-go
```


### diff v2-rich read-probe output

```bash
python3 /Users/mac/hive/.wt/lane-g2-recheck/go_hive/scripts/g2_home_read_diff.py --py /Users/mac/hive/.wt/lane-g2-recheck/go_hive/docs/e2e-assets/g2-recheck-20261202/home-e2e/v2-rich-py-read.json --go /Users/mac/hive/.wt/lane-g2-recheck/go_hive/docs/e2e-assets/g2-recheck-20261202/home-e2e/v2-rich-go-read.json --out /Users/mac/hive/.wt/lane-g2-recheck/go_hive/docs/e2e-assets/g2-recheck-20261202/home-e2e/v2-rich-read-diff.json --label v2-rich
```

{
  "label": "v2-rich",
  "only_py": 0,
  "only_go": 0,
  "value_mismatches": 0,
  "equal": true
}

### credential cross-read v2-rich

```bash
go_half read-credential --all --dir /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v2-rich-py/credentials --key /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v2-rich-py/secrets/credential_key
py creds-load --home /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v2-rich-go
```


### credential cross-read v2-rich (go reads the python-written store)

```bash
go_half read-credential --all --dir /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v2-rich-py/credentials --key /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v2-rich-py/secrets/credential_key
```


### credential cross-read v2-rich (python reads the go copy's store)

```bash
py creds-load --home /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v2-rich-go
```

{"label": "v2-rich", "credentials_equal": true, "ids": ["demo_api_key", "demo_oauth"]}

### manifest: v1-rich python home before go consumes it

```bash
python3 /Users/mac/hive/.wt/lane-g2-recheck/go_hive/scripts/g2_home_fixture.py --manifest /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v1-rich-py
```


### go migrate pass on the python-migrated v1-rich home

```bash
go_half migrate --home /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v1-rich-py
```


### go read probes on the python-migrated v1-rich home

```bash
go_half read-probes --home /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v1-rich-py
```


### manifest: v1-rich python home after go consumed it

```bash
python3 /Users/mac/hive/.wt/lane-g2-recheck/go_hive/scripts/g2_home_fixture.py --manifest /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v1-rich-py
```


### diff v1-rich (go-on-python reads vs python-own reads)

```bash
python3 /Users/mac/hive/.wt/lane-g2-recheck/go_hive/scripts/g2_home_read_diff.py --py /Users/mac/hive/.wt/lane-g2-recheck/go_hive/docs/e2e-assets/g2-recheck-20261202/home-e2e/v1-rich-py-read.json --go /Users/mac/hive/.wt/lane-g2-recheck/go_hive/docs/e2e-assets/g2-recheck-20261202/home-e2e/v1-rich-cross-go-on-py.json --out /Users/mac/hive/.wt/lane-g2-recheck/go_hive/docs/e2e-assets/g2-recheck-20261202/home-e2e/v1-rich-cross-read-diff.json --label v1-rich-cross
```

{
  "label": "v1-rich-cross",
  "only_py": 0,
  "only_go": 0,
  "value_mismatches": 0,
  "equal": true
}

### python read probes on the go-migrated v1-rich home

```bash
py read-probes --home /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v1-rich-go
```


### diff v1-rich (python-on-go reads vs go-own reads)

```bash
python3 /Users/mac/hive/.wt/lane-g2-recheck/go_hive/scripts/g2_home_read_diff.py --py /Users/mac/hive/.wt/lane-g2-recheck/go_hive/docs/e2e-assets/g2-recheck-20261202/home-e2e/v1-rich-cross-py-on-go.json --go /Users/mac/hive/.wt/lane-g2-recheck/go_hive/docs/e2e-assets/g2-recheck-20261202/home-e2e/v1-rich-go-read.json --out /Users/mac/hive/.wt/lane-g2-recheck/go_hive/docs/e2e-assets/g2-recheck-20261202/home-e2e/v1-rich-cross-read-diff-reverse.json --label v1-rich-cross-reverse
```

{
  "label": "v1-rich-cross-reverse",
  "only_py": 0,
  "only_go": 0,
  "value_mismatches": 0,
  "equal": true
}
{"label": "v1-rich", "cross_consume_clean": true, "changed": []}

### manifest: v2-rich python home before go consumes it

```bash
python3 /Users/mac/hive/.wt/lane-g2-recheck/go_hive/scripts/g2_home_fixture.py --manifest /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v2-rich-py
```


### go migrate pass on the python-migrated v2-rich home

```bash
go_half migrate --home /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v2-rich-py
```


### go read probes on the python-migrated v2-rich home

```bash
go_half read-probes --home /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v2-rich-py
```


### manifest: v2-rich python home after go consumed it

```bash
python3 /Users/mac/hive/.wt/lane-g2-recheck/go_hive/scripts/g2_home_fixture.py --manifest /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v2-rich-py
```


### diff v2-rich (go-on-python reads vs python-own reads)

```bash
python3 /Users/mac/hive/.wt/lane-g2-recheck/go_hive/scripts/g2_home_read_diff.py --py /Users/mac/hive/.wt/lane-g2-recheck/go_hive/docs/e2e-assets/g2-recheck-20261202/home-e2e/v2-rich-py-read.json --go /Users/mac/hive/.wt/lane-g2-recheck/go_hive/docs/e2e-assets/g2-recheck-20261202/home-e2e/v2-rich-cross-go-on-py.json --out /Users/mac/hive/.wt/lane-g2-recheck/go_hive/docs/e2e-assets/g2-recheck-20261202/home-e2e/v2-rich-cross-read-diff.json --label v2-rich-cross
```

{
  "label": "v2-rich-cross",
  "only_py": 0,
  "only_go": 0,
  "value_mismatches": 0,
  "equal": true
}

### python read probes on the go-migrated v2-rich home

```bash
py read-probes --home /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v2-rich-go
```


### diff v2-rich (python-on-go reads vs go-own reads)

```bash
python3 /Users/mac/hive/.wt/lane-g2-recheck/go_hive/scripts/g2_home_read_diff.py --py /Users/mac/hive/.wt/lane-g2-recheck/go_hive/docs/e2e-assets/g2-recheck-20261202/home-e2e/v2-rich-cross-py-on-go.json --go /Users/mac/hive/.wt/lane-g2-recheck/go_hive/docs/e2e-assets/g2-recheck-20261202/home-e2e/v2-rich-go-read.json --out /Users/mac/hive/.wt/lane-g2-recheck/go_hive/docs/e2e-assets/g2-recheck-20261202/home-e2e/v2-rich-cross-read-diff-reverse.json --label v2-rich-cross-reverse
```

{
  "label": "v2-rich-cross-reverse",
  "only_py": 0,
  "only_go": 0,
  "value_mismatches": 0,
  "equal": true
}
{"label": "v2-rich", "cross_consume_clean": true, "changed": []}

### materialise the workspace venv (uv)

```bash
bash -c cd '/Users/mac/hive/.wt/lane-g2-recheck/core' && uv run python -V
```

Python 3.11.16
{"fixed": 0}
{"summaries": 2}
{"fixed": 0}
{"summaries": 2}

### serve v1-rich (python) on an unmigrated fixture copy

```bash
cd /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v1-rich-api-py && HIVE_HOME=/Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v1-rich-api-py PYTHONPATH=/Users/mac/hive/.wt/lane-g2-recheck/core /Users/mac/hive/.wt/lane-g2-recheck/.venv/bin/hive serve --host 127.0.0.1 --port 50403
```


### collect API payloads v1-rich (python serve, rich v1-rich home)

```bash
collect_endpoints http://127.0.0.1:50403 /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v1-rich-api-py /Users/mac/hive/.wt/lane-g2-recheck/go_hive/docs/e2e-assets/g2-recheck-20261202/home-e2e/v1-rich-api-py.json discover=/api/discover legacy_tables=/api/colonies/legacy_colony/data/tables legacy_deals_rows=/api/colonies/legacy_colony/data/tables/deals/rows legacy_changes=/api/colonies/legacy_colony/data/changes ops_tables=/api/colonies/ops_colony/data/tables
```

{"endpoints": 6, "markers": [".migrated-v2", ".migrated-v3", "colonies/.migrations/colony_sessions_v1"]}

### serve v1-rich (go) on an unmigrated fixture copy

```bash
HIVE_HOME=/Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v1-rich-api-go /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/hive-serve serve --host 127.0.0.1 --port 50430
```


### collect API payloads v1-rich (go serve, rich v1-rich home)

```bash
collect_endpoints http://127.0.0.1:50430 /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v1-rich-api-go /Users/mac/hive/.wt/lane-g2-recheck/go_hive/docs/e2e-assets/g2-recheck-20261202/home-e2e/v1-rich-api-go.json discover=/api/discover legacy_tables=/api/colonies/legacy_colony/data/tables legacy_deals_rows=/api/colonies/legacy_colony/data/tables/deals/rows legacy_changes=/api/colonies/legacy_colony/data/changes ops_tables=/api/colonies/ops_colony/data/tables
```

{"endpoints": 6, "markers": [".migrated-v2", ".migrated-v3", "colonies/.migrations/colony_sessions_v1"]}

### diff v1-rich API-visible data (python serve vs go serve)

```bash
python3 /Users/mac/hive/.wt/lane-g2-recheck/go_hive/scripts/g2_home_read_diff.py --py /Users/mac/hive/.wt/lane-g2-recheck/go_hive/docs/e2e-assets/g2-recheck-20261202/home-e2e/v1-rich-api-py.json --go /Users/mac/hive/.wt/lane-g2-recheck/go_hive/docs/e2e-assets/g2-recheck-20261202/home-e2e/v1-rich-api-go.json --out /Users/mac/hive/.wt/lane-g2-recheck/go_hive/docs/e2e-assets/g2-recheck-20261202/home-e2e/v1-rich-api-diff.json --label v1-rich-api
```

{
  "label": "v1-rich-api",
  "only_py": 0,
  "only_go": 0,
  "value_mismatches": 0,
  "equal": true
}
{"api_tree_equal": true, "py_files": 50, "go_files": 50}
{"fixed": 4}
{"summaries": 7}
{"fixed": 4}
{"summaries": 7}

### serve v2-rich (python) on an unmigrated fixture copy

```bash
cd /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v2-rich-api-py && HIVE_HOME=/Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v2-rich-api-py PYTHONPATH=/Users/mac/hive/.wt/lane-g2-recheck/core /Users/mac/hive/.wt/lane-g2-recheck/.venv/bin/hive serve --host 127.0.0.1 --port 50444
```


### collect API payloads v2-rich (python serve, rich v2-rich home)

```bash
collect_endpoints http://127.0.0.1:50444 /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v2-rich-api-py /Users/mac/hive/.wt/lane-g2-recheck/go_hive/docs/e2e-assets/g2-recheck-20261202/home-e2e/v2-rich-api-py.json discover=/api/discover alpha_tables=/api/colonies/alpha/data/tables alpha_leads_rows=/api/colonies/alpha/data/tables/leads/rows alpha_invoices_rows=/api/colonies/alpha/data/tables/invoices/rows alpha_changes=/api/colonies/alpha/data/changes beta_tables=/api/colonies/beta/data/tables beta_contacts_rows=/api/colonies/beta/data/tables/contacts/rows
```

{"endpoints": 8, "markers": [".migrated-v2", ".migrated-v3", "colonies/.migrations/colony_sessions_v1"]}

### serve v2-rich (go) on an unmigrated fixture copy

```bash
HIVE_HOME=/Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v2-rich-api-go /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/hive-serve serve --host 127.0.0.1 --port 50470
```


### collect API payloads v2-rich (go serve, rich v2-rich home)

```bash
collect_endpoints http://127.0.0.1:50470 /Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v2-rich-api-go /Users/mac/hive/.wt/lane-g2-recheck/go_hive/docs/e2e-assets/g2-recheck-20261202/home-e2e/v2-rich-api-go.json discover=/api/discover alpha_tables=/api/colonies/alpha/data/tables alpha_leads_rows=/api/colonies/alpha/data/tables/leads/rows alpha_invoices_rows=/api/colonies/alpha/data/tables/invoices/rows alpha_changes=/api/colonies/alpha/data/changes beta_tables=/api/colonies/beta/data/tables beta_contacts_rows=/api/colonies/beta/data/tables/contacts/rows
```

{"endpoints": 8, "markers": [".migrated-v2", ".migrated-v3", "colonies/.migrations/colony_sessions_v1"]}

### diff v2-rich API-visible data (python serve vs go serve)

```bash
python3 /Users/mac/hive/.wt/lane-g2-recheck/go_hive/scripts/g2_home_read_diff.py --py /Users/mac/hive/.wt/lane-g2-recheck/go_hive/docs/e2e-assets/g2-recheck-20261202/home-e2e/v2-rich-api-py.json --go /Users/mac/hive/.wt/lane-g2-recheck/go_hive/docs/e2e-assets/g2-recheck-20261202/home-e2e/v2-rich-api-go.json --out /Users/mac/hive/.wt/lane-g2-recheck/go_hive/docs/e2e-assets/g2-recheck-20261202/home-e2e/v2-rich-api-diff.json --label v2-rich-api
```

{
  "label": "v2-rich-api",
  "only_py": 0,
  "only_go": 0,
  "value_mismatches": 0,
  "equal": true
}
{"api_tree_equal": true, "py_files": 100, "go_files": 100}
{"fixed": 0}

### serve v1-rich (python, CWD=core) to record the exports lookup

```bash
cd /Users/mac/hive/.wt/lane-g2-recheck/core && HIVE_HOME=/Users/mac/.hermes/profiles/omh-tui/cache/scratch/g2-home-e2e-recheck/v1-rich-serve-cwd PYTHONPATH=/Users/mac/hive/.wt/lane-g2-recheck/core /Users/mac/hive/.wt/lane-g2-recheck/.venv/bin/hive serve --host 127.0.0.1 --port 50483
```

{"exports_migrated": false, "markers": [".migrated-v2"]}
