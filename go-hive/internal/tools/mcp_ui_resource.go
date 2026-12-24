package tools

import (
	"encoding/base64"
	"sync"
	"time"
)

type UIResource struct {
	URI       string
	MimeType  string
	HTML      string
	CSP       string
	Meta      map[string]any
	FetchedAt time.Time
	FromBlob  bool
}

type UIResourceCacheOptions struct {
	MaxEntries int
	TTL        time.Duration
	MaxBytes   int
}

func DefaultUIResourceCacheOptions() UIResourceCacheOptions {
	return UIResourceCacheOptions{MaxEntries: 128, TTL: 10 * time.Minute, MaxBytes: 2 << 20}
}

type uiResourceCacheEntry struct {
	resource UIResource
	expires  time.Time
}

type UIResourceCache struct {
	mu      sync.Mutex
	opts    UIResourceCacheOptions
	now     func() time.Time
	entries map[string]uiResourceCacheEntry
	order   []string
}

func NewUIResourceCache(opts UIResourceCacheOptions) *UIResourceCache {
	if opts.MaxEntries <= 0 || opts.TTL <= 0 || opts.MaxBytes <= 0 {
		opts = DefaultUIResourceCacheOptions()
	}
	return &UIResourceCache{opts: opts, now: time.Now, entries: map[string]uiResourceCacheEntry{}}
}

func cacheKey(server, uri string) string { return server + "\x00" + uri }

func (c *UIResourceCache) Get(server, uri string) (UIResource, bool) {
	c.mu.Lock()
	defer c.mu.Unlock()
	entry, ok := c.entries[cacheKey(server, uri)]
	if !ok {
		return UIResource{}, false
	}
	if !c.now().Before(entry.expires) {
		c.deleteLocked(cacheKey(server, uri))
		return UIResource{}, false
	}
	return entry.resource, true
}

func (c *UIResourceCache) Put(server, uri string, resource UIResource) {
	c.mu.Lock()
	defer c.mu.Unlock()
	key := cacheKey(server, uri)
	if _, exists := c.entries[key]; !exists {
		for len(c.order) >= c.opts.MaxEntries {
			c.deleteLocked(c.order[0])
		}
		c.order = append(c.order, key)
	}
	c.entries[key] = uiResourceCacheEntry{resource: resource, expires: c.now().Add(c.opts.TTL)}
}

func (c *UIResourceCache) Invalidate(server string) {
	c.mu.Lock()
	defer c.mu.Unlock()
	prefix := server + "\x00"
	for _, key := range append([]string(nil), c.order...) {
		if len(key) >= len(prefix) && key[:len(prefix)] == prefix {
			c.deleteLocked(key)
		}
	}
}

func (c *UIResourceCache) deleteLocked(key string) {
	delete(c.entries, key)
	for i, k := range c.order {
		if k == key {
			c.order = append(c.order[:i], c.order[i+1:]...)
			break
		}
	}
}

func (c *UIResourceCache) Len() int {
	c.mu.Lock()
	defer c.mu.Unlock()
	return len(c.entries)
}

func FetchUIResource(client MCPAppsClient, server, uri string, opts UIResourceCacheOptions) (UIResource, error) {
	if opts.MaxBytes <= 0 {
		opts = DefaultUIResourceCacheOptions()
	}
	if !IsUIResourceURI(uri) {
		return UIResource{}, &MCPAppsError{Code: "invalid_uri", Message: "not a ui:// resource: " + uri}
	}
	raw, err := client.ReadResource(uri)
	if err != nil {
		return UIResource{}, &MCPAppsError{Code: "resources/read_failed", Message: err.Error()}
	}
	content, err := DecodeUIResource(uri, raw)
	if err != nil {
		return UIResource{}, err
	}
	html := content.Text
	fromBlob := false
	if html == "" && content.Blob != "" {
		decoded, derr := base64.StdEncoding.DecodeString(content.Blob)
		if derr != nil {
			return UIResource{}, &MCPAppsError{Code: "invalid_blob", Message: "ui:// resource " + uri + " blob is not base64: " + derr.Error()}
		}
		html = string(decoded)
		fromBlob = true
	}
	if len(html) > opts.MaxBytes {
		return UIResource{}, &MCPAppsError{Code: "too_large", Message: "ui:// resource exceeds the size limit"}
	}
	return UIResource{
		URI:       content.URI,
		MimeType:  content.MimeType,
		HTML:      html,
		CSP:       ParseMCPCSP(content.Meta).BuildCSP(),
		Meta:      content.Meta,
		FetchedAt: time.Now(),
		FromBlob:  fromBlob,
	}, nil
}
