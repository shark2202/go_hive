package integrations

import (
	"net/http"
	"strconv"
	"strings"
)

func githubSpecs() map[string]RestSpec {
	// GitHub list endpoints advertise the follow-up page as a Link header
	// (rel="next"). The walk is wired only where the upstream tool exposes a
	// page parameter (issues / pull requests / stargazers), i.e. where the
	// model could reach the same pages through repeated upstream calls.
	linkPagination := func() *PaginationSpec { return &PaginationSpec{LinkHeader: true} }
	return map[string]RestSpec{
		"github_get_repo":            {Method: http.MethodGet, Path: "/repos/{owner}/{repo}"},
		"github_search_repos":        {Method: http.MethodGet, Path: "/search/repositories", Rename: map[string]string{"query": "q", "limit": "per_page"}},
		"github_list_issues":         {Method: http.MethodGet, Path: "/repos/{owner}/{repo}/issues", Rename: map[string]string{"limit": "per_page"}, Pagination: linkPagination()},
		"github_get_issue":           {Method: http.MethodGet, Path: "/repos/{owner}/{repo}/issues/{issue_number}"},
		"github_create_issue":        {Method: http.MethodPost, Path: "/repos/{owner}/{repo}/issues"},
		"github_update_issue":        {Method: http.MethodPatch, Path: "/repos/{owner}/{repo}/issues/{issue_number}"},
		"github_list_pull_requests":  {Method: http.MethodGet, Path: "/repos/{owner}/{repo}/pulls", Rename: map[string]string{"limit": "per_page"}, Pagination: linkPagination()},
		"github_get_pull_request":    {Method: http.MethodGet, Path: "/repos/{owner}/{repo}/pulls/{pull_number}"},
		"github_create_pull_request": {Method: http.MethodPost, Path: "/repos/{owner}/{repo}/pulls"},
		"github_search_code":         {Method: http.MethodGet, Path: "/search/code", Rename: map[string]string{"query": "q", "limit": "per_page"}},
		"github_list_branches":       {Method: http.MethodGet, Path: "/repos/{owner}/{repo}/branches", Rename: map[string]string{"limit": "per_page"}},
		"github_get_branch":          {Method: http.MethodGet, Path: "/repos/{owner}/{repo}/branches/{branch}"},
		"github_list_stargazers":     {Method: http.MethodGet, Path: "/repos/{owner}/{repo}/stargazers", Rename: map[string]string{"limit": "per_page"}, Pagination: linkPagination()},
		"github_get_user_profile":    {Method: http.MethodGet, Path: "/users/{username}"},
		"github_list_commits":        {Method: http.MethodGet, Path: "/repos/{owner}/{repo}/commits", Rename: map[string]string{"limit": "per_page"}},
		"github_create_release":      {Method: http.MethodPost, Path: "/repos/{owner}/{repo}/releases"},
	}
}

func telegramSpecs() map[string]RestSpec {
	routes := map[string]string{
		"telegram_send_message":          "sendMessage",
		"telegram_send_document":         "sendDocument",
		"telegram_edit_message":          "editMessageText",
		"telegram_delete_message":        "deleteMessage",
		"telegram_forward_message":       "forwardMessage",
		"telegram_send_photo":            "sendPhoto",
		"telegram_send_chat_action":      "sendChatAction",
		"telegram_get_chat":              "getChat",
		"telegram_pin_message":           "pinChatMessage",
		"telegram_unpin_message":         "unpinChatMessage",
		"telegram_get_chat_member_count": "getChatMemberCount",
		"telegram_send_video":            "sendVideo",
		"telegram_set_chat_description":  "setChatDescription",
	}
	specs := make(map[string]RestSpec, len(routes))
	for action, method := range routes {
		specs[action] = RestSpec{
			Method: http.MethodPost,
			Path:   "/" + method,
		}
	}
	return withShapes(specs, telegramShapes())
}

func trelloSpecs() map[string]RestSpec {
	return map[string]RestSpec{
		"trello_list_boards": {Method: http.MethodGet, Path: "/members/{member_id}/boards"},
		"trello_get_member":  {Method: http.MethodGet, Path: "/members/{member_id}"},
		"trello_list_lists":  {Method: http.MethodGet, Path: "/boards/{board_id}/lists"},
		"trello_list_cards":  {Method: http.MethodGet, Path: "/lists/{list_id}/cards"},
		"trello_create_card": {
			Method: http.MethodPost, Path: "/cards",
			Rename: map[string]string{"list_id": "idList", "id_members": "idMembers", "id_labels": "idLabels"},
		},
		"trello_move_card": {
			Method: http.MethodPut, Path: "/cards/{card_id}",
			Rename: map[string]string{"list_id": "idList"},
		},
		"trello_update_card": {
			Method: http.MethodPut, Path: "/cards/{card_id}",
			Rename: map[string]string{"list_id": "idList"},
		},
		"trello_add_comment": {
			Method: http.MethodPost, Path: "/cards/{card_id}/actions/comments",
			Rename: map[string]string{"text": "text"},
		},
		"trello_add_attachment": {
			Method: http.MethodPost, Path: "/cards/{card_id}/attachments",
			Rename: map[string]string{"attachment_url": "url"},
		},
		"trello_get_card":    {Method: http.MethodGet, Path: "/cards/{card_id}"},
		"trello_create_list": {Method: http.MethodPost, Path: "/lists", Rename: map[string]string{"board_id": "idBoard"}},
		"trello_search_cards": {
			Method: http.MethodGet, Path: "/search",
			Rename: map[string]string{"query": "query", "board_id": "idBoards", "limit": "cards_limit"},
		},
	}
}

// airtableListQuery mirrors airtable_list_records' conditional parameter
// construction: maxRecords is always sent, while filterByFormula, the sort
// pair, and the fields indexes are added only when the caller supplied a
// value, exactly like the upstream Python helper.
func airtableListQuery(input map[string]any) map[string]any {
	params := map[string]any{"maxRecords": strconv.Itoa(intArg(input, "max_records", 100))}
	if value := stringArg(input, "filter_formula"); value != "" {
		params["filterByFormula"] = value
	}
	if value := stringArg(input, "sort_field"); value != "" {
		params["sort[0][field]"] = value
		params["sort[0][direction]"] = stringArg(input, "sort_direction")
	}
	if value := stringArg(input, "fields"); value != "" {
		for index, field := range strings.Split(value, ",") {
			params["fields["+strconv.Itoa(index)+"]"] = strings.TrimSpace(field)
		}
	}
	if offset := stringArg(input, "offset"); offset != "" {
		// The cursor is a Go-side pagination extension, not part of the
		// upstream one-page helper.
		params["offset"] = offset
	}
	return params
}

// airtableDeleteQuery mirrors airtable_delete_records: record_ids is a
// comma-separated list whose trimmed, non-empty entries are sent as repeated
// records[] parameters, never as one joined value.
func airtableDeleteQuery(input map[string]any) map[string]any {
	raw := stringArg(input, "record_ids")
	ids := make([]string, 0, strings.Count(raw, ",")+1)
	for _, id := range strings.Split(raw, ",") {
		if trimmed := strings.TrimSpace(id); trimmed != "" {
			ids = append(ids, trimmed)
		}
	}
	return map[string]any{"records[]": ids}
}

// airtableSearchQuery mirrors airtable_search_records: the FIND(LOWER(...))
// formula escapes embedded double quotes and maxRecords is always a string.
func airtableSearchQuery(input map[string]any) map[string]any {
	field := stringArg(input, "field_name")
	value := stringArg(input, "search_value")
	if field == "" || value == "" {
		return nil
	}
	escaped := strings.ReplaceAll(value, `"`, `\"`)
	return map[string]any{
		"filterByFormula": `FIND(LOWER("` + escaped + `"), LOWER({` + field + `}))`,
		"maxRecords":      strconv.Itoa(intArg(input, "max_records", 100)),
	}
}

func airtableSpecs() map[string]RestSpec {
	return map[string]RestSpec{
		// Airtable returns at most 100 records per call and reports a
		// follow-up `offset`. Go's declarative walk merges the pages and
		// returns the upstream {count, records} projection of the merged set;
		// following offset is a documented Go-side extension.
		"airtable_list_records": {
			Method: http.MethodGet, Path: "/{base_id}/{table_name}",
			QueryFields: airtableListQuery,
			Pagination: &PaginationSpec{
				ItemsPath:      "records",
				NextCursorPath: "offset",
				CursorParam:    "offset",
			},
		},
		"airtable_get_record":      {Method: http.MethodGet, Path: "/{base_id}/{table_name}/{record_id}"},
		"airtable_create_records":  {Method: http.MethodPost, Path: "/{base_id}/{table_name}", JSONParams: []string{"records"}},
		"airtable_update_records":  {Method: http.MethodPatch, Path: "/{base_id}/{table_name}", JSONParams: []string{"records"}},
		"airtable_list_bases":      {Method: http.MethodGet, Path: "/meta/bases"},
		"airtable_get_base_schema": {Method: http.MethodGet, Path: "/meta/bases/{base_id}/tables"},
		"airtable_delete_records": {
			Method:      http.MethodDelete,
			Path:        "/{base_id}/{table_name}",
			QueryFields: airtableDeleteQuery,
		},
		"airtable_search_records": {
			Method:      http.MethodGet,
			Path:        "/{base_id}/{table_name}",
			QueryFields: airtableSearchQuery,
		},
		"airtable_list_collaborators": {Method: http.MethodGet, Path: "/meta/bases/{base_id}/collaborators"},
	}
}
