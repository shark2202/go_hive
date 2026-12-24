// Package mcpappsandbox serves the MCP Apps sandbox proxy document from a
// dedicated origin. The document itself is sandbox.html; this file owns the
// listener and the response headers that make the sandbox origin inert.
//
// Why a second origin: spec 2026-01-26 requires web hosts to wrap every
// View in a sandbox proxy on an origin different from the host's
// (INV-MCPAPP-12). A different port on the same loopback interface is a
// different origin, which is what the auto-configured listener uses.
package mcpappsandbox

import (
	"context"
	_ "embed"
	"errors"
	"fmt"
	"net"
	"net/http"
	"net/url"
	"strings"
	"time"
)

//go:embed sandbox.html
var sandboxHTML string

const Path = "/mcp-apps-sandbox.html"

const sandboxCSP = "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; " +
	"img-src 'none'; connect-src 'none'; frame-src 'self' blob: data:; object-src 'none'; " +
	"base-uri 'none'; form-action 'none'; frame-ancestors *"

func Handler() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("GET "+Path, func(w http.ResponseWriter, r *http.Request) {
		h := w.Header()
		h.Set("Content-Type", "text/html; charset=utf-8")
		h.Set("Content-Security-Policy", sandboxCSP)
		h.Set("X-Content-Type-Options", "nosniff")
		h.Set("Referrer-Policy", "no-referrer")
		h.Set("Cache-Control", "no-store")
		h.Set("Cross-Origin-Resource-Policy", "cross-origin")
		// The proxy document is meant to be framed by the host only; the
		// host origin is passed by the loader. Until then any ancestor is
		// allowed because the document itself carries no data.
		_, _ = w.Write([]byte(sandboxHTML))
	})
	mux.HandleFunc("GET /healthz", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/plain; charset=utf-8")
		w.Header().Set("Cache-Control", "no-store")
		_, _ = w.Write([]byte("ok"))
	})
	return mux
}

type Server struct {
	Origin   string
	listener net.Listener
	server   *http.Server
}

func Listen(origin string) (*Server, error) {
	parsed, err := url.Parse(origin)
	if err != nil {
		return nil, fmt.Errorf("mcp apps sandbox origin %q: %w", origin, err)
	}
	if parsed.Scheme != "http" && parsed.Scheme != "https" {
		return nil, fmt.Errorf("mcp apps sandbox origin %q must be http(s)", origin)
	}
	host := parsed.Hostname()
	if host == "" || host == "0.0.0.0" || host == "::" {
		// The sandbox must be a different origin, and binding it on every
		// interface would expose the proxy document to the network; the
		host = "127.0.0.1"
	}
	port := parsed.Port()
	if port == "" || port == "0" {
		port = "0"
	}
	listener, err := net.Listen("tcp", net.JoinHostPort(host, port))
	if err != nil {
		return nil, fmt.Errorf("mcp apps sandbox listener: %w", err)
	}
	scheme := parsed.Scheme
	origin = scheme + "://" + listener.Addr().String()
	return &Server{
		Origin:   origin,
		listener: listener,
		server: &http.Server{
			Handler:           Handler(),
			ReadHeaderTimeout: 10 * time.Second,
			IdleTimeout:       120 * time.Second,
			MaxHeaderBytes:    1 << 16,
		},
	}, nil
}

func (s *Server) Serve(ctx context.Context) error {
	errCh := make(chan error, 1)
	go func() { errCh <- s.server.Serve(s.listener) }()
	select {
	case err := <-errCh:
		if errors.Is(err, http.ErrServerClosed) {
			return nil
		}
		return err
	case <-ctx.Done():
		return s.Close()
	}
}

func (s *Server) Close() error {
	if s == nil || s.server == nil {
		return nil
	}
	return s.server.Close()
}

func OriginEqualsHost(sandbox, host string) bool {
	norm := func(o string) string {
		o = strings.TrimSpace(strings.TrimRight(strings.ToLower(o), "/"))
		if strings.HasPrefix(o, "http://") {
			o = strings.TrimPrefix(o, "http://")
			if !strings.Contains(o, ":") {
				o += ":80"
			}
		} else if strings.HasPrefix(o, "https://") {
			o = strings.TrimPrefix(o, "https://")
			if !strings.Contains(o, ":") {
				o += ":443"
			}
		}
		return o
	}
	return norm(sandbox) == norm(host)
}
