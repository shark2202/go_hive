package search

// Catalog: web_search, one action, with the upstream parameter list and
// defaults. The literal is unchanged from the pre-move root package so the
// model-facing surface stays byte-identical (frozen by digest_test.go).

// webSearchTool declares web_search.
func webSearchTool() *Tool {
	return &Tool{
		ID:          "web_search_tool",
		Name:        "web_search",
		DisplayName: "Web Search",
		Summary:     "Search the web with Brave Search or Google Custom Search.",
		Actions: []Action{
			{
				Name:     "web_search",
				Summary:  "Search the web for information. \"auto\" prefers Brave, then falls back to Google Custom Search.",
				Source:   "web_search_tool/web_search_tool.py",
				Required: []string{"query"},
				Params: map[string]any{
					"query":       param("string"),
					"num_results": paramDefault("integer", 10),
					"country":     paramDefault("string", "us"),
					"language":    paramDefault("string", "en"),
					"provider":    paramEnumDefault("string", "auto", []string{"auto", "google", "brave"}),
				},
			},
		},
	}
}
