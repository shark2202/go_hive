// Package proptest runs property checks over generated inputs. Every ForAll
// call drives the property from a deterministic seed, reports the seed and the
// shrunk minimal input on failure, and is the shared engine for the bug-derived
// property tests (docs/bug-property-matrix.md).
package proptest
