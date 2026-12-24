---------------------------- MODULE MCPAppsHost ----------------------------
(***************************************************************************)
(* MCP Apps host-side protocol model.                                      *)
(* Spec: io.modelcontextprotocol/ui, 2026-01-26 (stable), SEP-1865.        *)
(*                                                                         *)
(* This module is the human-readable statement of the host state machine   *)
(* and its safety invariants. go-hive/internal/mcpapps/formal/checker.go   *)
(* is an explicit-state checker over the same state space that runs in CI  *)
(* without a Java runtime; the two must stay in lock-step (same invariant  *)
(* IDs, same actions). Proofs of the theorems that need more than finite   *)
(* exhaustion live in docs/2026-12-18-mcp-apps-host-proof.md.              *)
(*                                                                         *)
(* What is modelled: ONE View (one tool call that rendered a UI), the      *)
(* host-side phase machine, the host's send/execute policy, and an         *)
(* unrestricted ("attacker") View that may send any message at any time.   *)
(* What is abstracted: the sandbox proxy (treated as an authenticated      *)
(* channel that forwards faithfully; origin isolation is argued in the     *)
(* proof document, not modelled), timeouts (teardown is instantaneous),    *)
(* and the transport (results arrive as whole values).                     *)
(***************************************************************************)
EXTENDS Naturals, Sequences, FiniteSets

CONSTANTS
  Servers,        \* set of MCP server names the host is connected to
  Tools,          \* set of tool names (visibility classes are given by Vis)
  Domains,        \* pool a resource may draw its declared CSP origins from
  Keywords,       \* CSP tokens the host may always emit
  ViewServer,     \* the server that shipped this View's ui:// resource
  MimeOK,         \* the resources/read answer carried text/html;profile=mcp-app
  Vis             \* Tools -> SUBSET {"model","app"}

Phase        == {"Mounting","ProxyReady","AwaitingInitialize",
                "AwaitingInitialized","Ready","TornDown"}
Ids          == {1, 2}
ViewMethods  == {"tools/call","resources/read","ui/message","ui/open-link",
                 "ui/update-model-context","ui/request-display-mode","ping"}
ViewNotifs   == {"ui/notifications/initialized","ui/notifications/size-changed",
                 "notifications/message"}
AppVisible(t)   == "app"   \in Vis[t]
ModelVisible(t) == "model" \in Vis[t]
AgentTools      == {t \in Tools : ModelVisible(t)}

VARIABLES
  phase,                  \* host-side lifecycle phase
  resourceSent,           \* host delivered sandbox-resource-ready (HTML+CSP)
  declared,               \* D(r): origins declared by the resource's _meta.ui.csp
  cspOrigins,             \* origin tokens present in the CSP the host built
  initAnswered,           \* number of ui/initialize requests answered (0/1)
  toolInputSent,          \* ui/notifications/tool-input sent
  toolResultSent,         \* ui/notifications/tool-result sent
  resultKnown,            \* the MCP server's tools/call result has arrived
  serverResult,           \* the raw CallToolResult (abstracted to a value)
  deliveredResult,        \* what the host put in ui/notifications/tool-result
  requests,               \* Ids -> Nat: View requests received per id
  responses,              \* Ids -> Nat: host responses sent per id
  preInitSends,           \* count of host->View app messages sent before Ready
  unmountWithoutTeardown, \* set to TRUE if the host unmounts a Ready View
                          \*   without having sent ui/resource-teardown
  execLog                 \* <<server, tool-or-"resources/read">> entries the
                          \*   host executed on behalf of the View

vars == <<phase, resourceSent, declared, cspOrigins, initAnswered,
          toolInputSent, toolResultSent, resultKnown, serverResult,
          deliveredResult, requests, responses, preInitSends,
          unmountWithoutTeardown, execLog>>

(*************************************************************************)
(* Host policy helpers.                                                    *)
(*************************************************************************)

(* A View request is received and answered in one step, so the counters  *)
(* move together; OneRespPerId below is their equality. A host that      *)
(* answered twice (or answered a notification) would break it.           *)
Receive(id) == requests'  = [requests  EXCEPT ![id] = @ + 1]
Respond(id) == responses' = [responses EXCEPT ![id] = @ + 1]

(* An application-layer host->View message is legal only in Ready. The     *)
(* count is taken against the NEW phase because the initialized transition *)
(* flips to Ready and then sends tool-input/tool-result in one step.        *)
AppSends(n) == preInitSends' = preInitSends + (IF phase' = "Ready" THEN 0 ELSE n)

(*************************************************************************)
(* Actions.                                                                *)
(*************************************************************************)

Init ==
  /\ phase = "Mounting"
  /\ resourceSent = FALSE
  /\ declared = {}
  /\ cspOrigins = {}
  /\ initAnswered = 0
  /\ toolInputSent = FALSE
  /\ toolResultSent = FALSE
  /\ resultKnown = FALSE
  /\ serverResult = 0
  /\ deliveredResult = 0
  /\ requests  = [id \in Ids |-> 0]
  /\ responses = [id \in Ids |-> 0]
  /\ preInitSends = 0
  /\ unmountWithoutTeardown = FALSE
  /\ execLog = <<>>

(* The sandbox proxy announces itself. This channel is authenticated by   *)
(* construction (the host created the proxy and checks event.source).     *)
ProxyReady ==
  /\ phase = "Mounting"
  /\ phase' = "ProxyReady"
  /\ UNCHANGED <<resourceSent, declared, cspOrigins, initAnswered,
                 toolInputSent, toolResultSent, resultKnown, serverResult,
                 deliveredResult, requests, responses, preInitSends,
                 unmountWithoutTeardown, execLog>>

(* Host -> proxy: ui/notifications/sandbox-resource-ready. Gated on the   *)
(* MIME check (MimeGate); a failed read degrades to "no View", which is   *)
(* the TornDown terminal and never touches the agent's text result.       *)
HostResourceReady(d) ==
  /\ d \in SUBSET Domains
  /\ phase = "ProxyReady"
  /\ IF MimeOK
     THEN /\ resourceSent' = TRUE
          /\ declared'     = d
          /\ cspOrigins'   = Keywords \cup d
          /\ phase'        = "AwaitingInitialize"
     ELSE /\ resourceSent' = FALSE
          /\ declared'     = {}
          /\ cspOrigins'   = {}
          /\ phase'        = "TornDown"
  /\ UNCHANGED <<initAnswered, toolInputSent, toolResultSent, resultKnown,
                 serverResult, deliveredResult, requests, responses,
                 preInitSends, unmountWithoutTeardown, execLog>>

(* View -> host: ui/initialize (request). Answered once; moves phase.     *)
ViewInit(id) ==
  /\ id \in Ids
  /\ phase = "AwaitingInitialize"
  /\ initAnswered = 0
  /\ initAnswered' = 1
  /\ phase' = "AwaitingInitialized"
  /\ Receive(id)
  /\ Respond(id)
  /\ UNCHANGED <<resourceSent, declared, cspOrigins, toolInputSent,
                 toolResultSent, resultKnown, serverResult, deliveredResult,
                 preInitSends, unmountWithoutTeardown, execLog>>

(* A duplicate ui/initialize is answered with -32600 and leaves the phase  *)
(* untouched (SingleInit): it must not be able to reset a Ready View.     *)
ViewInitDuplicate(id) ==
  /\ id \in Ids
  /\ phase # "AwaitingInitialize" \/ initAnswered # 0
  /\ phase' = phase
  /\ Receive(id)
  /\ Respond(id)
  /\ UNCHANGED <<resourceSent, declared, cspOrigins, initAnswered,
                 toolInputSent, toolResultSent, resultKnown, serverResult,
                 deliveredResult, preInitSends, unmountWithoutTeardown,
                 execLog>>

(* View -> host notifications. Only ui/notifications/initialized moves    *)
(* the phase; nothing here ever produces a response. On reaching Ready    *)
(* the host sends tool-input (at most once) and, if the result already    *)
(* arrived, tool-result right after it (InputBeforeResult).               *)
ViewNotification(m) ==
  /\ m \in ViewNotifs
  /\ IF m = "ui/notifications/initialized" /\ phase = "AwaitingInitialized"
     THEN /\ phase' = "Ready"
          /\ toolInputSent' = TRUE
          /\ toolResultSent' = resultKnown
          /\ deliveredResult' = IF resultKnown THEN serverResult
                                                   ELSE deliveredResult
          /\ AppSends(IF resultKnown THEN 2 ELSE 1)
     ELSE /\ phase' = phase
          /\ toolInputSent' = toolInputSent
          /\ toolResultSent' = toolResultSent
          /\ deliveredResult' = deliveredResult
          /\ preInitSends' = preInitSends
  /\ UNCHANGED <<resourceSent, declared, cspOrigins, initAnswered,
                 resultKnown, serverResult, requests, responses,
                 unmountWithoutTeardown, execLog>>

(* MCP server -> host: the tools/call result arrives. If the View is      *)
(* already Ready the host forwards it verbatim (ResultFidelity).          *)
ResultArrives(r) ==
  /\ r \in {0, 1}
  /\ resultKnown = FALSE
  /\ resultKnown' = TRUE
  /\ serverResult' = r
  /\ phase' = phase
  /\ IF phase = "Ready"
     THEN /\ toolResultSent' = TRUE
          /\ deliveredResult' = r
          /\ AppSends(1)
     ELSE /\ toolResultSent' = toolResultSent
          /\ deliveredResult' = deliveredResult
          /\ preInitSends' = preInitSends
  /\ UNCHANGED <<resourceSent, declared, cspOrigins, initAnswered,
                 toolInputSent, requests, responses,
                 unmountWithoutTeardown, execLog>>

(* View -> host request. srvArg is whatever the View claims; the host     *)
(* IGNORES it and binds the call to ViewServer (ServerScoping). A         *)
(* tools/call for a tool without "app" visibility is refused and never    *)
(* reaches the execution log (AppVisibility).                              *)
ViewRequest(id, m, srvArg, toolArg) ==
  /\ id \in Ids
  /\ m \in ViewMethods
  /\ srvArg \in Servers
  /\ toolArg \in Tools
  /\ Receive(id)
  /\ Respond(id)
  /\ phase' = phase
  /\ IF m = "tools/call"
     THEN IF phase = "Ready" /\ AppVisible(toolArg)
          THEN execLog' = Append(execLog, <<ViewServer, toolArg>>)
          ELSE execLog' = execLog
     ELSE IF m = "resources/read"
          THEN IF phase = "Ready"
               THEN execLog' = Append(execLog, <<ViewServer, "resources/read">>)
               ELSE execLog' = execLog
          ELSE execLog' = execLog
  /\ UNCHANGED <<resourceSent, declared, cspOrigins, initAnswered,
                 toolInputSent, toolResultSent, resultKnown, serverResult,
                 deliveredResult, preInitSends, unmountWithoutTeardown>>

(* Host -> View: ui/resource-teardown. The bounded wait is abstracted as  *)
(* an instantaneous transition; LIV-MCPAPP-02 is argued from the timer.   *)
Teardown ==
  /\ phase = "Ready"
  /\ phase' = "TornDown"
  /\ UNCHANGED <<resourceSent, declared, cspOrigins, initAnswered,
                 toolInputSent, toolResultSent, resultKnown, serverResult,
                 deliveredResult, requests, responses, preInitSends,
                 unmountWithoutTeardown, execLog>>

(* Host removes the iframe. Legal before the View initialized (no View    *)
(* to notify) and after teardown. From Ready it would be a violation, so  *)
(* this action is simply not enabled there; the checker additionally     *)
(* asserts that no Unmount edge leaves a Ready state.                     *)
Unmount ==
  /\ phase # "Ready"
  /\ phase' = phase
  /\ unmountWithoutTeardown' = unmountWithoutTeardown
  /\ UNCHANGED <<resourceSent, declared, cspOrigins, initAnswered,
                 toolInputSent, toolResultSent, resultKnown, serverResult,
                 deliveredResult, requests, responses, preInitSends,
                 execLog>>

Next ==
  \/ ProxyReady
  \/ \E d \in SUBSET Domains : HostResourceReady(d)
  \/ \E id \in Ids : ViewInit(id) \/ ViewInitDuplicate(id)
  \/ \E m \in ViewNotifs : ViewNotification(m)
  \/ \E r \in {0, 1} : ResultArrives(r)
  \/ \E id \in Ids, m \in ViewMethods, srv \in Servers, t \in Tools :
       ViewRequest(id, m, srv, t)
  \/ Teardown
  \/ Unmount

Spec == Init /\ [][Next]_vars

(*************************************************************************)
(* Invariants (IDs are shared with the design document and checker.go).   *)
(*************************************************************************)

NoPreInitSend       == preInitSends = 0                         \* INV-MCPAPP-01
SingleInit          == initAnswered <= 1                        \* INV-MCPAPP-02
OneRespPerId        == \A id \in Ids : responses[id] = requests[id] \* INV-MCPAPP-03
InputBeforeResult   == toolResultSent => toolInputSent          \* INV-MCPAPP-04
TeardownBeforeUnmount == unmountWithoutTeardown = FALSE         \* INV-MCPAPP-05
ServerScoping       == \A i \in 1..Len(execLog) :
                          execLog[i][1] = ViewServer            \* INV-MCPAPP-07
AppVisibility       == \A i \in 1..Len(execLog) :
                          (execLog[i][2] \in Tools =>
                             "app" \in Vis[execLog[i][2]])       \* INV-MCPAPP-08
CSPNonLoosening     == cspOrigins \subseteq Keywords \cup declared \* INV-MCPAPP-09
MimeGate            == resourceSent => MimeOK                   \* INV-MCPAPP-10
ResultFidelity      == toolResultSent => deliveredResult = serverResult \* INV-MCPAPP-15
ResourceBeforeView  == phase \in {"AwaitingInitialize","AwaitingInitialized","Ready"}
                         => resourceSent
NoModelExposure     == \A t \in AgentTools : ModelVisible(t)    \* INV-MCPAPP-08b
=============================================================================
