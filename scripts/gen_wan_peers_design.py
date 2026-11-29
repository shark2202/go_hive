#!/usr/bin/env python3
"""Generate the go_hive WAN peer rendezvous + relay + delegated discovery design chain.

The DATA object is the source of truth. Outputs:
  - go_hive/docs/wan-peers-design.html
  - go_hive/docs/wan-peers-design.json

This is a design artifact. It does not claim that any WAN peer route or relay
exists at HEAD. The LAN-only design remains in gen_lan_pipes_design.py and is
deliberately not changed by this document.
"""

from __future__ import annotations

import argparse
import html
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
OUT_HTML = REPO / "go_hive" / "docs" / "wan-peers-design.html"
OUT_JSON = REPO / "go_hive" / "docs" / "wan-peers-design.json"
ESC = lambda value: html.escape(str(value), quote=True)


DATA = {
    "schema_version": 1,
    "feature": "wan-peers",
    "status": "design",
    "decision": (
        "Add a separate WAN peer profile: a public Hive node can run a "
        "rendezvous + relay hub on the same hive serve origin, while NAT leaves "
        "only make outbound HTTPS connections. Discovery may use an optional "
        "DNS-like delegated zone tree, but the data plane is a bounded, "
        "same-group relay with an offline mailbox, not an open forwarding "
        "network. The LAN five-key profile stays unchanged and the feature is "
        "off by default."
    ),
    "goal_beyond_request": (
        "Let A (public) and B/C/D (behind NAT) discover, pair and exchange "
        "queen mail without giving every leaf a public inbound port. A is both "
        "the rendezvous and the relay/mailbox; identity stays end-to-end and "
        "the relay does not get to impersonate a queen."
    ),
    "feasibility": {
        "verdict": "可行，但必须把发现、配对和投递拆开；A 不能只做目录。",
        "why": (
            "UDP multicast cannot cross the public internet and NAT leaves "
            "cannot accept inbound connections. A public hub can solve both "
            "only if it also relays or stores mail. The hard parts are identity "
            "pinning, bounded relay, NAT/failure handling and abuse controls, "
            "not the socket."
        ),
        "reusable_parts": [
            "The existing queen mail engine supplies thread sessions, reply watchers, max_depth, daily_limit and mail.jsonl audit.",
            "The LAN design's ed25519 identity, group proof and signed announce patterns remain useful for WAN registration.",
            "The existing hive serve HTTP listener can host /peer/v1/hub/* on its current origin and port; 8788 is only a deployment example.",
            "A relay can use HTTPS request/response plus an outbound inbox poll; no new raw TCP protocol is required.",
        ],
        "not_portable": [
            "UDP multicast and TTL=1 are LAN-only; public discovery needs registration or a delegated directory.",
            "A group key is admission material, not a public-network bearer secret; it must not be uploaded or logged.",
            "B/C/D cannot be dialed inbound behind NAT; a directory-only hub produces discovery without delivery.",
            "An open relay or unlimited DNS-like cascade would create abuse, loops and unbounded trust.",
        ],
    },
    "problem": {
        "statement": (
            "Queen mail is local to one serve process. A public node can reach "
            "the internet, but B/C/D behind NAT cannot accept inbound HTTPS. "
            "There is no registration, delegated namespace, relay inbox or "
            "cross-hub path that would let B/C discover and write to each other."
        ),
        "user_value": [
            "A single public A can make B/C/D addressable without giving each leaf a public port.",
            "Leaf configuration stays small: hub URL, group id, group key env; no manual peer roster.",
            "Remote queens still use the three-level address (the peer segment is the public-key fingerprint) and the async queen mail reply path.",
            "The feature is opt-in and has no effect on the LAN profile or the frozen 1.0 surface.",
        ],
        "why_not_now": (
            "This is a Go-only extension. It must not be mixed into the LAN "
            "five-key schema: public exposure, relay storage and delegated "
            "discovery have different trust and operational requirements."
        ),
    },
    "non_goals": [
        "Do not add remote session create/chat/events/delete or a /peer/v1/sessions route.",
        "Do not expose colony workers, task queues or tool permissions to a peer.",
        "Do not make the hub an open relay; only same-group destinations are allowed.",
        "Do not require a manually maintained peers list on leaves.",
        "Do not implement unbounded DNS-like recursion or unlimited relay hops.",
        "Do not reuse HIVE_DESKTOP_TOKEN or browser session cookies as peer credentials.",
        "Do not use a group key as a public bearer secret or put it in URLs, logs or announce bodies.",
    ],
    "assumptions": [
        "A has a reachable public port or a reverse proxy that terminates TLS.",
        "B/C/D may initiate outbound HTTPS but have no inbound port.",
        "The operator accepts A as a trusted or semi-trusted hub; if A is untrusted, letters are end-to-end encrypted.",
        "The existing queen mail engine remains the only mail engine.",
        "This document is design-only; internal/lanpeer and WAN routes do not exist at HEAD.",
    ],
    "protocol": {
        "name": "Hive WAN peer hub",
        "transport": "HTTPS/JSON over TCP on the hive serve origin; leaves poll an outbound inbox for relayed mail",
        "discovery": "Signed HTTPS registration plus optional delegated zone tree; UDP multicast is not used on WAN",
        "auth": "Group proof admission plus per-node ed25519 identity, TLS, replay protection and pinned keys",
        "scope": "Same-group queen mail only; one public hub or a bounded two-level hub hierarchy; no remote sessions",
        "relay": "Bounded same-group relay with offline mailbox; no open forwarding trees",
        "same_origin": "The hub routes live under /peer/v1/hub/* on the existing hive serve listener; the request/TLS origin is used, with no separate public-URL config and no hardcoded port",
    },
    "requirements": [
        {
            "id": "R1",
            "priority": "P0",
            "statement": "Keep the WAN feature opt-in and separate: peer_hub and wan_peers are disabled by default; the LAN five-key schema, default model tools and the frozen 1.0 surface do not change.",
            "acceptance": "With both profiles absent or disabled, no /peer/v1/hub/* route, listener or default tool exists; the existing LAN design and tests remain unchanged.",
            "traces": ["D1", "A1"],
        },
        {
            "id": "R2",
            "priority": "P0",
            "statement": "Limit the WAN peer surface to queen mail. Do not add remote session control, colony/worker control or a second execution engine.",
            "acceptance": "Only registration, peer listing, pairing, relay and inbox routes exist; /peer/v1/sessions returns 404; no remote session is created.",
            "traces": ["D1", "A2"],
        },
        {
            "id": "R3",
            "priority": "P0",
            "statement": "A public hub must provide both rendezvous and relay/mailbox. B/C/D behind NAT must work with outbound connections only.",
            "acceptance": "B/C/D with no inbound port can register, discover and exchange mail through A; no leaf listener is required; a directory-only hub fails the delivery test.",
            "traces": ["D2", "D8", "A3"],
        },
        {
            "id": "R4",
            "priority": "P0",
            "statement": "Reuse the hive serve origin and port: serve /peer/v1/hub/* on the existing HTTP listener; infer scheme/host/port from the request and TLS (only trusted proxy headers may override it); never hardcode 8788 and do not add a public-URL key.",
            "acceptance": "The hub works on 8787, 8788, or 443 behind a proxy; peer routes resolve before the SPA fallback; the signed peer record uses the inferred origin, not a configured public URL or a constant.",
            "traces": ["D2", "D11", "A4"],
        },
        {
            "id": "R5",
            "priority": "P0",
            "statement": "Register with group_id, ed25519 public key, group_proof, timestamp, TTL and signature. Do not introduce a separate identity field or upload the raw group key; the peer fingerprint is derived from the public key.",
            "acceptance": "A missing or expired proof, a bad signature, a replayed timestamp or a wrong group is rejected and audited without logging the key or letter body; no separate identity key is required.",
            "traces": ["D3", "D4", "A5"],
        },
        {
            "id": "R6",
            "priority": "P0",
            "statement": "Pair through a relayed challenge-response. The hub may forward the handshake but cannot impersonate either node; pin the peer key and quarantine a changed key.",
            "acceptance": "B and C can pair while both are behind NAT; a malicious A cannot produce a valid C signature; a changed key is quarantined instead of silently replacing the pin.",
            "traces": ["D4", "D6", "A6"],
        },
        {
            "id": "R7",
            "priority": "P0",
            "statement": "Relay only same-group destinations. Carry letter_id, trace_id, hops, from/to peer and queen, expiry and signature; deduplicate by letter_id; keep relay hops bounded.",
            "acceptance": "A duplicate letter is delivered once; a cross-group destination is 403; a hop beyond the fixed limit is rejected and audited; no automatic forwarding to a third peer.",
            "traces": ["D7", "D9", "A7"],
        },
        {
            "id": "R8",
            "priority": "P1",
            "statement": "Support optional DNS-like delegated discovery: root zone -> region zone -> node records; signed referrals, TTL cache and a fixed max resolve depth.",
            "acceptance": "B resolves C through A; A returns either an authoritative record or a signed referral; the client verifies the chain, caches until TTL, and stops at max depth.",
            "traces": ["D5", "A8"],
        },
        {
            "id": "R9",
            "priority": "P1",
            "statement": "Allow more than one hub: a leaf has a primary and optional fallback hubs; cached records let existing peers continue when the root or a hub is unavailable.",
            "acceptance": "With A down, B uses a fallback or cache; existing paired peers keep working; new discovery fails closed with a typed error; no silent fallback to a local lookup.",
            "traces": ["D5", "D10", "A9"],
        },
        {
            "id": "R10",
            "priority": "P0",
            "statement": "Harden the public surface: TLS, no desktop token, group isolation, rate limits, replay protection, no open relay, and end-to-end encryption when the hub is not trusted with letter bodies.",
            "acceptance": "Plain HTTP peer URLs are refused unless an explicit loopback test exception applies; an open relay request is denied; rate limits return 429; logs contain no group key, token or body; an E2E ciphertext test passes.",
            "traces": ["D12", "A10"],
        },
        {
            "id": "R11",
            "priority": "P0",
            "statement": "Separate configuration: peer_hub for a public hub, wan_peers for a leaf, lan_peers unchanged. Leaves configure a hub URL, not a manual peers roster; unknown keys fail startup.",
            "acceptance": "The LAN five-key document remains true; a leaf with hub_url, group_id and group_key_env works with no peers list; an unknown peer_hub/wan_peers key is rejected.",
            "traces": ["D11", "A11"],
        },
        {
            "id": "R12",
            "priority": "P1",
            "statement": "Make the design executable: real two-hub E2E, idempotency, expiry, failover and abuse tests, plus audit counters and a generated --check artifact.",
            "acceptance": "A real serve A plus two NAT-simulated leaves passes register/pair/send/reply; duplicate/expired/cross-group cases fail closed; the generated HTML/JSON passes --check.",
            "traces": ["D12", "A12"],
        },
    ],
    "options": [
        {
            "id": "O1",
            "name": "Public hub: rendezvous + relay + mailbox on the hive serve origin",
            "verdict": "chosen",
            "reason": "Only option that works for outbound-only NAT leaves without giving each node a public port; reuses the existing listener and queen mail engine.",
        },
        {
            "id": "O2",
            "name": "Rendezvous-only directory (no relay)",
            "verdict": "deferred",
            "reason": "Solves discovery but not delivery for B/C/D; would require every leaf to have a public endpoint or a separate VPN.",
        },
        {
            "id": "O3",
            "name": "Full-mesh TCP hole punching",
            "verdict": "deferred",
            "reason": "Unreliable across NATs and adds a large connection-management surface; relay is the predictable v1 path.",
        },
        {
            "id": "O4",
            "name": "DNS-like delegated zone tree for discovery",
            "verdict": "chosen",
            "reason": "Useful at multi-region scale; keep it optional and bounded, and do not make relay follow every delegation level.",
        },
        {
            "id": "O5",
            "name": "Overlay VPN (WireGuard/Tailscale) instead",
            "verdict": "separate",
            "reason": "A good small-scale alternative, but an overlay is an external dependency and not a Hive-native federation surface.",
        },
    ],
    "design": {
        "D1": {
            "title": "Two profiles, LAN untouched",
            "text": "peer_hub is the public hub profile; wan_peers is the leaf profile. lan_peers, its five keys, UDP multicast and its private-LAN scope remain unchanged. No default model tool is added.",
        },
        "D2": {
            "title": "Same-origin hub routes",
            "text": "Serve /peer/v1/hub/register, /peers, /pair, /relay and /inbox on the existing hive serve listener. Register the peer routes before the SPA fallback. The origin comes from the actual request/TLS (trusted proxy headers only); there is no public-URL key and 8788 is not a protocol constant.",
        },
        "D3": {
            "title": "Registration and heartbeat",
            "text": "A leaf posts a signed record on startup and refreshes it before TTL. The hub keeps presence and capabilities, and expires stale records without deleting the pinned identity. A NAT leaf has no inbound endpoint; it collects relayed mail through its outbound poll.",
        },
        "D4": {
            "title": "Identity and trust",
            "text": "Each node has an ed25519 key; its peer fingerprint is derived from that key, not from a separate configured or generated identity. Registration carries a group proof derived from group_key_env, not the key itself. TLS protects transport; the peer key is pinned; key changes are quarantined.",
        },
        "D5": {
            "title": "Delegated discovery",
            "text": "An optional zone tree: root delegates group/region zones, a region delegates node records. Records and referrals are signed. Clients verify the chain, cache by TTL and stop at max_resolve_depth.",
        },
        "D6": {
            "title": "Pairing proxy",
            "text": "The hub forwards a challenge and response between leaves; each party signs with its own key. The hub can refuse to carry the exchange but cannot forge a signature or replace a pinned key.",
        },
        "D7": {
            "title": "Bounded relay envelope",
            "text": "The relay carries letter_id, trace_id, hops, group_id, from/to peer and queen, reply_to, expiry, text and signature. letter_id is idempotent; cross-group and over-hop requests fail closed.",
        },
        "D8": {
            "title": "Offline mailbox",
            "text": "When a leaf is offline, the hub stores the letter for a fixed TTL and the leaf collects it over an outbound poll. Quotas are per sender and per group; bodies are not logged.",
        },
        "D9": {
            "title": "Hub-to-hub relay",
            "text": "For multi-region, public hubs may relay to each other. Use a same-group allowlist, trace/hop limits, loop detection and an audit row per hop; do not build an open forwarding tree.",
        },
        "D10": {
            "title": "NAT and failover",
            "text": "Leaves only dial out; the hub cannot dial in. Use exponential retry for transient 5xx/timeout, a fallback hub list, cached records and a typed error when discovery is unavailable. No hole punching in v1.",
        },
        "D11": {
            "title": "Configuration contract",
            "text": "peer_hub and wan_peers are separate sections. Leaves need hub_url, group_id and group_key_env; no peers list. The hub adds relay and an optional parent_url; there is no public-URL or node-id key. Unknown keys fail startup.",
        },
        "D12": {
            "title": "Security and operations",
            "text": "TLS, group proof, ed25519, replay protection, rate limits, no desktop token, no open relay and no body logging. If the hub is not trusted with content, letters are encrypted end-to-end and the hub forwards ciphertext only.",
        },
    },
    "protocol_contract": {
        "topology": "A (public hub + relay) <- outbound HTTPS - B/C/D (NAT leaves)\nA <-> A2 (public region hubs, optional hub-to-hub relay)\nRoot zone (optional) --signed referral--> region zones\n\nB -> A: register / peers / pair / relay\nA -> C: queued delivery over C's outbound inbox poll\nC -> A -> B: reply",
        "routes": [
            "POST /peer/v1/hub/register — signed registration and heartbeat",
            "GET  /peer/v1/hub/peers — same-group peer records or a signed referral",
            "POST /peer/v1/hub/pair — relayed challenge-response",
            "POST /peer/v1/hub/relay — same-group mail relay",
            "GET  /peer/v1/hub/inbox — leaf outbound poll for queued mail",
            "GET  /peer/v1/hub/health — public liveness, no secrets",
        ],
        "sequence": [
            "A starts with peer_hub.enabled and a group key env; it exposes TLS + /peer/v1/hub/* on its existing serve origin and infers its own origin from the request.",
            "B/C/D start with wan_peers.hub_url, group_id and group_key_env; each has an ed25519 key and a derived peer fingerprint, with no separate identity field.",
            "Each leaf registers a signed record; A verifies group proof, timestamp, signature and TTL, then stores presence.",
            "B asks A for C; A returns C's signed record or a signed referral; B verifies the chain and pins C's key.",
            "B and C run a challenge-response through A; A forwards but cannot sign for either node.",
            "B sends a letter to A; A checks same-group, letter_id, hops and quota; C collects it over its outbound inbox poll.",
            "C replies through A; the existing queen mail thread and reply watcher remain authoritative.",
        ],
        "registration": {
            "proto": "hive-wan-peer/1",
            "group_id": "office-lan-2026",
            "public_key": "ed25519:...",
            "group_proof": "hmac-sha256:...",
            "issued_at": "2026-11-25T00:00:00Z",
            "expires_at": "2026-11-25T00:02:00Z",
            "signature": "ed25519:...",
        },
        "peer_record": {
            "group_id": "office-lan-2026",
            "peer_fingerprint": "sha256:...",
            "public_key": "ed25519:...",
            "queens": [{"id": "queen_b@sha256:...@office-lan-2026", "name": "B", "title": "Ops"}],
            "relay_via": "sha256:...",
            "expires_at": "2026-11-25T00:02:00Z",
            "zone_signature": "ed25519:...",
        },
        "relay_envelope": {
            "letter_id": "letter_...",
            "trace_id": "trace_...",
            "group_id": "office-lan-2026",
            "from_peer": "hive-office-b",
            "from_queen": "queen_b",
            "to_peer": "hive-office-c",
            "to_queen": "queen_c",
            "reply_to": "queen_b@hive-office-b@office-lan-2026",
            "hops": 1,
            "expires_at": "2026-11-26T00:00:00Z",
            "text": "...",
            "signature": "ed25519:...",
        },
        "notes": [
            "The hub infers its origin from the request/TLS; 8788 is only an example.",
            "A hub is not trusted for identity; signatures and pinned keys are.",
            "If A is not trusted for content, text is an E2E ciphertext blob.",
        ],
    },
    "config_contract": {
        "config": "configuration.json + group key env",
        "status": "design; not implemented",
        "authority": "hub operator writes peer_hub; leaf operator writes wan_peers; group key stays in env",
        "reload": "restart or explicit reload; relay changes take effect only after the listener is rebuilt",
        "fields": [
            {"name": "peer_hub.enabled", "required": "hub: yes", "meaning": "Opt in to the public hub routes; default false."},
            {"name": "peer_hub.group_id", "required": "hub: yes", "meaning": "Group whose registrations and relays are accepted."},
            {"name": "peer_hub.group_key_env", "required": "hub: yes", "meaning": "Env var holding the group key; the raw key is never uploaded."},
            {"name": "peer_hub.relay", "required": "hub: yes", "meaning": "Enable relay + mailbox; false makes discovery only and fails the NAT delivery requirement."},
            {"name": "peer_hub.parent_url", "required": "hub: optional", "meaning": "Parent zone for delegated discovery; omit for a standalone hub."},
            {"name": "wan_peers.enabled", "required": "leaf: yes", "meaning": "Opt in to leaf registration and outbound inbox polling."},
            {"name": "wan_peers.hub_url", "required": "leaf: yes when enabled", "meaning": "Public hub origin, e.g. https://a.example or https://a.example:8787."},
            {"name": "wan_peers.fallback_hubs", "required": "leaf: no", "meaning": "Ordered fallback hub URLs for discovery/failover."},
            {"name": "wan_peers.group_id", "required": "leaf: yes", "meaning": "Group to join; must match the hub."},
            {"name": "wan_peers.group_key_env", "required": "leaf: yes", "meaning": "Env var holding the group key; never written to configuration.json."},
        ],
        "sample": {
            "peer_hub": {
                "enabled": True,
                "group_id": "office-lan-2026",
                "group_key_env": "HIVE_PEER_GROUP_KEY",
                "relay": True,
            },
            "wan_peers": {
                "enabled": True,
                "hub_url": "https://a.example",
                "fallback_hubs": [],
                "group_id": "office-lan-2026",
                "group_key_env": "HIVE_PEER_GROUP_KEY",
            },
        },
    },
    "limits": {
        "max_resolve_depth": "3 (root -> region -> node; no unbounded recursion)",
        "max_relay_hops": "4 (mail forwarding, not DNS depth)",
        "letter_size": "32 KiB",
        "mailbox_ttl": "24h",
        "record_ttl": "120s",
        "heartbeat": "30s",
        "per_sender_daily": "50 letters/day",
        "registration_rate": "60 requests/min/group",
        "inbox_poll": "leaf-initiated; 10s long poll or 30s interval",
        "body_logging": "off; audit records identifiers and outcome only",
    },
    "failure_modes": [
        {"case": "A is down", "result": "Leaf uses fallback hub or cached records; existing peers continue; new discovery returns a typed unavailable error."},
        {"case": "B/C both behind NAT and direct fails", "result": "Relay through A; no hole punching in v1."},
        {"case": "Registration proof/signature invalid", "result": "401/403; no record stored; audit without key or body."},
        {"case": "Record expired", "result": "Leaf re-registers; stale record is not used for a new pin."},
        {"case": "Duplicate letter_id", "result": "Idempotent success; one delivery; no duplicate audit delivery row."},
        {"case": "Cross-group destination", "result": "403; no relay; no directory disclosure."},
        {"case": "Hop limit exceeded", "result": "Reject and audit; no forwarding."},
        {"case": "Hub is untrusted for content", "result": "E2E ciphertext only; hub stores/forwards opaque bytes."},
        {"case": "Plain HTTP hub URL", "result": "Refuse startup or reject requests; loopback test exception only."},
        {"case": "Rate limit exceeded", "result": "429 with retry-after; no queue amplification."},
    ],
    "acceptance": [
        {"id": "A1", "test": "TestWANProfilesDefaultOff", "pass": "No hub routes, no listener and no default tool when peer_hub/wan_peers are absent; LAN tests unchanged."},
        {"id": "A2", "test": "TestWANPeerSurfaceMailOnly", "pass": "Only hub mail routes exist; /peer/v1/sessions 404; no session is created."},
        {"id": "A3", "test": "TestNATLeafRegistersAndReceivesViaHub", "pass": "Two NAT-simulated leaves register, pair and exchange mail with no inbound leaf listener."},
        {"id": "A4", "test": "TestHubOnHiveServeOrigin", "pass": "Hub works on 8787/8788/443; SPA fallback does not swallow /peer/v1; the record uses the inferred request/TLS origin, not a public-URL key."},
        {"id": "A5", "test": "TestRegistrationRejectsBadProofAndReplay", "pass": "Bad group proof/signature/expired timestamp rejected; no key/body in logs."},
        {"id": "A6", "test": "TestPairingThroughHubCannotImpersonate", "pass": "Challenge-response completes via A; a forged A cannot sign for B/C; changed key quarantined."},
        {"id": "A7", "test": "TestRelaySameGroupIdempotentHops", "pass": "Duplicate delivered once; cross-group 403; over-hop rejected; no automatic third-party forward."},
        {"id": "A8", "test": "TestDelegatedZoneResolve", "pass": "Root -> region -> node; signed referral verified; cache expires; max depth stops recursion."},
        {"id": "A9", "test": "TestHubFailoverAndCache", "pass": "A down: fallback/cached existing peers work; new discovery fails closed."},
        {"id": "A10", "test": "TestPublicHubHardening", "pass": "Plain HTTP refused; open relay denied; 429 works; no secrets in logs; E2E ciphertext path passes."},
        {"id": "A11", "test": "TestWANConfigSeparateFromLAN", "pass": "LAN five keys unchanged; leaf needs hub_url/group/key only; unknown keys fail startup."},
        {"id": "A12", "test": "TestWANDesignCheckAndTwoHubE2E", "pass": "Generated HTML/JSON passes --check; real serve A + two leaves passes register/pair/send/reply."},
    ],
    "tasks": [
        {"id": "T1", "depends_on": [], "writes": ["docs/wan-peers-design.html", "docs/wan-peers-design.json", "scripts/gen_wan_peers_design.py"], "done": "Design chain reviewed; boundaries and config approved."},
        {"id": "T2", "depends_on": ["T1"], "writes": ["internal/lanpeer/identity.go", "internal/lanpeer/registration.go"], "done": "Stable ed25519 key/fingerprint; no separate identity field; signed registration; proof/replay tests."},
        {"id": "T3", "depends_on": ["T1"], "writes": ["internal/lanpeer/directory.go", "internal/lanpeer/zone.go"], "done": "Peer records; optional delegated zones; TTL/cache/depth tests."},
        {"id": "T4", "depends_on": ["T2", "T3"], "writes": ["internal/lanpeer/pairing.go", "internal/server/routes_wan_peer.go"], "done": "Relayed challenge-response; no impersonation; key pin/quarantine."},
        {"id": "T5", "depends_on": ["T2", "T3"], "writes": ["internal/lanpeer/relay.go", "internal/lanpeer/mailbox.go"], "done": "Same-group relay; letter_id idempotency; hop/TTL/quota tests."},
        {"id": "T6", "depends_on": ["T4", "T5"], "writes": ["internal/server/routes_wan_peer.go", "internal/server/wan_peer_auth.go"], "done": "Same-origin routes; TLS/rate limits; no desktop token; SPA route-order test."},
        {"id": "T7", "depends_on": ["T6"], "writes": ["internal/cli/wan_peer_e2e_test.go", "docs/e2e-assets/wan-peers/"], "done": "Real serve A + two NAT leaves; register/pair/send/reply; failover."},
        {"id": "T8", "depends_on": ["T7"], "writes": ["docs/wan-peers-design.html", "docs/wan-peers-design.json"], "done": "Update status to implemented only after E2E + full gates; keep --check green."},
    ],
    "review_focus": [
        {"input": "Hub A is compromised", "expected": "Cannot forge peer signatures; can deny/censor; E2E protects bodies; audit shows refusal.", "owner": "security"},
        {"input": "Root zone is compromised", "expected": "Can redirect discovery, not identity; multiple roots/cross-sign or pinned zone keys limit blast radius.", "owner": "security"},
        {"input": "Relay loop or amplification", "expected": "trace_id dedupe, max_relay_hops, per-group quotas, no open destinations.", "owner": "backend"},
        {"input": "DNS TTL and stale records", "expected": "Short TTL, signed records, refresh and negative cache with a typed error.", "owner": "backend"},
        {"input": "Public IP without a domain/cert", "expected": "Self-signed + pin is test-only; public deployment uses a CA cert and a stable host.", "owner": "ops"},
        {"input": "Abuse/spam through the hub", "expected": "Same-group only, per-sender daily cap, 429, no body logs, revocation.", "owner": "security"},
        {"input": "Config drift into LAN", "expected": "peer_hub/wan_peers are separate; lan_peers five keys stay frozen; unknown keys fail.", "owner": "design"},
        {"input": "No hub at all", "expected": "WAN profile disabled; LAN profile unaffected; no background sockets.", "owner": "backend"},
    ],
    "risks": [
        {"risk": "A is a single point of failure", "impact": "Discovery and relay stop for its leaves", "mitigation": "Fallback hubs, cache, multi-region hubs; root optional."},
        {"risk": "Hub sees metadata or bodies", "impact": "Privacy loss if A is untrusted", "mitigation": "E2E encryption for letters; no body logs; explicit trust statement."},
        {"risk": "Open relay abuse", "impact": "Spam, resource exhaustion, reputational damage", "mitigation": "Same-group only, quotas, rate limits, no arbitrary destinations."},
        {"risk": "DNS-like cascade complexity", "impact": "Loops, stale records, hard debugging", "mitigation": "Optional two-level zones, signed referrals, max depth, TTL, loop detection."},
        {"risk": "Same-origin attack surface", "impact": "Public hub traffic competes with or attacks the UI/API", "mitigation": "Route isolation, rate limits, separate subdomain/listener in production."},
        {"risk": "Group key leakage", "impact": "Anyone can join the group", "mitigation": "Never upload/log the key; proof only; rotation and revocation."},
        {"risk": "NAT traversal expectations", "impact": "Users expect direct peer-to-peer", "mitigation": "State relay-only v1; no hole punching until proven."},
    ],
    "open_questions": [
        "Is E2E encryption mandatory by default, or only when the hub is explicitly marked untrusted?",
        "Should the root zone be optional forever, or required after more than two regions?",
        "Do we need a separate listener/subdomain for the public hub, or is same-origin + rate limits sufficient?",
        "Should mailbox bodies be encrypted at rest on the hub?",
        "Is 4 relay hops right, or should WAN start at 2 and only extend for explicit chains?",
        "How are group key rotation and node revocation propagated to cached records?",
    ],
    "source_refs": [
        {"path": "go_hive/docs/lan-pipes-design.html", "use": "LAN baseline: five keys, identity, group proof, mail-only boundaries."},
        {"path": "go_hive/docs/queen-mail.md", "use": "Existing thread sessions, reply watcher, max_depth, daily_limit, audit."},
        {"path": "go_hive/go-hive/internal/queenmail", "use": "Mail.Send/DeliverReply and resolver boundary; no second engine."},
        {"path": "go_hive/go-hive/internal/server", "use": "Existing hive serve listener and route registration; /peer/v1/hub/* adapter."},
        {"path": "core/framework/server/queen_mail.py", "use": "Upstream queen mail semantics and participant checks."},
    ],
}


def render_html(data: dict) -> str:
    def lis(items):
        return "".join(f"<li>{ESC(x)}</li>" for x in items)

    req_rows = "".join(
        f"<tr><td><code>{ESC(r['id'])}</code></td><td>{ESC(r['priority'])}</td>"
        f"<td>{ESC(r['statement'])}</td><td>{ESC(r['acceptance'])}</td>"
        f"<td>{ESC(', '.join(r['traces']))}</td></tr>"
        for r in data["requirements"]
    )
    opt_rows = "".join(
        f"<tr><td><code>{ESC(o['id'])}</code></td><td>{ESC(o['name'])}</td>"
        f"<td><span class=\"pill {'ok' if o['verdict'] == 'chosen' else 'warn' if o['verdict'] in {'deferred', 'separate'} else 'muted'}\">{ESC(o['verdict'])}</span></td>"
        f"<td>{ESC(o['reason'])}</td></tr>"
        for o in data["options"]
    )
    design_cards = "".join(
        f"<div class=\"card\"><div class=\"k\">{ESC(k)}</div><h3>{ESC(v['title'])}</h3><p>{ESC(v['text'])}</p></div>"
        for k, v in data["design"].items()
    )
    field_rows = "".join(
        f"<tr><td><code>{ESC(f['name'])}</code></td><td>{ESC(f['required'])}</td><td>{ESC(f['meaning'])}</td></tr>"
        for f in data["config_contract"]["fields"]
    )
    config_text = json.dumps(data["config_contract"]["sample"], ensure_ascii=False, indent=2)
    registration_text = json.dumps(data["protocol_contract"]["registration"], ensure_ascii=False, indent=2)
    record_text = json.dumps(data["protocol_contract"]["peer_record"], ensure_ascii=False, indent=2)
    relay_text = json.dumps(data["protocol_contract"]["relay_envelope"], ensure_ascii=False, indent=2)
    failure_rows = "".join(
        f"<tr><td>{ESC(f['case'])}</td><td>{ESC(f['result'])}</td></tr>"
        for f in data["failure_modes"]
    )
    limit_items = "".join(f"<li><code>{ESC(k)}</code>: {ESC(v)}</li>" for k, v in data["limits"].items())
    acc_rows = "".join(
        f"<tr><td><code>{ESC(a['id'])}</code></td><td>{ESC(a['test'])}</td><td>{ESC(a['pass'])}</td></tr>"
        for a in data["acceptance"]
    )
    review_rows = "".join(
        f"<tr><td>{ESC(r['input'])}</td><td>{ESC(r['expected'])}</td><td><code>{ESC(r['owner'])}</code></td></tr>"
        for r in data["review_focus"]
    )
    task_rows = "".join(
        f"<tr><td><code>{ESC(t['id'])}</code></td><td>{ESC(', '.join(t['depends_on']) or '—')}</td>"
        f"<td><code>{ESC(', '.join(t['writes']) or '—')}</code></td><td>{ESC(t['done'])}</td></tr>"
        for t in data["tasks"]
    )
    risk_rows = "".join(
        f"<tr><td>{ESC(r['risk'])}</td><td>{ESC(r['impact'])}</td><td>{ESC(r['mitigation'])}</td></tr>"
        for r in data["risks"]
    )
    source_items = "".join(
        f"<li><code>{ESC(s['path'])}</code> — {ESC(s['use'])}</li>" for s in data["source_refs"]
    )
    meta = (
        f"<span>状态：<b>{ESC(data['status'])}</b></span>"
        f"<span>需求：<b>{len(data['requirements'])}</b></span>"
        f"<span>设计项：<b>{len(data['design'])}</b></span>"
        f"<span>验收：<b>{len(data['acceptance'])}</b></span>"
        f"<span>范围：<b>{ESC(data['protocol']['scope'])}</b></span>"
    )
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>wan-peers · go_hive Rendezvous + Relay + 委派发现 需求—设计链</title>
<style>
:root{{--bg:#0b0f14;--panel:#121923;--panel2:#0f1620;--line:#233041;--text:#e6edf3;--muted:#8b9bb0;--accent:#f0b429;--accent2:#58a6ff;--ok:#3fb950;--warn:#d29922;--bad:#f85149;--code:#0a0e13}}
*{{box-sizing:border-box}} body{{margin:0;background:linear-gradient(180deg,#0b0f14,#0d131b 55%,#0b0f14);color:var(--text);font:14.5px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;overflow-wrap:anywhere}}
a{{color:var(--accent2);text-decoration:none}} a:hover{{text-decoration:underline}}
.wrap{{max-width:1380px;margin:0 auto;padding:44px 26px 80px}}
header{{border-bottom:1px solid var(--line);padding-bottom:24px;margin-bottom:28px}}
.eyebrow{{color:var(--accent);font-size:12px;letter-spacing:.18em;text-transform:uppercase;font-weight:700}}
h1{{font-size:30px;line-height:1.25;margin:10px 0;letter-spacing:-.02em}} h1 span{{color:var(--accent)}}
.lede{{color:var(--muted);max-width:1120px;font-size:15px}} .meta{{display:flex;gap:18px;flex-wrap:wrap;margin-top:15px;color:var(--muted);font-size:12.5px}} .meta b{{color:var(--text)}}
section{{margin:38px 0}} h2{{font-size:22px;margin:0 0 8px}} h2 .num{{color:var(--accent);font-size:14px;margin-right:8px}} h3{{font-size:15.5px;margin:16px 0 8px;color:#cfdae6}}
p{{color:#c6d2df;margin:8px 0}} .sub{{color:var(--muted);font-size:12.5px}}
.grid{{display:grid;gap:12px}} .g2{{grid-template-columns:repeat(2,minmax(0,1fr))}} .g3{{grid-template-columns:repeat(3,minmax(0,1fr))}} .grid>*{{min-width:0}}
@media(max-width:1000px){{.g3{{grid-template-columns:repeat(2,minmax(0,1fr))}}}} @media(max-width:560px){{.g3,.g2{{grid-template-columns:1fr}}.wrap{{padding:30px 16px 60px}}h1{{font-size:24px}}}}
.card{{background:var(--panel);border:1px solid var(--line);border-radius:13px;padding:15px;min-width:0}} .card .k{{font-size:11px;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);font-weight:700}} .card .d{{color:var(--muted);font-size:12px;margin-top:5px}}
.tablewrap{{overflow-x:auto;border:1px solid var(--line);border-radius:12px;margin:14px 0;background:var(--panel2);max-width:100%}}
table{{width:100%;border-collapse:collapse;font-size:13px;table-layout:fixed}} th,td{{border-bottom:1px solid var(--line);padding:9px 10px;vertical-align:top;text-align:left;overflow-wrap:anywhere;word-break:break-word}} th{{color:var(--muted);font-size:11px;text-transform:uppercase;letter-spacing:.07em;font-weight:700;background:#0d141d;position:sticky;top:0;z-index:1}} tr:hover td{{background:#121a25}} tr:last-child td{{border-bottom:0}}
code{{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:12px;background:var(--code);border:1px solid #1e2937;border-radius:5px;padding:1px 4px;color:#d7e3f0;overflow-wrap:anywhere}}
pre{{background:var(--code);border:1px solid var(--line);border-radius:10px;padding:14px;overflow-x:auto;font:12px/1.55 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;color:#cfe0f2}}
.pill{{display:inline-flex;align-items:center;font-size:11px;border-radius:999px;padding:2px 8px;border:1px solid var(--line);color:var(--muted);white-space:normal;margin:1px 2px 1px 0}} .pill.ok{{color:var(--ok);border-color:#1d3b26;background:#0f1a13}} .pill.warn{{color:var(--warn);border-color:#3d3013;background:#1a150a}} .pill.muted{{color:var(--muted);border-color:var(--line);background:#0f1620}}
.callout{{border-left:3px solid var(--accent);background:#161207;padding:11px 14px;border-radius:0 9px 9px 0;margin:14px 0;color:#e8d9b4}} .callout.info{{border-color:var(--accent2);background:#0d1622;color:#cfe3ff}} .callout.bad{{border-color:var(--bad);background:#1a0f0f;color:#f2c7c7}}
ul,ol{{margin:7px 0 7px 20px;padding:0}} li{{margin:4px 0;color:#c6d2df}} footer{{margin-top:44px;border-top:1px solid var(--line);padding-top:16px;color:var(--muted);font-size:12px}}
@media(max-width:560px){{table{{font-size:12px}}th,td{{padding:7px 6px}}pre{{white-space:pre-wrap;overflow-wrap:anywhere}}}}
</style></head><body><div class="wrap">
<header><div class="eyebrow">GO_HIVE · WAN PEERS · POST-1.0 REQUIREMENTS → DESIGN</div>
<h1>WAN Peers → go_hive <span>Rendezvous + Relay + 委派发现</span></h1>
<p class="lede">A 有公网 IP，B/C/D 在 NAT 后面：A 作为公网 hub 同时做 rendezvous、relay 和 mailbox；B/C/D 只出站。复用 hive serve 的同源端口，`/peer/v1/hub/*` 只是路由；可选 DNS 式委派只用于发现，relay 有界且不开放。默认关闭，不做远程会话控制。</p>
<div class="meta">{meta}</div>
<div class="callout info"><b>2026-11-25 决策：</b>同一 <code>hive serve</code> 的 origin/端口可以承载 hub 路由，地址从请求/TLS 推导，<b>不配置公网 URL，也不硬编码 8788</b>；不引入独立节点 id，peer 段使用公钥指纹。A 如果只做目录不做 relay，B/C/D 只能“发现”不能“通信”。本页是设计，不声称 WAN 路由已实现。</div>
</header>

<section id="feasibility"><h2><span class="num">00</span>可行性判断</h2>
<div class="callout bad"><b>结论：</b>{ESC(data['feasibility']['verdict'])} <br><b>原因：</b>{ESC(data['feasibility']['why'])}</div>
<div class="grid g2"><div class="card"><div class="k">可复用</div><ul>{lis(data['feasibility']['reusable_parts'])}</ul></div><div class="card"><div class="k">不能直接搬</div><ul>{lis(data['feasibility']['not_portable'])}</ul></div></div>
<div class="callout info"><b>目标之外：</b>{ESC(data['goal_beyond_request'])}</div>
<p>{ESC(data['problem']['statement'])}</p>
<div class="grid g2"><div class="card"><div class="k">用户价值</div><ul>{lis(data['problem']['user_value'])}</ul></div><div class="card"><div class="k">为什么不是当前 parity</div><div class="d">{ESC(data['problem']['why_not_now'])}</div></div></div>
<h3>非目标</h3><ul>{lis(data['non_goals'])}</ul><h3>前提</h3><ul>{lis(data['assumptions'])}</ul></section>

<section id="requirements"><h2><span class="num">01</span>需求链</h2>
<p class="sub">R1/R2 是范围；R3–R4 是公网 hub 与同源端口；R5–R7 是身份、配对和 relay；R8–R9 是委派与 failover；R10–R12 是安全、配置和验收。</p>
<div class="tablewrap"><table><thead><tr><th style="width:6%">ID</th><th style="width:6%">优先级</th><th style="width:38%">需求</th><th style="width:34%">验收</th><th style="width:16%">链路</th></tr></thead><tbody>{req_rows}</tbody></table></div></section>

<section id="options"><h2><span class="num">02</span>方案决策</h2>
<div class="tablewrap"><table><thead><tr><th style="width:6%">ID</th><th style="width:30%">方案</th><th style="width:9%">结论</th><th style="width:55%">理由</th></tr></thead><tbody>{opt_rows}</tbody></table></div>
<div class="callout"><b>选择：</b>{ESC(data['decision'])}</div></section>

<section id="design"><h2><span class="num">03</span>设计链</h2><div class="grid g2">{design_cards}</div>
<div class="callout info"><b>包边界：</b>WAN 发现/身份/relay 放在 <code>internal/lanpeer</code>（或后续拆出的 <code>internal/wanpeer</code>）；server 只做薄适配器；<code>internal/queenmail</code> 只加 correspondent/remote deliverer 接口；不得从核心 import <code>internal/server</code>、<code>internal/cli</code> 或 <code>internal/tools/builtin</code>；不增加默认模型工具。</div></section>

<section id="protocol"><h2><span class="num">04</span>拓扑与协议</h2>
<h3>拓扑</h3><pre>{ESC(data['protocol_contract']['topology'])}</pre>
<div class="grid g3">
<div class="card"><div class="k">发现</div><h3>Signed HTTPS registration</h3><p>UDP 组播不跨公网；B/C/D 只向 A 出站注册。</p></div>
<div class="card"><div class="k">投递</div><h3>Same-origin hub routes</h3><p>register / peers / pair / relay / inbox；A 是 relay + mailbox。</p></div>
<div class="card"><div class="k">信任</div><h3>Group proof + ed25519 + TLS</h3><p>A 可以拒绝转发，但不能冒充 B/C；内容不可信时 E2E 加密。</p></div>
</div>
<h3>hub 路由</h3><ul>{lis(data['protocol_contract']['routes'])}</ul>
<h3>操作顺序</h3><ol>{lis(data['protocol_contract']['sequence'])}</ol>
<h3>注册记录</h3><pre>{ESC(registration_text)}</pre>
<h3>peer 记录</h3><pre>{ESC(record_text)}</pre>
<h3>relay 信封</h3><pre>{ESC(relay_text)}</pre>
<div class="callout bad"><b>关键边界：</b>只做 queen mail，不传 raw prompt，不提供 <code>/peer/v1/sessions</code>；A 是 hub，不是第二个 queen；同源端口不等于同信任域。</div></section>

<section id="config"><h2><span class="num">05</span>配置与身份</h2>
<div class="callout info"><b>配置：</b><code>{ESC(data['config_contract']['config'])}</code> <span class="pill warn">{ESC(data['config_contract']['status'])}</span> <b>归属：</b>{ESC(data['config_contract']['authority'])}</div>
<h3>示例</h3><pre>{ESC(config_text)}</pre>
<h3>字段</h3><div class="tablewrap"><table><thead><tr><th style="width:28%">字段</th><th style="width:22%">必填</th><th style="width:50%">含义</th></tr></thead><tbody>{field_rows}</tbody></table></div>
<p><b>生效：</b>{ESC(data['config_contract']['reload'])}</p></section>

<section id="failure"><h2><span class="num">06</span>失败、限额与安全</h2>
<div class="tablewrap"><table><thead><tr><th style="width:42%">场景</th><th style="width:58%">结果</th></tr></thead><tbody>{failure_rows}</tbody></table></div>
<div class="grid g2"><div class="card"><div class="k">Limits</div><ul>{limit_items}</ul></div><div class="card"><div class="k">安全底线</div><ul><li>默认关闭；两个 profile 未启用时没有 hub 路由或后台 socket。</li><li>B/C/D 只出站；A 不能主动拨入 NAT 叶子。</li><li>只做 queen mail；不开放远程会话、colony 或 worker。</li><li>组密钥不上传、不入 URL/日志；只传 group_proof。</li><li>同组白名单、letter_id 幂等、跳数上限、每发送方配额。</li><li>公网 hub 必须 TLS；不可信 A 只转 E2E 密文。</li></ul></div></div></section>

<section id="acceptance"><h2><span class="num">07</span>验收链</h2>
<div class="tablewrap"><table><thead><tr><th style="width:7%">ID</th><th style="width:30%">测试</th><th style="width:63%">通过条件</th></tr></thead><tbody>{acc_rows}</tbody></table></div>
<h3>Review Focus</h3>
<div class="tablewrap"><table><thead><tr><th style="width:38%">未覆盖输入 / 失败模式</th><th style="width:47%">期望</th><th style="width:15%">Owner</th></tr></thead><tbody>{review_rows}</tbody></table></div>
<div class="callout bad"><b>设计边界：</b>status 仍是 <code>design</code>。没有真实 two-hub/NAT E2E、idempotency、failover 和最终全量 CI 前，不把本页当作实现或发布证据。</div></section>

<section id="tasks"><h2><span class="num">08</span>实施任务</h2>
<div class="tablewrap"><table><thead><tr><th style="width:6%">ID</th><th style="width:10%">依赖</th><th style="width:44%">写入范围</th><th style="width:40%">完成检查</th></tr></thead><tbody>{task_rows}</tbody></table></div>
<div class="callout info"><b>先决条件：</b>先确认 A 是否是可信 hub、是否需要 E2E、root/zone 是否真的需要，以及公网入口是 443 反代还是 8787/8788 直连。不要先把 LAN 五键方案改成 WAN。</div></section>

<section id="risks"><h2><span class="num">09</span>风险、待拍板与来源</h2>
<div class="tablewrap"><table><thead><tr><th style="width:28%">风险</th><th style="width:27%">影响</th><th style="width:45%">缓解</th></tr></thead><tbody>{risk_rows}</tbody></table></div>
<h3>待拍板</h3><ul>{lis(data['open_questions'])}</ul>
<h3>来源</h3><ul>{source_items}</ul></section>

<footer>wan-peers design · 需求—设计—验收链 · 由 <code>go_hive/scripts/gen_wan_peers_design.py</code> 生成；<code>--check</code> 防漂移 · design 状态不冒充实现状态</footer>
</div></body></html>
"""


def validate(data: dict) -> None:
    req_ids = {r["id"] for r in data["requirements"]}
    design_ids = set(data["design"])
    acc_ids = {a["id"] for a in data["acceptance"]}
    task_ids = {t["id"] for t in data["tasks"]}
    for req in data["requirements"]:
        for trace in req["traces"]:
            if trace not in design_ids | acc_ids:
                raise ValueError(f"{req['id']} references unknown {trace}")
    referenced = {trace for req in data["requirements"] for trace in req["traces"]}
    for design in design_ids:
        if design not in referenced:
            raise ValueError(f"{design} is not referenced by a requirement")
    for task in data["tasks"]:
        for dep in task["depends_on"]:
            if dep not in task_ids:
                raise ValueError(f"{task['id']} depends on unknown {dep}")
    if req_ids != {f"R{i}" for i in range(1, len(req_ids) + 1)}:
        raise ValueError("requirements are not contiguous")
    if acc_ids != {f"A{i}" for i in range(1, len(acc_ids) + 1)}:
        raise ValueError("acceptance ids are not contiguous")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    json_text = json.dumps(DATA, ensure_ascii=False, indent=2) + "\n"
    html_text = render_html(DATA)
    validate(DATA)
    if args.check:
        drift = []
        for path, expected in ((OUT_JSON, json_text), (OUT_HTML, html_text)):
            if not path.exists() or path.read_text(encoding="utf-8") != expected:
                drift.append(str(path))
        if drift:
            print("wan-peers-design: DRIFT: " + ", ".join(drift))
            return 1
        print(
            f"wan-peers-design: OK ({len(DATA['requirements'])} requirements, "
            f"{len(DATA['acceptance'])} acceptance rows)"
        )
        return 0
    OUT_JSON.write_text(json_text, encoding="utf-8")
    OUT_HTML.write_text(html_text, encoding="utf-8")
    print(f"wan-peers-design: wrote {OUT_HTML} and {OUT_JSON}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
