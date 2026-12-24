package proptest

import (
	"fmt"
	"math"
	"strings"
)

const asciiPool = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-."

var stringTokens = []string{
	"..", ".", "/", "\\", "%2e", "%2E", "~", "$(", "`", "'", "\"", ";", "|", "&&",
	"\x00", "\n", "\r", "\t", " ", ":", "*", "?", "[", "]", "{", "}", "<", ">",
	"-", "--", "@", "#", "%", "^", "(", ")", "=", "+", ",",
	"中", "文", "（", "）", "\u202e", "é", "🐝",
}

var (
	pathPrefixes   = []string{"", "", "", "/", "\\", "./", "../", "~/"}
	pathSegments   = []string{"a", "b", "dir", "..", ".", "...", "", ".hidden", `..\`, "x y", "中文", "%2e%2e", "$HOME", "--"}
	pathSeparators = []string{"/", "/", `\\`, "/"}
)

// Bool draws a boolean, shrinking toward false.
func (g *Gen) Bool() bool {
	v := g.rng.next()&1 == 1
	return g.record("bool", v, shrinkBool).(bool)
}

func shrinkBool(v any) []any {
	if v.(bool) {
		return []any{false}
	}
	return nil
}

// Int draws an int over the whole range, shrinking toward zero.
func (g *Gen) Int() int {
	x := g.rng.next()
	v := int(uint32(x&0xFFFFFFFF)) - int(uint32((x>>32)&0xFFFFFFFF))
	return g.record("int", v, func(a any) []any { return shrinkToward(a.(int), 0, math.MinInt) }).(int)
}

// IntRange draws an int in [lo, hi], shrinking toward lo.
func (g *Gen) IntRange(lo, hi int) int {
	if hi < lo {
		panic(fmt.Sprintf("proptest: IntRange lo %d > hi %d", lo, hi))
	}
	v := lo + g.rng.intn(hi-lo+1)
	kind := fmt.Sprintf("int:%d:%d", lo, hi)
	return g.record(kind, v, func(a any) []any { return shrinkToward(a.(int), lo, lo) }).(int)
}

func shrinkToward(v, target, min int) []any {
	var out []any
	add := func(c int) {
		if c != v && c >= min {
			out = append(out, c)
		}
	}
	add(target)
	add(target + (v-target)/2)
	if v > target {
		add(v - 1)
	} else if v < target {
		add(v + 1)
	}
	return out
}

// String draws a short adversarial string mixing ASCII, path and shell
// metacharacters, control bytes, NUL, non-ASCII letters, emoji and random runes.
func (g *Gen) String() string {
	var b strings.Builder
	n := g.rng.intn(13)
	for i := 0; i < n; i++ {
		switch g.rng.intn(10) {
		case 0, 1:
			b.WriteString(stringTokens[g.rng.intn(len(stringTokens))])
		case 2:
			b.WriteRune(randomRune(g.rng))
		default:
			b.WriteByte(asciiPool[g.rng.intn(len(asciiPool))])
		}
	}
	v := b.String()
	return g.record("string", v, shrinkString).(string)
}

func randomRune(r *rng) rune {
	code := r.intn(0x110000)
	if code >= 0xD800 && code <= 0xDFFF {
		return 0xFFFD
	}
	return rune(code & 0x10FFFF)
}

// StringOf draws at most maxLen runes taken from charset.
func (g *Gen) StringOf(charset string, maxLen int) string {
	runes := []rune(charset)
	if len(runes) == 0 {
		panic("proptest: StringOf needs a non-empty charset")
	}
	n := g.rng.intn(maxLen + 1)
	var b strings.Builder
	for i := 0; i < n; i++ {
		b.WriteRune(runes[g.rng.intn(len(runes))])
	}
	v := b.String()
	return g.record("stringof", v, shrinkString).(string)
}

// Bytes draws up to max arbitrary bytes, shrinking toward fewer and zero bytes.
func (g *Gen) Bytes(max int) []byte {
	b := make([]byte, g.rng.intn(max+1))
	for i := range b {
		b[i] = byte(g.rng.next() & 0xff)
	}
	return g.record("bytes", b, shrinkBytes).([]byte)
}

// OneOf draws one of values, shrinking toward values[0]: list the most
// canonical value first.
func (g *Gen) OneOf(values ...string) string {
	if len(values) == 0 {
		panic("proptest: OneOf needs at least one value")
	}
	return values[g.IntRange(0, len(values)-1)]
}

// Strings draws up to maxCount adversarial strings.
func (g *Gen) Strings(maxCount int) []string {
	n := g.IntRange(0, maxCount)
	out := make([]string, 0, n)
	for i := 0; i < n; i++ {
		out = append(out, g.String())
	}
	return out
}

// Path draws a path-like string assembled from prefixes, dot segments,
// separators and percent-encoded dots, shrinking toward a plain relative path.
func (g *Gen) Path() string {
	var b strings.Builder
	b.WriteString(g.OneOf(pathPrefixes...))
	n := g.IntRange(0, 5)
	for i := 0; i < n; i++ {
		b.WriteString(g.OneOf(pathSegments...))
		if i+1 < n {
			b.WriteString(g.OneOf(pathSeparators...))
		}
	}
	return b.String()
}

// Shuffle applies a Fisher-Yates permutation; it records nothing to shrink.
func (g *Gen) Shuffle(n int, swap func(i, j int)) {
	for i := n - 1; i > 0; i-- {
		swap(i, g.rng.intn(i+1))
	}
}

func shrinkString(v any) []any {
	s := v.(string)
	if s == "" {
		return nil
	}
	runes := []rune(s)
	out := []any{""}
	if len(runes) > 1 {
		out = append(out, string(runes[:len(runes)/2]), string(runes[len(runes)/2:]))
	}
	if len(runes) <= 32 {
		for i := range runes {
			out = append(out, string(runes[:i])+string(runes[i+1:]))
		}
	}
	if len(runes) <= 16 {
		for i, r := range runes {
			if r != 'a' {
				out = append(out, string(runes[:i])+"a"+string(runes[i+1:]))
			}
		}
	}
	return out
}

func shrinkBytes(v any) []any {
	b := v.([]byte)
	if len(b) == 0 {
		return nil
	}
	out := []any{[]byte{}}
	if len(b) > 1 {
		out = append(out, b[:len(b)/2], b[len(b)/2:])
	}
	if len(b) <= 32 {
		for i := range b {
			out = append(out, append(append([]byte{}, b[:i]...), b[i+1:]...))
			if b[i] != 0 {
				zeroed := append([]byte{}, b...)
				zeroed[i] = 0
				out = append(out, zeroed)
			}
		}
	}
	return out
}
