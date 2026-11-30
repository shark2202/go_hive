package cli

import "testing"

// Parity-exempt: framework/utils/text.py has no Python test for humanize_slug; pins str.title()'s digit-to-letter word boundary, which humanizeColonyName previously missed.
func TestHumanizeColonyNameMatchesPythonTitle(t *testing.T) {
	cases := []struct {
		slug string
		want string
	}{
		{"09_hubspot_parteners", "09 Hubspot Parteners"},
		{"2fa_rollout", "2Fa Rollout"},
		{"team_2alpha", "Team 2Alpha"},
		{"abc1def", "Abc1Def"},
		{"forked", "Forked"},
		{"queen_technology", "Queen Technology"},
		{"already_Titled", "Already Titled"},
	}
	for _, tc := range cases {
		t.Run(tc.slug, func(t *testing.T) {
			if got := humanizeColonyName(tc.slug); got != tc.want {
				t.Fatalf("humanizeColonyName(%q) = %q, want %q", tc.slug, got, tc.want)
			}
		})
	}
}
