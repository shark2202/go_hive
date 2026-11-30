// Package search owns the web-search integration family end to end: the
// web_search tool (Brave Search and Google Custom Search behind one catalog),
// its catalogs, action implementation and tests.
//
// It follows the domain subpackage layout used by image, pdf, devops and the
// P2/P3 families (see docs/integrations-package-structure.md and
// docs/integrations-layout.md):
//
//   - NewRegistry builds a standalone search-only registry; Register adds the
//     tool and its implementation to a registry the root assembly already
//     owns (the root media registry also carries image_generate).
//   - The historical InstallBatch3Media facade and the media dependency/option
//     plumbing stay in the root package and forward here, so the CLI assembly
//     and the cross-tool tests are unchanged.
//   - The package imports internal/tools/integrationkit and the standard
//     library; it never imports the integrations root or internal/tools.
//   - The historical batch3Search*/batch3WebSearch* identifiers became domain
//     names on the way in. The model-facing surface (name, description, JSON
//     schema) and the returned payload are unchanged and are frozen by the
//     catalog digest test.
//
// Deliberate limits:
//   - "auto" keeps the historical order: Brave first, Google Custom Search as
//     the fallback.
//   - Every request runs through Runtime.HTTP, so each action is exercisable
//     against an httptest server with WithBaseURL.
//   - The 429 retry ladder (1s, 2s, 4s) is exposed as Deps.Sleep so tests
//     exercise the retry path without waiting.
package search
