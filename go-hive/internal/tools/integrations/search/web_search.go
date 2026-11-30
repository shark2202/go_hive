package search

// web_search: one tool over two providers. Brave is tried first in "auto" mode
// for backward compatibility; Google Custom Search is the fallback. Both
// requests run on the runtime's injectable http.Client so tests can stand in a
// fake upstream for either provider.

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"strconv"
	"strings"
	"time"
	"unicode/utf8"
)

const (
	braveSearchPath  = "/res/v1/web/search"
	googleSearchPath = "/customsearch/v1"

	searchTimeout    = 30 * time.Second
	searchMaxRetries = 3
	searchMaxQuery   = 500
)

// webSearch dispatches one query to the selected provider.
func webSearch(ctx context.Context, rt *Runtime, input map[string]any, deps Deps) (any, error) {
	query := stringArg(input, "query")
	if query == "" || utf8.RuneCountInString(query) > searchMaxQuery {
		return map[string]any{"error": "Query must be 1-500 characters"}, nil
	}
	numResults := intArg(input, "num_results", 10)
	country := strings.TrimSpace(stringArg(input, "country"))
	if country == "" {
		country = "us"
	}
	language := strings.TrimSpace(stringArg(input, "language"))
	if language == "" {
		language = "en"
	}
	provider := strings.ToLower(strings.TrimSpace(stringArg(input, "provider")))
	if provider == "" {
		provider = "auto"
	}

	braveKey := strings.TrimSpace(envValue(rt, "BRAVE_SEARCH_API_KEY"))
	googleKey := strings.TrimSpace(envValue(rt, "GOOGLE_API_KEY"))
	googleCSE := strings.TrimSpace(envValue(rt, "GOOGLE_CSE_ID"))
	braveAvailable := braveKey != ""
	googleAvailable := googleKey != "" && googleCSE != ""

	switch provider {
	case "google":
		if !googleAvailable {
			return map[string]any{
				"error": "Google credentials not configured",
				"help":  "Set GOOGLE_API_KEY and GOOGLE_CSE_ID environment variables",
			}, nil
		}
		return searchGoogle(ctx, rt, deps, query, numResults, country, language, googleKey, googleCSE)
	case "brave":
		if !braveAvailable {
			return map[string]any{
				"error": "Brave credentials not configured",
				"help":  "Set BRAVE_SEARCH_API_KEY environment variable",
			}, nil
		}
		return searchBrave(ctx, rt, deps, query, numResults, country, braveKey)
	default: // auto - Brave first for backward compatibility
		if braveAvailable {
			return searchBrave(ctx, rt, deps, query, numResults, country, braveKey)
		}
		if googleAvailable {
			return searchGoogle(ctx, rt, deps, query, numResults, country, language, googleKey, googleCSE)
		}
		return map[string]any{
			"error": "No search credentials configured",
			"help":  "Set either GOOGLE_API_KEY+GOOGLE_CSE_ID or BRAVE_SEARCH_API_KEY",
		}, nil
	}
}

// searchBrave runs one Brave Search API query.
func searchBrave(ctx context.Context, rt *Runtime, deps Deps, query string, numResults int, country, apiKey string) (any, error) {
	params := url.Values{}
	params.Set("q", query)
	count := numResults
	if count > 20 {
		count = 20
	}
	params.Set("count", strconv.Itoa(count))
	params.Set("country", country)
	base := moduleBaseURL(rt, braveSearchModuleID, "https://api.search.brave.com")
	target := base + braveSearchPath + "?" + params.Encode()

	data, status, err := searchGet(ctx, rt, deps, target, map[string]string{
		"X-Subscription-Token": apiKey,
		"Accept":               "application/json",
	})
	if err != nil {
		if ctx != nil && ctx.Err() != nil {
			return nil, ctx.Err()
		}
		return searchRequestError(err), nil
	}
	switch status {
	case http.StatusOK:
	case http.StatusUnauthorized:
		return map[string]any{"error": "Invalid Brave API key"}, nil
	case http.StatusTooManyRequests:
		return map[string]any{"error": "Brave rate limit exceeded. Try again later."}, nil
	default:
		return map[string]any{"error": fmt.Sprintf("Brave API request failed: HTTP %d", status)}, nil
	}
	if data == nil {
		return map[string]any{"error": "Search failed: invalid JSON response from Brave"}, nil
	}

	items := []any{}
	if web, ok := data["web"].(map[string]any); ok {
		if results, ok := web["results"].([]any); ok {
			items = results
		}
	}
	results := make([]map[string]any, 0, len(items))
	for _, entry := range items {
		if len(results) >= numResults {
			break
		}
		item, ok := entry.(map[string]any)
		if !ok {
			continue
		}
		results = append(results, map[string]any{
			"title":   searchText(item["title"]),
			"url":     searchText(item["url"]),
			"snippet": searchText(item["description"]),
		})
	}
	return map[string]any{
		"query":    query,
		"results":  results,
		"total":    len(results),
		"provider": "brave",
	}, nil
}

// searchGoogle runs one Google Custom Search JSON API query.
func searchGoogle(ctx context.Context, rt *Runtime, deps Deps, query string, numResults int, country, language, apiKey, cseID string) (any, error) {
	params := url.Values{}
	params.Set("key", apiKey)
	params.Set("cx", cseID)
	params.Set("q", query)
	num := numResults
	if num > 10 {
		num = 10
	}
	params.Set("num", strconv.Itoa(num))
	params.Set("lr", "lang_"+language)
	params.Set("gl", country)
	base := moduleBaseURL(rt, googleCSEModuleID, "https://www.googleapis.com")
	target := base + googleSearchPath + "?" + params.Encode()

	data, status, err := searchGet(ctx, rt, deps, target, nil)
	if err != nil {
		if ctx != nil && ctx.Err() != nil {
			return nil, ctx.Err()
		}
		return searchRequestError(err), nil
	}
	switch status {
	case http.StatusOK:
	case http.StatusUnauthorized:
		return map[string]any{"error": "Invalid Google API key"}, nil
	case http.StatusForbidden:
		return map[string]any{"error": "Google API key not authorized or quota exceeded"}, nil
	case http.StatusTooManyRequests:
		return map[string]any{"error": "Google rate limit exceeded. Try again later."}, nil
	default:
		return map[string]any{"error": fmt.Sprintf("Google API request failed: HTTP %d", status)}, nil
	}
	if data == nil {
		return map[string]any{"error": "Search failed: invalid JSON response from Google"}, nil
	}

	items, _ := data["items"].([]any)
	results := make([]map[string]any, 0, len(items))
	for _, entry := range items {
		if len(results) >= numResults {
			break
		}
		item, ok := entry.(map[string]any)
		if !ok {
			continue
		}
		results = append(results, map[string]any{
			"title":   searchText(item["title"]),
			"url":     searchText(item["link"]),
			"snippet": searchText(item["snippet"]),
		})
	}
	return map[string]any{
		"query":    query,
		"results":  results,
		"total":    len(results),
		"provider": "google",
	}, nil
}

// searchGet performs one GET with the upstream 429 retry ladder (1s, 2s, 4s)
// and returns the parsed body plus the HTTP status.
func searchGet(ctx context.Context, rt *Runtime, deps Deps, target string, headers map[string]string) (map[string]any, int, error) {
	client := httpClient(rt, searchTimeout)
	requestCtx, cancel := context.WithTimeout(ctx, searchTimeout)
	defer cancel()
	for attempt := 0; ; attempt++ {
		req, err := http.NewRequestWithContext(requestCtx, http.MethodGet, target, nil)
		if err != nil {
			return nil, 0, err
		}
		for name, value := range headers {
			req.Header.Set(name, value)
		}
		resp, err := client.Do(req)
		if err != nil {
			return nil, 0, err
		}
		raw, readErr := io.ReadAll(io.LimitReader(resp.Body, 8<<20))
		closeErr := resp.Body.Close()
		if readErr != nil {
			return nil, resp.StatusCode, readErr
		}
		if resp.StatusCode == http.StatusTooManyRequests && attempt < searchMaxRetries {
			if err := deps.Sleep(requestCtx, time.Duration(1<<uint(attempt))*time.Second); err != nil {
				return nil, resp.StatusCode, err
			}
			continue
		}
		// Retries stay keyed on the HTTP status; a close failure only surfaces
		// on the terminal response, after a successful read.
		if closeErr != nil {
			return nil, resp.StatusCode, fmt.Errorf("close search response body: %w", closeErr)
		}
		var parsed map[string]any
		if len(raw) > 0 {
			_ = json.Unmarshal(raw, &parsed)
		}
		return parsed, resp.StatusCode, nil
	}
}

// searchRequestError maps transport errors onto the upstream messages.
func searchRequestError(err error) map[string]any {
	if isTimeout(err) {
		return map[string]any{"error": "Search request timed out"}
	}
	return map[string]any{"error": "Network error: " + err.Error()}
}

// searchText renders a provider field as text.
func searchText(value any) string {
	if value == nil {
		return ""
	}
	if text, ok := value.(string); ok {
		return text
	}
	return fmt.Sprint(value)
}
