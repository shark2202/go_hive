# Integration runtime parity — bounded 7-action slice (2026-11-30)

- Result: **7 aligned / 0 diff / 0 blocked** across 7 dual-run cases
- Outside the slice: `runtime_behavior=not_computed` for 858 of 865 provider tools
- Transport: loopback `http.server` fixture only; no real credentials, no external network
- Credentials: synthetic `*_runtime_parity` values only; no live token is read or sent
- Basis: `go_hive/docs/integration-contract-parity.json` (sha256 `ae40301f7b6f9b74cc1439259fa8c256a52fcf917e85fcd26a5c882dd9d1c651`)

## Scope boundary

Only the 7 actions below have runtime evidence. Every other provider tool keeps `runtime_behavior=not_computed`; a contract-aligned row or a shared provider does not imply runtime equivalence for the actions outside this slice.

Invocation layer: tool implementation; transport: shared loopback fixture server per case; credentials: synthetic test values only. Excluded: MCP/JSON-schema validation; model-facing tool wrapping and serialization; real provider side effects and pagination beyond the fixture; credential refresh, OAuth and account-alias resolution.

| Provider | Provider tools | Computed action(s) | Not computed |
| --- | ---: | --- | ---: |
| `airtable_tool` | 9 | `airtable_delete_records`, `airtable_list_records`, `airtable_search_records` | 6 |
| `github_tool` | 19 | `github_get_repo` | 18 |
| `google_maps_tool` | 6 | `maps_geocode` | 5 |
| `notion_tool` | 13 | `notion_search` | 12 |
| `slack_tool` | 51 | `slack_send_message` | 50 |

## Cases

| Case | Provider action | Status | Request | Differences |
| --- | --- | --- | --- | ---: |
| `github-get-repo` | `github_tool:github_get_repo` | **aligned** | `GET /repos/acme/widgets` | 0 |
| `slack-send-message` | `slack_tool:slack_send_message` | **aligned** | `POST /chat.postMessage` | 0 |
| `notion-search` | `notion_tool:notion_search` | **aligned** | `POST /v1/search` | 0 |
| `airtable-list-records` | `airtable_tool:airtable_list_records` | **aligned** | `GET /v0/appParity/Tasks` | 0 |
| `airtable-search-records` | `airtable_tool:airtable_search_records` | **aligned** | `GET /v0/appParity/Tasks` | 0 |
| `airtable-delete-records` | `airtable_tool:airtable_delete_records` | **aligned** | `DELETE /v0/appParity/Tasks` | 0 |
| `maps-geocode` | `google_maps_tool:maps_geocode` | **aligned** | `GET /geocode/json` | 0 |

## Per-case evidence

### `github-get-repo` — aligned

- Python reference: `aden_tools.tools.github_tool.github_tool:github_get_repo`
- Go binding: `github_tool:github_get_repo`
- Contract basis: `github_tool:github_get_repo` status `contract_aligned`, `runtime_behavior=not_computed` before this slice
- Input: `{"owner": "acme", "repo": "widgets"}`
- Fixture: HTTP 404 `{"documentation_url": "https://docs.github.com/rest/repos/repos#get-a-repository", "message": "Not Found"}`
- Headers compared: `authorization`, `accept`, `x-github-api-version`, `content-type`
- Fixture transport: `http://127.0.0.1:ephemeral` (loopback only, shared by both sides)

Python request:

```json
[
 {
  "body": null,
  "headers": {
   "accept": "application/vnd.github+json",
   "authorization": "Bearer ghp_runtime_parity",
   "content-type": null,
   "x-github-api-version": "2022-11-28"
  },
  "method": "GET",
  "path": "/repos/acme/widgets",
  "query": {}
 }
]
```

Go request:

```json
[
 {
  "body": null,
  "headers": {
   "accept": "application/vnd.github+json",
   "authorization": "Bearer ghp_runtime_parity",
   "content-type": null,
   "x-github-api-version": "2022-11-28"
  },
  "method": "GET",
  "path": "/repos/acme/widgets",
  "query": {}
 }
]
```

Python result:

```json
{
 "error": "Resource not found"
}
```

Go result:

```json
{
 "error": "Resource not found"
}
```

Request comparison: `aligned`

| Check | Match | Python | Go |
| --- | --- | --- | --- |
| `request_count` | yes | `1` | `1` |
| `request[0].method` | yes | `"GET"` | `"GET"` |
| `request[0].path` | yes | `"/repos/acme/widgets"` | `"/repos/acme/widgets"` |
| `request[0].query` | yes | `{}` | `{}` |
| `request[0].headers` | yes | `{"accept": "application/vnd.github+json", "authorization": "Bearer ghp_runtime_parity", "content-type": null, "x-github-api-version": "2022-11-28"}` | `{"accept": "application/vnd.github+json", "authorization": "Bearer ghp_runtime_parity", "content-type": null, "x-github-api-version": "2022-11-28"}` |
| `request[0].body` | yes | `null` | `null` |

Outcome comparison: `aligned`

| Check | Match | Python | Go |
| --- | --- | --- | --- |
| `http_status` | yes | `404` | `404` |
| `result` | yes | `{"error": "Resource not found"}` | `{"error": "Resource not found"}` |
| `error` | yes | `"Resource not found"` | `"Resource not found"` |

Note: GitHub error path: both sides map HTTP 404 to {"error": "Resource not found"}.

### `slack-send-message` — aligned

- Python reference: `aden_tools.tools.slack_tool.slack_tool:slack_send_message`
- Go binding: `slack_tool:slack_send_message`
- Contract basis: `slack_tool:slack_send_message` status `contract_aligned`, `runtime_behavior=not_computed` before this slice
- Input: `{"channel": "C123", "text": "Hello from parity"}`
- Fixture: HTTP 200 `{"channel": "C123", "message": {"bot_id": "B1", "text": "Hello from parity", "user": "U123"}, "ok": true, "ts": "1234567890.123456"}`
- Headers compared: `authorization`, `content-type`
- Fixture transport: `http://127.0.0.1:ephemeral` (loopback only, shared by both sides)

Python request:

```json
[
 {
  "body": {
   "channel": "C123",
   "text": "Hello from parity"
  },
  "headers": {
   "authorization": "Bearer xoxb-runtime-parity",
   "content-type": "application/json; charset=utf-8"
  },
  "method": "POST",
  "path": "/chat.postMessage",
  "query": {}
 }
]
```

Go request:

```json
[
 {
  "body": {
   "channel": "C123",
   "text": "Hello from parity"
  },
  "headers": {
   "authorization": "Bearer xoxb-runtime-parity",
   "content-type": "application/json; charset=utf-8"
  },
  "method": "POST",
  "path": "/chat.postMessage",
  "query": {}
 }
]
```

Python result:

```json
{
 "channel": "C123",
 "message": {
  "bot_id": "B1",
  "text": "Hello from parity",
  "user": "U123"
 },
 "success": true,
 "ts": "1234567890.123456"
}
```

Go result:

```json
{
 "channel": "C123",
 "message": {
  "bot_id": "B1",
  "text": "Hello from parity",
  "user": "U123"
 },
 "success": true,
 "ts": "1234567890.123456"
}
```

Request comparison: `aligned`

| Check | Match | Python | Go |
| --- | --- | --- | --- |
| `request_count` | yes | `1` | `1` |
| `request[0].method` | yes | `"POST"` | `"POST"` |
| `request[0].path` | yes | `"/chat.postMessage"` | `"/chat.postMessage"` |
| `request[0].query` | yes | `{}` | `{}` |
| `request[0].headers` | yes | `{"authorization": "Bearer xoxb-runtime-parity", "content-type": "application/json; charset=utf-8"}` | `{"authorization": "Bearer xoxb-runtime-parity", "content-type": "application/json; charset=utf-8"}` |
| `request[0].body` | yes | `{"channel": "C123", "text": "Hello from parity"}` | `{"channel": "C123", "text": "Hello from parity"}` |

Outcome comparison: `aligned`

| Check | Match | Python | Go |
| --- | --- | --- | --- |
| `http_status` | yes | `200` | `200` |
| `result` | yes | `{"channel": "C123", "message": {"bot_id": "B1", "text": "Hello from parity", "user": "U123"}, "success": true, "ts": "1234567890.123456"}` | `{"channel": "C123", "message": {"bot_id": "B1", "text": "Hello from parity", "user": "U123"}, "success": true, "ts": "1234567890.123456"}` |
| `error` | yes | `null` | `null` |

Note: Slack projection: both sides return {success, channel, ts, message}, not the raw envelope.

### `notion-search` — aligned

- Python reference: `aden_tools.tools.notion_tool.notion_tool:notion_search`
- Go binding: `notion_tool:notion_search`
- Contract basis: `notion_tool:notion_search` status `contract_aligned`, `runtime_behavior=not_computed` before this slice
- Input: `{"filter_type": "page", "page_size": 25, "query": "Roadmap"}`
- Fixture: HTTP 200 `{"has_more": false, "object": "list", "results": [{"created_time": "2026-01-01T00:00:00.000Z", "id": "page-1", "last_edited_time": "2026-01-02T00:00:00.000Z", "object": "page", "properties": {"Name": {"title": [{"text": {"content": "Roadmap"}, "type": "text"}], "type": "title"}}, "url": "https://www.notion.so/page-1"}, {"created_time": "2026-01-03T00:00:00.000Z", "id": "db-1", "last_edited_time": "2026-01-04T00:00:00.000Z", "object": "database", "title": [{"text": {"content": "Projects"}, "type": "text"}], "url": "https://www.notion.so/db-1"}]}`
- Headers compared: `authorization`, `notion-version`, `content-type`
- Fixture transport: `http://127.0.0.1:ephemeral` (loopback only, shared by both sides)

Python request:

```json
[
 {
  "body": {
   "filter": {
    "property": "object",
    "value": "page"
   },
   "page_size": 25,
   "query": "Roadmap"
  },
  "headers": {
   "authorization": "Bearer secret_runtime_parity",
   "content-type": "application/json",
   "notion-version": "2022-06-28"
  },
  "method": "POST",
  "path": "/v1/search",
  "query": {}
 }
]
```

Go request:

```json
[
 {
  "body": {
   "filter": {
    "property": "object",
    "value": "page"
   },
   "page_size": 25,
   "query": "Roadmap"
  },
  "headers": {
   "authorization": "Bearer secret_runtime_parity",
   "content-type": "application/json",
   "notion-version": "2022-06-28"
  },
  "method": "POST",
  "path": "/v1/search",
  "query": {}
 }
]
```

Python result:

```json
{
 "count": 2,
 "has_more": false,
 "results": [
  {
   "created_time": "2026-01-01T00:00:00.000Z",
   "id": "page-1",
   "last_edited_time": "2026-01-02T00:00:00.000Z",
   "object": "page",
   "title": "Roadmap",
   "url": "https://www.notion.so/page-1"
  },
  {
   "created_time": "2026-01-03T00:00:00.000Z",
   "id": "db-1",
   "last_edited_time": "2026-01-04T00:00:00.000Z",
   "object": "database",
   "title": "Projects",
   "url": "https://www.notion.so/db-1"
  }
 ]
}
```

Go result:

```json
{
 "count": 2,
 "has_more": false,
 "results": [
  {
   "created_time": "2026-01-01T00:00:00.000Z",
   "id": "page-1",
   "last_edited_time": "2026-01-02T00:00:00.000Z",
   "object": "page",
   "title": "Roadmap",
   "url": "https://www.notion.so/page-1"
  },
  {
   "created_time": "2026-01-03T00:00:00.000Z",
   "id": "db-1",
   "last_edited_time": "2026-01-04T00:00:00.000Z",
   "object": "database",
   "title": "Projects",
   "url": "https://www.notion.so/db-1"
  }
 ]
}
```

Request comparison: `aligned`

| Check | Match | Python | Go |
| --- | --- | --- | --- |
| `request_count` | yes | `1` | `1` |
| `request[0].method` | yes | `"POST"` | `"POST"` |
| `request[0].path` | yes | `"/v1/search"` | `"/v1/search"` |
| `request[0].query` | yes | `{}` | `{}` |
| `request[0].headers` | yes | `{"authorization": "Bearer secret_runtime_parity", "content-type": "application/json", "notion-version": "2022-06-28"}` | `{"authorization": "Bearer secret_runtime_parity", "content-type": "application/json", "notion-version": "2022-06-28"}` |
| `request[0].body` | yes | `{"filter": {"property": "object", "value": "page"}, "page_size": 25, "query": "Roadmap"}` | `{"filter": {"property": "object", "value": "page"}, "page_size": 25, "query": "Roadmap"}` |

Outcome comparison: `aligned`

| Check | Match | Python | Go |
| --- | --- | --- | --- |
| `http_status` | yes | `200` | `200` |
| `result` | yes | `{"count": 2, "has_more": false, "results": [{"created_time": "2026-01-01T00:00:00.000Z", "id": "page-1", "last_edited_time": "2026-01-02T00:00:00.000Z", "object": "page", "title": "Roadmap", "url": "https://www.notion.so/page-1"}, {"created_time": "2026-01-03T00:00:00.000Z", "id": "db-1", "last_edited_time": "2026-01-04T00:00:00.000Z", "object": "database", "title": "Projects", "url": "https://www.notion.so/db-1"}]}` | `{"count": 2, "has_more": false, "results": [{"created_time": "2026-01-01T00:00:00.000Z", "id": "page-1", "last_edited_time": "2026-01-02T00:00:00.000Z", "object": "page", "title": "Roadmap", "url": "https://www.notion.so/page-1"}, {"created_time": "2026-01-03T00:00:00.000Z", "id": "db-1", "last_edited_time": "2026-01-04T00:00:00.000Z", "object": "database", "title": "Projects", "url": "https://www.notion.so/db-1"}]}` |
| `error` | yes | `null` | `null` |

Note: Notion projects page and database titles differently; the fixture covers both branches.

### `airtable-list-records` — aligned

- Python reference: `aden_tools.tools.airtable_tool.airtable_tool:airtable_list_records`
- Go binding: `airtable_tool:airtable_list_records`
- Contract basis: `airtable_tool:airtable_list_records` status `contract_aligned`, `runtime_behavior=not_computed` before this slice
- Input: `{"base_id": "appParity", "filter_formula": "{Status}='Active'", "max_records": 2, "sort_direction": "asc", "sort_field": "Name", "table_name": "Tasks"}`
- Fixture: HTTP 200 `{"records": [{"createdTime": "2026-01-01T00:00:00.000Z", "fields": {"Name": "Project Alpha", "Status": "Active"}, "id": "rec1"}, {"createdTime": "2026-01-02T00:00:00.000Z", "fields": {"Name": "Project Beta", "Status": "Active"}, "id": "rec2"}]}`
- Headers compared: `authorization`, `content-type`
- Fixture transport: `http://127.0.0.1:ephemeral` (loopback only, shared by both sides)

Python request:

```json
[
 {
  "body": null,
  "headers": {
   "authorization": "Bearer pat_runtime_parity",
   "content-type": "application/json"
  },
  "method": "GET",
  "path": "/v0/appParity/Tasks",
  "query": {
   "filterByFormula": [
    "{Status}='Active'"
   ],
   "maxRecords": [
    "2"
   ],
   "sort[0][direction]": [
    "asc"
   ],
   "sort[0][field]": [
    "Name"
   ]
  }
 }
]
```

Go request:

```json
[
 {
  "body": null,
  "headers": {
   "authorization": "Bearer pat_runtime_parity",
   "content-type": "application/json"
  },
  "method": "GET",
  "path": "/v0/appParity/Tasks",
  "query": {
   "filterByFormula": [
    "{Status}='Active'"
   ],
   "maxRecords": [
    "2"
   ],
   "sort[0][direction]": [
    "asc"
   ],
   "sort[0][field]": [
    "Name"
   ]
  }
 }
]
```

Python result:

```json
{
 "count": 2,
 "records": [
  {
   "created_time": "2026-01-01T00:00:00.000Z",
   "fields": {
    "Name": "Project Alpha",
    "Status": "Active"
   },
   "id": "rec1"
  },
  {
   "created_time": "2026-01-02T00:00:00.000Z",
   "fields": {
    "Name": "Project Beta",
    "Status": "Active"
   },
   "id": "rec2"
  }
 ]
}
```

Go result:

```json
{
 "count": 2,
 "records": [
  {
   "created_time": "2026-01-01T00:00:00.000Z",
   "fields": {
    "Name": "Project Alpha",
    "Status": "Active"
   },
   "id": "rec1"
  },
  {
   "created_time": "2026-01-02T00:00:00.000Z",
   "fields": {
    "Name": "Project Beta",
    "Status": "Active"
   },
   "id": "rec2"
  }
 ]
}
```

Request comparison: `aligned`

| Check | Match | Python | Go |
| --- | --- | --- | --- |
| `request_count` | yes | `1` | `1` |
| `request[0].method` | yes | `"GET"` | `"GET"` |
| `request[0].path` | yes | `"/v0/appParity/Tasks"` | `"/v0/appParity/Tasks"` |
| `request[0].query` | yes | `{"filterByFormula": ["{Status}='Active'"], "maxRecords": ["2"], "sort[0][direction]": ["asc"], "sort[0][field]": ["Name"]}` | `{"filterByFormula": ["{Status}='Active'"], "maxRecords": ["2"], "sort[0][direction]": ["asc"], "sort[0][field]": ["Name"]}` |
| `request[0].headers` | yes | `{"authorization": "Bearer pat_runtime_parity", "content-type": "application/json"}` | `{"authorization": "Bearer pat_runtime_parity", "content-type": "application/json"}` |
| `request[0].body` | yes | `null` | `null` |

Outcome comparison: `aligned`

| Check | Match | Python | Go |
| --- | --- | --- | --- |
| `http_status` | yes | `200` | `200` |
| `result` | yes | `{"count": 2, "records": [{"created_time": "2026-01-01T00:00:00.000Z", "fields": {"Name": "Project Alpha", "Status": "Active"}, "id": "rec1"}, {"created_time": "2026-01-02T00:00:00.000Z", "fields": {"Name": "Project Beta", "Status": "Active"}, "id": "rec2"}]}` | `{"count": 2, "records": [{"created_time": "2026-01-01T00:00:00.000Z", "fields": {"Name": "Project Alpha", "Status": "Active"}, "id": "rec1"}, {"created_time": "2026-01-02T00:00:00.000Z", "fields": {"Name": "Project Beta", "Status": "Active"}, "id": "rec2"}]}` |
| `error` | yes | `null` | `null` |

Note: No offset in the fixture: the Go pagination walk is a documented extension and is not exercised here.

### `airtable-search-records` — aligned

- Python reference: `aden_tools.tools.airtable_tool.airtable_tool:airtable_search_records`
- Go binding: `airtable_tool:airtable_search_records`
- Contract basis: `airtable_tool:airtable_search_records` status `contract_aligned`, `runtime_behavior=not_computed` before this slice
- Input: `{"base_id": "appParity", "field_name": "Name", "max_records": 2, "search_value": "Project \"Alpha\"", "table_name": "Tasks"}`
- Fixture: HTTP 200 `{"records": [{"createdTime": "2026-01-01T00:00:00.000Z", "fields": {"Name": "Project \"Alpha\"", "Status": "Active"}, "id": "rec1"}]}`
- Headers compared: `authorization`, `content-type`
- Fixture transport: `http://127.0.0.1:ephemeral` (loopback only, shared by both sides)

Python request:

```json
[
 {
  "body": null,
  "headers": {
   "authorization": "Bearer pat_runtime_parity",
   "content-type": "application/json"
  },
  "method": "GET",
  "path": "/v0/appParity/Tasks",
  "query": {
   "filterByFormula": [
    "FIND(LOWER(\"Project \\\"Alpha\\\"\"), LOWER({Name}))"
   ],
   "maxRecords": [
    "2"
   ]
  }
 }
]
```

Go request:

```json
[
 {
  "body": null,
  "headers": {
   "authorization": "Bearer pat_runtime_parity",
   "content-type": "application/json"
  },
  "method": "GET",
  "path": "/v0/appParity/Tasks",
  "query": {
   "filterByFormula": [
    "FIND(LOWER(\"Project \\\"Alpha\\\"\"), LOWER({Name}))"
   ],
   "maxRecords": [
    "2"
   ]
  }
 }
]
```

Python result:

```json
{
 "count": 1,
 "records": [
  {
   "created_time": "2026-01-01T00:00:00.000Z",
   "fields": {
    "Name": "Project \"Alpha\"",
    "Status": "Active"
   },
   "id": "rec1"
  }
 ]
}
```

Go result:

```json
{
 "count": 1,
 "records": [
  {
   "created_time": "2026-01-01T00:00:00.000Z",
   "fields": {
    "Name": "Project \"Alpha\"",
    "Status": "Active"
   },
   "id": "rec1"
  }
 ]
}
```

Request comparison: `aligned`

| Check | Match | Python | Go |
| --- | --- | --- | --- |
| `request_count` | yes | `1` | `1` |
| `request[0].method` | yes | `"GET"` | `"GET"` |
| `request[0].path` | yes | `"/v0/appParity/Tasks"` | `"/v0/appParity/Tasks"` |
| `request[0].query` | yes | `{"filterByFormula": ["FIND(LOWER(\"Project \\\"Alpha\\\"\"), LOWER({Name}))"], "maxRecords": ["2"]}` | `{"filterByFormula": ["FIND(LOWER(\"Project \\\"Alpha\\\"\"), LOWER({Name}))"], "maxRecords": ["2"]}` |
| `request[0].headers` | yes | `{"authorization": "Bearer pat_runtime_parity", "content-type": "application/json"}` | `{"authorization": "Bearer pat_runtime_parity", "content-type": "application/json"}` |
| `request[0].body` | yes | `null` | `null` |

Outcome comparison: `aligned`

| Check | Match | Python | Go |
| --- | --- | --- | --- |
| `http_status` | yes | `200` | `200` |
| `result` | yes | `{"count": 1, "records": [{"created_time": "2026-01-01T00:00:00.000Z", "fields": {"Name": "Project \"Alpha\"", "Status": "Active"}, "id": "rec1"}]}` | `{"count": 1, "records": [{"created_time": "2026-01-01T00:00:00.000Z", "fields": {"Name": "Project \"Alpha\"", "Status": "Active"}, "id": "rec1"}]}` |
| `error` | yes | `null` | `null` |

Note: Search query: both sides send FIND(LOWER("..."), LOWER({Name})) with embedded double quotes escaped, and maxRecords as a string, in the GET query string.

### `airtable-delete-records` — aligned

- Python reference: `aden_tools.tools.airtable_tool.airtable_tool:airtable_delete_records`
- Go binding: `airtable_tool:airtable_delete_records`
- Contract basis: `airtable_tool:airtable_delete_records` status `contract_aligned`, `runtime_behavior=not_computed` before this slice
- Input: `{"base_id": "appParity", "record_ids": " rec1, rec2 ", "table_name": "Tasks"}`
- Fixture: HTTP 200 `{"records": [{"deleted": true, "id": "rec1"}, {"deleted": true, "id": "rec2"}]}`
- Headers compared: `authorization`, `content-type`
- Fixture transport: `http://127.0.0.1:ephemeral` (loopback only, shared by both sides)

Python request:

```json
[
 {
  "body": null,
  "headers": {
   "authorization": "Bearer pat_runtime_parity",
   "content-type": "application/json"
  },
  "method": "DELETE",
  "path": "/v0/appParity/Tasks",
  "query": {
   "records[]": [
    "rec1",
    "rec2"
   ]
  }
 }
]
```

Go request:

```json
[
 {
  "body": null,
  "headers": {
   "authorization": "Bearer pat_runtime_parity",
   "content-type": "application/json"
  },
  "method": "DELETE",
  "path": "/v0/appParity/Tasks",
  "query": {
   "records[]": [
    "rec1",
    "rec2"
   ]
  }
 }
]
```

Python result:

```json
{
 "count": 2,
 "deleted_ids": [
  "rec1",
  "rec2"
 ],
 "result": "deleted"
}
```

Go result:

```json
{
 "count": 2,
 "deleted_ids": [
  "rec1",
  "rec2"
 ],
 "result": "deleted"
}
```

Request comparison: `aligned`

| Check | Match | Python | Go |
| --- | --- | --- | --- |
| `request_count` | yes | `1` | `1` |
| `request[0].method` | yes | `"DELETE"` | `"DELETE"` |
| `request[0].path` | yes | `"/v0/appParity/Tasks"` | `"/v0/appParity/Tasks"` |
| `request[0].query` | yes | `{"records[]": ["rec1", "rec2"]}` | `{"records[]": ["rec1", "rec2"]}` |
| `request[0].headers` | yes | `{"authorization": "Bearer pat_runtime_parity", "content-type": "application/json"}` | `{"authorization": "Bearer pat_runtime_parity", "content-type": "application/json"}` |
| `request[0].body` | yes | `null` | `null` |

Outcome comparison: `aligned`

| Check | Match | Python | Go |
| --- | --- | --- | --- |
| `http_status` | yes | `200` | `200` |
| `result` | yes | `{"count": 2, "deleted_ids": ["rec1", "rec2"], "result": "deleted"}` | `{"count": 2, "deleted_ids": ["rec1", "rec2"], "result": "deleted"}` |
| `error` | yes | `null` | `null` |

Note: record_ids is comma-split and each id is trimmed; both sides send repeated records[] query parameters, never one comma-joined value.

### `maps-geocode` — aligned

- Python reference: `aden_tools.tools.google_maps_tool.google_maps_tool:maps_geocode`
- Go binding: `google_maps_tool:maps_geocode`
- Contract basis: `google_maps_tool:maps_geocode` status `contract_aligned`, `runtime_behavior=not_computed` before this slice
- Input: `{"address": "1600 Amphitheatre Parkway, Mountain View, CA", "language": "en"}`
- Fixture: HTTP 200 `{"results": [{"address_components": [{"long_name": "1600", "short_name": "1600", "types": ["street_number"]}], "formatted_address": "1600 Amphitheatre Pkwy, Mountain View, CA 94043, USA", "geometry": {"location": {"lat": 37.422, "lng": -122.0841}, "location_type": "ROOFTOP"}, "place_id": "ChIJ2eUgeAK6j4ARbn5u_wAGqWA", "types": ["street_address"]}], "status": "OK"}`
- Headers compared: `authorization`, `content-type`
- Fixture transport: `http://127.0.0.1:ephemeral` (loopback only, shared by both sides)

Python request:

```json
[
 {
  "body": null,
  "headers": {
   "authorization": null,
   "content-type": null
  },
  "method": "GET",
  "path": "/geocode/json",
  "query": {
   "address": [
    "1600 Amphitheatre Parkway, Mountain View, CA"
   ],
   "key": [
    "maps_runtime_parity"
   ],
   "language": [
    "en"
   ]
  }
 }
]
```

Go request:

```json
[
 {
  "body": null,
  "headers": {
   "authorization": null,
   "content-type": null
  },
  "method": "GET",
  "path": "/geocode/json",
  "query": {
   "address": [
    "1600 Amphitheatre Parkway, Mountain View, CA"
   ],
   "key": [
    "maps_runtime_parity"
   ],
   "language": [
    "en"
   ]
  }
 }
]
```

Python result:

```json
{
 "query": "1600 Amphitheatre Parkway, Mountain View, CA",
 "results": [
  {
   "address_components": [
    {
     "long_name": "1600",
     "short_name": "1600",
     "types": [
      "street_number"
     ]
    }
   ],
   "formatted_address": "1600 Amphitheatre Pkwy, Mountain View, CA 94043, USA",
   "location": {
    "lat": 37.422,
    "lng": -122.0841
   },
   "location_type": "ROOFTOP",
   "place_id": "ChIJ2eUgeAK6j4ARbn5u_wAGqWA",
   "types": [
    "street_address"
   ]
  }
 ],
 "total": 1
}
```

Go result:

```json
{
 "query": "1600 Amphitheatre Parkway, Mountain View, CA",
 "results": [
  {
   "address_components": [
    {
     "long_name": "1600",
     "short_name": "1600",
     "types": [
      "street_number"
     ]
    }
   ],
   "formatted_address": "1600 Amphitheatre Pkwy, Mountain View, CA 94043, USA",
   "location": {
    "lat": 37.422,
    "lng": -122.0841
   },
   "location_type": "ROOFTOP",
   "place_id": "ChIJ2eUgeAK6j4ARbn5u_wAGqWA",
   "types": [
    "street_address"
   ]
  }
 ],
 "total": 1
}
```

Request comparison: `aligned`

| Check | Match | Python | Go |
| --- | --- | --- | --- |
| `request_count` | yes | `1` | `1` |
| `request[0].method` | yes | `"GET"` | `"GET"` |
| `request[0].path` | yes | `"/geocode/json"` | `"/geocode/json"` |
| `request[0].query` | yes | `{"address": ["1600 Amphitheatre Parkway, Mountain View, CA"], "key": ["maps_runtime_parity"], "language": ["en"]}` | `{"address": ["1600 Amphitheatre Parkway, Mountain View, CA"], "key": ["maps_runtime_parity"], "language": ["en"]}` |
| `request[0].headers` | yes | `{"authorization": null, "content-type": null}` | `{"authorization": null, "content-type": null}` |
| `request[0].body` | yes | `null` | `null` |

Outcome comparison: `aligned`

| Check | Match | Python | Go |
| --- | --- | --- | --- |
| `http_status` | yes | `200` | `200` |
| `result` | yes | `{"query": "1600 Amphitheatre Parkway, Mountain View, CA", "results": [{"address_components": [{"long_name": "1600", "short_name": "1600", "types": ["street_number"]}], "formatted_address": "1600 Amphitheatre Pkwy, Mountain View, CA 94043, USA", "location": {"lat": 37.422, "lng": -122.0841}, "location_type": "ROOFTOP", "place_id": "ChIJ2eUgeAK6j4ARbn5u_wAGqWA", "types": ["street_address"]}], "total": 1}` | `{"query": "1600 Amphitheatre Parkway, Mountain View, CA", "results": [{"address_components": [{"long_name": "1600", "short_name": "1600", "types": ["street_number"]}], "formatted_address": "1600 Amphitheatre Pkwy, Mountain View, CA 94043, USA", "location": {"lat": 37.422, "lng": -122.0841}, "location_type": "ROOFTOP", "place_id": "ChIJ2eUgeAK6j4ARbn5u_wAGqWA", "types": ["street_address"]}], "total": 1}` |
| `error` | yes | `null` | `null` |

Note: Google Maps authenticates with the query key, so auth headers are expected to be absent on both sides.

## Residual differences

None in the 7-action slice.

## Reproduce

```bash
uv run --no-project python3 go_hive/scripts/gen_integration_runtime_parity.py
uv run --no-project python3 go_hive/scripts/gen_integration_runtime_parity.py --check
uv run --no-project python3 go_hive/scripts/test_gen_integration_runtime_parity.py
```

The harness is idempotent: fixed fixtures, sorted JSON keys, no timestamps, and a fresh ephemeral loopback port per side per case. `--check` rebuilds the probe, reruns all 7 cases and fails on drift, an unclassified/duplicate case, a blocked case, or a stale artifact.
