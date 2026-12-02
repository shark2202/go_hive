// Command cfg_dfg_go_extract emits a bounded, statement-level CFG and
// local-variable DFG for selected Go functions.
//
// Evidence tooling for go_hive/docs/alignment-gaps-20261202.md (P3-CFG). It uses
// only the Go standard library so the artifact is reproducible without module
// or dependency changes.
//
// Extraction basis (mirrored by cfg_dfg_python_extract.py):
//   - one CFG node per executable statement; if/for/switch conditions get their
//     own condition nodes, compound statements get explicit join nodes, and
//     each function gets entry/exit nodes;
//   - control-flow edges only; calls are opaque (no interprocedural expansion);
//   - DFG facts are statement-level reaching definitions for parameters and
//     local variables. Selectors/index expressions are uses of their base
//     identifier, not separate variables. Function literals are opaque.
package main

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"flag"
	"fmt"
	"go/ast"
	"go/parser"
	"go/printer"
	"go/token"
	"os"
	"sort"
	"strings"
)

type Def struct {
	Name string `json:"name"`
	Kind string `json:"kind"`
}

type Use struct {
	Name    string `json:"name"`
	Context string `json:"context"`
}

type Node struct {
	ID        string   `json:"id"`
	Kind      string   `json:"kind"`
	Line      int      `json:"line"`
	EndLine   int      `json:"end_line"`
	Text      string   `json:"text"`
	Ops       []string `json:"ops"`
	Defs      []Def    `json:"defs"`
	Uses      []Use    `json:"uses"`
	Reachable bool     `json:"reachable"`
}

type Edge struct {
	From string `json:"from"`
	To   string `json:"to"`
	Kind string `json:"kind"`
}

type Fact struct {
	Var     string  `json:"var"`
	DefNode *string `json:"def_node"`
	DefLine *int    `json:"def_line"`
	DefKind *string `json:"def_kind"`
	UseNode string  `json:"use_node"`
	UseLine int     `json:"use_line"`
	Context string  `json:"context"`
}

type Call struct {
	Node            string `json:"node"`
	Line            int    `json:"line"`
	Callee          string `json:"callee"`
	Form            string `json:"form"`
	Resolution      string `json:"resolution"`
	DynamicDispatch bool   `json:"dynamic_dispatch"`
	Stmt            string `json:"stmt"`
}

type Region struct {
	Kind    string   `json:"kind"`
	Line    int      `json:"line"`
	EndLine int      `json:"end_line"`
	NodeIDs []string `json:"node_ids"`
}

type Function struct {
	Name           string   `json:"name"`
	Line           int      `json:"line"`
	EndLine        int      `json:"end_line"`
	Params         []string `json:"params"`
	Nodes          []*Node  `json:"nodes"`
	Edges          []Edge   `json:"edges"`
	DefUse         []Fact   `json:"def_use"`
	Calls          []Call   `json:"calls"`
	Regions        []Region `json:"regions"`
	Coarse         []string `json:"coarse"`
	Unsupported    []string `json:"unsupported"`
	ReachableNodes int      `json:"reachable_nodes"`
}

type FileOut struct {
	File      string               `json:"file"`
	SHA256    string               `json:"sha256"`
	Functions map[string]*Function `json:"functions"`
}

type flow struct {
	src  string
	kind string
}

type loopCtx struct {
	breakTo    string
	continueTo string
}

type Extractor struct {
	fset        *token.FileSet
	file        *ast.File
	src         []byte
	funcs       map[string]*ast.FuncDecl
	nodes       []*Node
	edges       []Edge
	calls       []Call
	regions     []Region
	unsupported []string
	coarse      []string
	funcName    string
	exitID      string
	loopStack   []loopCtx
	switchStack []string
	localVars   map[string]bool
	current     string
}

func newNodeID(funcName string, index int) string {
	return fmt.Sprintf("go.%s.n%d", funcName, index)
}

func (e *Extractor) line(pos token.Pos) int {
	if !pos.IsValid() {
		return 0
	}
	return e.fset.Position(pos).Line
}

func (e *Extractor) endLine(n ast.Node) int {
	if n == nil || !n.End().IsValid() {
		return 0
	}
	return e.fset.Position(n.End()).Line
}

func collapse(s string) string {
	return strings.Join(strings.Fields(s), " ")
}

func (e *Extractor) snippet(n ast.Node, limit int) string {
	if n == nil {
		return ""
	}
	start := e.fset.Position(n.Pos()).Offset
	end := e.fset.Position(n.End()).Offset
	if start < 0 || end > len(e.src) || start >= end {
		return ""
	}
	text := collapse(string(e.src[start:end]))
	if len(text) > limit {
		text = text[:limit-3] + "..."
	}
	return text
}

func (e *Extractor) exprString(n ast.Node) string {
	if n == nil {
		return ""
	}
	var buf bytes.Buffer
	if err := printer.Fprint(&buf, e.fset, n); err != nil {
		return ""
	}
	return collapse(buf.String())
}

func (e *Extractor) addNode(kind string, n ast.Node, text string, ops []string, defs []Def, uses []Use) *Node {
	node := &Node{
		ID:      newNodeID(e.funcName, len(e.nodes)),
		Kind:    kind,
		Line:    e.line(n.Pos()),
		EndLine: e.endLine(n),
		Text:    text,
		Ops:     ops,
		Defs:    defs,
		Uses:    uses,
	}
	if node.Ops == nil {
		node.Ops = []string{}
	}
	if node.Defs == nil {
		node.Defs = []Def{}
	}
	if node.Uses == nil {
		node.Uses = []Use{}
	}
	e.nodes = append(e.nodes, node)
	for _, d := range defs {
		if d.Name != "_" {
			e.localVars[d.Name] = true
		}
	}
	return node
}

func (e *Extractor) connect(incoming []flow, target string) {
	for _, f := range incoming {
		exists := false
		for _, edge := range e.edges {
			if edge.From == f.src && edge.To == target && edge.Kind == f.kind {
				exists = true
				break
			}
		}
		if !exists {
			e.edges = append(e.edges, Edge{From: f.src, To: target, Kind: f.kind})
		}
	}
}

func rootIdent(n ast.Expr) *ast.Ident {
	for {
		switch x := n.(type) {
		case *ast.Ident:
			return x
		case *ast.SelectorExpr:
			n = x.X
		case *ast.IndexExpr:
			n = x.X
		case *ast.IndexListExpr:
			n = x.X
		case *ast.ParenExpr:
			n = x.X
		case *ast.StarExpr:
			n = x.X
		default:
			return nil
		}
	}
}

func isLocalIdent(id *ast.Ident) bool {
	return id != nil && id.Obj != nil && id.Obj.Kind == ast.Var
}

var goBuiltins = map[string]bool{
	"append": true, "bool": true, "byte": true, "cap": true, "clear": true,
	"close": true, "complex": true, "copy": true, "delete": true, "error": true,
	"false": true, "float32": true, "float64": true, "imag": true, "int": true,
	"int8": true, "int16": true, "int32": true, "int64": true, "len": true,
	"make": true, "max": true, "min": true, "new": true, "nil": true,
	"panic": true, "print": true, "println": true, "real": true, "recover": true,
	"rune": true, "string": true, "true": true, "uint": true, "uint8": true,
	"uint16": true, "uint32": true, "uint64": true, "uintptr": true,
}

func (e *Extractor) collectUses(n ast.Node, context string) []Use {
	uses := make([]Use, 0)
	if n == nil {
		return uses
	}
	ast.Inspect(n, func(node ast.Node) bool {
		if node == nil {
			return false
		}
		switch x := node.(type) {
		case *ast.FuncLit:
			e.unsupported = append(e.unsupported,
				fmt.Sprintf("function literal at line %d is an opaque expression", e.line(x.Pos())))
			return false
		case *ast.Ident:
			if isLocalIdent(x) && x.Name != "_" {
				uses = append(uses, Use{Name: x.Name, Context: context})
			}
		}
		return true
	})
	return uses
}

func (e *Extractor) collectLHSBaseUses(expr ast.Expr, context string) []Use {
	switch x := expr.(type) {
	case *ast.Ident:
		return nil
	case *ast.ParenExpr:
		return e.collectLHSBaseUses(x.X, context)
	case *ast.IndexExpr:
		uses := e.collectUses(x.X, context)
		uses = append(uses, e.collectUses(x.Index, context)...)
		return uses
	case *ast.IndexListExpr:
		uses := e.collectUses(x.X, context)
		for _, index := range x.Indices {
			uses = append(uses, e.collectUses(index, context)...)
		}
		return uses
	case *ast.SelectorExpr:
		return e.collectUses(x.X, context)
	case *ast.StarExpr:
		return e.collectUses(x.X, context)
	default:
		return e.collectUses(expr, context)
	}
}

func (e *Extractor) defsFromLHS(expr ast.Expr, kind string) []Def {
	defs := make([]Def, 0)
	switch x := expr.(type) {
	case *ast.Ident:
		if x.Name != "_" {
			defs = append(defs, Def{Name: x.Name, Kind: kind})
		}
	case *ast.ParenExpr:
		defs = append(defs, e.defsFromLHS(x.X, kind)...)
	}
	return defs
}

func (e *Extractor) collectCalls(n ast.Node, stmtText string) {
	if n == nil {
		return
	}
	ast.Inspect(n, func(node ast.Node) bool {
		if node == nil {
			return false
		}
		call, ok := node.(*ast.CallExpr)
		if !ok {
			return true
		}
		callee := e.exprString(call.Fun)
		form := "other"
		resolution := "dynamic"
		dynamic := true
		switch fn := call.Fun.(type) {
		case *ast.Ident:
			form = "name"
			dynamic = false
			if e.funcs[fn.Name] != nil {
				resolution = "in_file"
			} else if goBuiltins[fn.Name] {
				resolution = "builtin"
			} else {
				resolution = "unresolved_name"
			}
		case *ast.SelectorExpr:
			form = "selector"
			if root := rootIdent(fn.X); root != nil && isLocalIdent(root) {
				resolution = "method_dispatch"
				dynamic = true
			} else {
				resolution = "package_or_import"
				dynamic = false
			}
		case *ast.FuncLit:
			resolution = "dynamic"
		}
		e.calls = append(e.calls, Call{
			Node:            e.current,
			Line:            e.line(call.Pos()),
			Callee:          callee,
			Form:            form,
			Resolution:      resolution,
			DynamicDispatch: dynamic,
			Stmt:            stmtText,
		})
		return true
	})
}

func (e *Extractor) buildBlock(stmts []ast.Stmt, incoming []flow) []flow {
	out := incoming
	for _, stmt := range stmts {
		out = e.buildStmt(stmt, out)
	}
	return out
}

func (e *Extractor) buildStmt(stmt ast.Stmt, incoming []flow) []flow {
	switch x := stmt.(type) {
	case *ast.EmptyStmt:
		return incoming
	case *ast.BlockStmt:
		return e.buildBlock(x.List, incoming)
	case *ast.IfStmt:
		return e.buildIf(x, incoming)
	case *ast.ForStmt:
		return e.buildFor(x, incoming)
	case *ast.RangeStmt:
		return e.buildRange(x, incoming)
	case *ast.SwitchStmt:
		return e.buildSwitch(x, incoming)
	case *ast.TypeSwitchStmt:
		return e.buildTypeSwitch(x, incoming)
	case *ast.SelectStmt:
		return e.buildSelect(x, incoming)
	case *ast.BranchStmt:
		return e.buildBranch(x, incoming)
	case *ast.LabeledStmt:
		e.unsupported = append(e.unsupported, fmt.Sprintf("label %s at line %d is opaque", x.Label.Name, e.line(x.Pos())))
		return e.buildStmt(x.Stmt, incoming)
	case *ast.ReturnStmt:
		uses := make([]Use, 0)
		for _, result := range x.Results {
			uses = append(uses, e.collectUses(result, "return")...)
		}
		node := e.addNode("return", x, e.snippet(x, 120), []string{"return"}, nil, uses)
		e.connect(incoming, node.ID)
		e.current = node.ID
		e.collectCalls(x, node.Text)
		e.edges = append(e.edges, Edge{From: node.ID, To: e.exitID, Kind: "return"})
		return nil
	case *ast.DeferStmt, *ast.GoStmt:
		var call *ast.CallExpr
		op := "defer"
		if d, ok := x.(*ast.DeferStmt); ok {
			call = d.Call
		} else if g, ok := x.(*ast.GoStmt); ok {
			call = g.Call
			op = "go"
		}
		uses := e.collectUses(call, "expression")
		node := e.addNode("basic", stmt, e.snippet(stmt, 120), []string{op}, nil, uses)
		e.connect(incoming, node.ID)
		e.current = node.ID
		e.collectCalls(stmt, node.Text)
		return []flow{{src: node.ID, kind: "seq"}}
	case *ast.DeclStmt:
		return e.buildDecl(x, incoming)
	case *ast.AssignStmt:
		return e.buildAssign(x, incoming)
	case *ast.IncDecStmt:
		uses := e.collectUses(x.X, "assign_rhs")
		defs := e.defsFromLHS(x.X, "assign")
		node := e.addNode("basic", x, e.snippet(x, 120), []string{"assign"}, defs, uses)
		e.connect(incoming, node.ID)
		e.current = node.ID
		e.collectCalls(x, node.Text)
		return []flow{{src: node.ID, kind: "seq"}}
	case *ast.SendStmt:
		uses := append(e.collectUses(x.Chan, "expression"), e.collectUses(x.Value, "expression")...)
		node := e.addNode("basic", x, e.snippet(x, 120), []string{"send"}, nil, uses)
		e.connect(incoming, node.ID)
		e.current = node.ID
		e.collectCalls(x, node.Text)
		return []flow{{src: node.ID, kind: "seq"}}
	case *ast.ExprStmt:
		op := "expr"
		if _, ok := x.X.(*ast.CallExpr); ok {
			op = "call"
		}
		uses := e.collectUses(x.X, "expression")
		node := e.addNode("basic", x, e.snippet(x, 120), []string{op}, nil, uses)
		e.connect(incoming, node.ID)
		e.current = node.ID
		e.collectCalls(x, node.Text)
		return []flow{{src: node.ID, kind: "seq"}}
	default:
		e.unsupported = append(e.unsupported,
			fmt.Sprintf("%T at line %d is opaque", stmt, e.line(stmt.Pos())))
		node := e.addNode("basic", stmt, e.snippet(stmt, 120), []string{"stmt"}, nil, e.collectUses(stmt, "expression"))
		e.connect(incoming, node.ID)
		e.current = node.ID
		return []flow{{src: node.ID, kind: "seq"}}
	}
}

func (e *Extractor) buildDecl(stmt *ast.DeclStmt, incoming []flow) []flow {
	gen, ok := stmt.Decl.(*ast.GenDecl)
	if !ok || (gen.Tok != token.VAR && gen.Tok != token.CONST) {
		node := e.addNode("basic", stmt, e.snippet(stmt, 120), []string{"decl"}, nil, nil)
		e.connect(incoming, node.ID)
		return []flow{{src: node.ID, kind: "seq"}}
	}
	var defs []Def
	var uses []Use
	for _, spec := range gen.Specs {
		valueSpec, ok := spec.(*ast.ValueSpec)
		if !ok {
			continue
		}
		for _, name := range valueSpec.Names {
			if name.Name != "_" {
				defs = append(defs, Def{Name: name.Name, Kind: "var"})
			}
		}
		for _, value := range valueSpec.Values {
			uses = append(uses, e.collectUses(value, "assign_rhs")...)
		}
	}
	node := e.addNode("basic", stmt, e.snippet(stmt, 120), []string{"assign"}, defs, uses)
	e.connect(incoming, node.ID)
	e.current = node.ID
	e.collectCalls(stmt, node.Text)
	return []flow{{src: node.ID, kind: "seq"}}
}

func (e *Extractor) buildAssign(stmt *ast.AssignStmt, incoming []flow) []flow {
	var defs []Def
	var uses []Use
	ops := []string{"assign"}
	for _, rhs := range stmt.Rhs {
		uses = append(uses, e.collectUses(rhs, "assign_rhs")...)
	}
	switch stmt.Tok {
	case token.DEFINE, token.ASSIGN:
		for _, lhs := range stmt.Lhs {
			defs = append(defs, e.defsFromLHS(lhs, "assign")...)
			uses = append(uses, e.collectLHSBaseUses(lhs, "assign_target")...)
		}
	default:
		// Compound assignment reads then writes the target.
		for _, lhs := range stmt.Lhs {
			uses = append(uses, e.collectUses(lhs, "assign_rhs")...)
			defs = append(defs, e.defsFromLHS(lhs, "augassign")...)
		}
	}
	node := e.addNode("basic", stmt, e.snippet(stmt, 120), ops, defs, uses)
	e.connect(incoming, node.ID)
	e.current = node.ID
	e.collectCalls(stmt, node.Text)
	return []flow{{src: node.ID, kind: "seq"}}
}

func (e *Extractor) buildIf(stmt *ast.IfStmt, incoming []flow) []flow {
	in := incoming
	if stmt.Init != nil {
		in = e.buildStmt(stmt.Init, in)
	}
	uses := e.collectUses(stmt.Cond, "condition")
	cond := e.addNode("condition", stmt, "if "+e.exprString(stmt.Cond), []string{"cond"}, nil, uses)
	e.connect(in, cond.ID)
	e.current = cond.ID
	e.collectCalls(stmt.Cond, cond.Text)

	thenOut := e.buildBlock(stmt.Body.List, []flow{{src: cond.ID, kind: "true"}})
	var elseOut []flow
	if stmt.Else != nil {
		if elseIf, ok := stmt.Else.(*ast.IfStmt); ok {
			elseOut = e.buildIf(elseIf, []flow{{src: cond.ID, kind: "false"}})
		} else {
			elseOut = e.buildBlock(stmt.Else.(*ast.BlockStmt).List, []flow{{src: cond.ID, kind: "false"}})
		}
	} else {
		elseOut = []flow{{src: cond.ID, kind: "false"}}
	}
	join := e.addNode("join", stmt, "endif", nil, nil, nil)
	for _, out := range append(thenOut, elseOut...) {
		kind := out.kind
		if kind == "false" || kind == "true" {
			// preserve the branch label only when the branch is empty
		} else {
			kind = "seq"
		}
		e.edges = append(e.edges, Edge{From: out.src, To: join.ID, Kind: kind})
	}
	return []flow{{src: join.ID, kind: "seq"}}
}

func (e *Extractor) loopHeader(stmt ast.Node, scan ast.Node, text string, uses []Use, defs []Def) *Node {
	header := e.addNode("condition", stmt, text, []string{"loop"}, defs, uses)
	e.current = header.ID
	e.collectCalls(scan, text)
	return header
}

func (e *Extractor) buildFor(stmt *ast.ForStmt, incoming []flow) []flow {
	in := incoming
	if stmt.Init != nil {
		in = e.buildStmt(stmt.Init, in)
	}
	var uses []Use
	text := "for"
	if stmt.Cond != nil {
		uses = e.collectUses(stmt.Cond, "condition")
		text = "for " + e.exprString(stmt.Cond)
	}
	header := e.loopHeader(stmt, stmt.Cond, text, uses, nil)
	e.connect(in, header.ID)
	after := e.addNode("join", stmt, "endfor", nil, nil, nil)
	e.loopStack = append(e.loopStack, loopCtx{breakTo: after.ID, continueTo: header.ID})
	start := len(e.nodes)
	bodyOut := e.buildBlock(stmt.Body.List, []flow{{src: header.ID, kind: "loop"}})
	regionIDs := make([]string, 0, len(e.nodes)-start)
	for _, node := range e.nodes[start:] {
		regionIDs = append(regionIDs, node.ID)
	}
	e.loopStack = e.loopStack[:len(e.loopStack)-1]
	if stmt.Post != nil {
		postOut := e.buildStmt(stmt.Post, bodyOut)
		for _, out := range postOut {
			e.edges = append(e.edges, Edge{From: out.src, To: header.ID, Kind: "loop-back"})
		}
	} else {
		for _, out := range bodyOut {
			e.edges = append(e.edges, Edge{From: out.src, To: header.ID, Kind: "loop-back"})
		}
	}
	if stmt.Cond != nil {
		e.edges = append(e.edges, Edge{From: header.ID, To: after.ID, Kind: "loop-exit"})
	}
	e.regions = append(e.regions, Region{Kind: "for", Line: e.line(stmt.Pos()), EndLine: e.endLine(stmt), NodeIDs: regionIDs})
	return []flow{{src: after.ID, kind: "seq"}}
}

func (e *Extractor) buildRange(stmt *ast.RangeStmt, incoming []flow) []flow {
	uses := e.collectUses(stmt.X, "iter")
	var defs []Def
	if stmt.Key != nil {
		defs = append(defs, e.defsFromLHS(stmt.Key, "loop_target")...)
	}
	if stmt.Value != nil {
		defs = append(defs, e.defsFromLHS(stmt.Value, "loop_target")...)
	}
	header := e.loopHeader(stmt, stmt.X, "for range "+e.exprString(stmt.X), uses, defs)
	e.connect(incoming, header.ID)
	after := e.addNode("join", stmt, "endfor", nil, nil, nil)
	e.loopStack = append(e.loopStack, loopCtx{breakTo: after.ID, continueTo: header.ID})
	start := len(e.nodes)
	bodyOut := e.buildBlock(stmt.Body.List, []flow{{src: header.ID, kind: "loop"}})
	regionIDs := make([]string, 0, len(e.nodes)-start)
	for _, node := range e.nodes[start:] {
		regionIDs = append(regionIDs, node.ID)
	}
	e.loopStack = e.loopStack[:len(e.loopStack)-1]
	for _, out := range bodyOut {
		e.edges = append(e.edges, Edge{From: out.src, To: header.ID, Kind: "loop-back"})
	}
	e.edges = append(e.edges, Edge{From: header.ID, To: after.ID, Kind: "loop-exit"})
	e.regions = append(e.regions, Region{Kind: "range", Line: e.line(stmt.Pos()), EndLine: e.endLine(stmt), NodeIDs: regionIDs})
	return []flow{{src: after.ID, kind: "seq"}}
}

func (e *Extractor) buildSwitch(stmt *ast.SwitchStmt, incoming []flow) []flow {
	in := incoming
	if stmt.Init != nil {
		in = e.buildStmt(stmt.Init, in)
	}
	var uses []Use
	text := "switch"
	if stmt.Tag != nil {
		uses = e.collectUses(stmt.Tag, "condition")
		text = "switch " + e.exprString(stmt.Tag)
	}
	cond := e.addNode("condition", stmt, text, []string{"cond"}, nil, uses)
	e.connect(in, cond.ID)
	join := e.addNode("join", stmt, "endswitch", nil, nil, nil)
	e.switchStack = append(e.switchStack, join.ID)
	hasDefault := false
	for _, item := range stmt.Body.List {
		clause, ok := item.(*ast.CaseClause)
		if !ok {
			continue
		}
		kind := "case"
		if clause.List == nil {
			kind = "default"
			hasDefault = true
		}
		var caseUses []Use
		for _, expr := range clause.List {
			caseUses = append(caseUses, e.collectUses(expr, "condition")...)
		}
		caseIn := []flow{{src: cond.ID, kind: kind}}
		if len(caseUses) > 0 {
			cnode := e.addNode("basic", clause, "case", []string{"case"}, nil, caseUses)
			e.connect(caseIn, cnode.ID)
			caseIn = []flow{{src: cnode.ID, kind: "seq"}}
		}
		out := e.buildBlock(clause.Body, caseIn)
		for _, f := range out {
			e.edges = append(e.edges, Edge{From: f.src, To: join.ID, Kind: "seq"})
		}
	}
	e.switchStack = e.switchStack[:len(e.switchStack)-1]
	if !hasDefault {
		e.edges = append(e.edges, Edge{From: cond.ID, To: join.ID, Kind: "default"})
	}
	return []flow{{src: join.ID, kind: "seq"}}
}

func (e *Extractor) buildTypeSwitch(stmt *ast.TypeSwitchStmt, incoming []flow) []flow {
	e.coarse = append(e.coarse, "type-switch per-case variable bindings are not fully modelled")
	uses := e.collectUses(stmt.Assign, "condition")
	cond := e.addNode("condition", stmt, "switch "+e.exprString(stmt.Assign), []string{"cond"}, nil, uses)
	e.connect(incoming, cond.ID)
	join := e.addNode("join", stmt, "endswitch", nil, nil, nil)
	for _, item := range stmt.Body.List {
		clause, ok := item.(*ast.CaseClause)
		if !ok {
			continue
		}
		kind := "case"
		if clause.List == nil {
			kind = "default"
		}
		out := e.buildBlock(clause.Body, []flow{{src: cond.ID, kind: kind}})
		for _, f := range out {
			e.edges = append(e.edges, Edge{From: f.src, To: join.ID, Kind: "seq"})
		}
	}
	return []flow{{src: join.ID, kind: "seq"}}
}

func (e *Extractor) buildSelect(stmt *ast.SelectStmt, incoming []flow) []flow {
	e.unsupported = append(e.unsupported, fmt.Sprintf("select at line %d is opaque", e.line(stmt.Pos())))
	node := e.addNode("basic", stmt, "select", []string{"select"}, nil, nil)
	e.connect(incoming, node.ID)
	return []flow{{src: node.ID, kind: "seq"}}
}

func (e *Extractor) buildBranch(stmt *ast.BranchStmt, incoming []flow) []flow {
	label := stmt.Tok.String()
	node := e.addNode("basic", stmt, label, []string{label}, nil, nil)
	e.connect(incoming, node.ID)
	switch stmt.Tok {
	case token.BREAK:
		if len(e.loopStack) == 0 && len(e.switchStack) == 0 {
			e.unsupported = append(e.unsupported, fmt.Sprintf("break outside loop/switch at line %d", e.line(stmt.Pos())))
			return []flow{{src: node.ID, kind: "seq"}}
		}
		target := ""
		if len(e.loopStack) > 0 {
			target = e.loopStack[len(e.loopStack)-1].breakTo
		} else {
			target = e.switchStack[len(e.switchStack)-1]
		}
		e.edges = append(e.edges, Edge{From: node.ID, To: target, Kind: "break"})
		return nil
	case token.CONTINUE:
		if len(e.loopStack) == 0 {
			e.unsupported = append(e.unsupported, fmt.Sprintf("continue outside loop at line %d", e.line(stmt.Pos())))
			return []flow{{src: node.ID, kind: "seq"}}
		}
		target := e.loopStack[len(e.loopStack)-1].continueTo
		e.edges = append(e.edges, Edge{From: node.ID, To: target, Kind: "continue"})
		return nil
	case token.FALLTHROUGH:
		e.unsupported = append(e.unsupported, fmt.Sprintf("fallthrough at line %d is not modelled", e.line(stmt.Pos())))
		return nil
	default:
		e.unsupported = append(e.unsupported, fmt.Sprintf("%s at line %d is not modelled", label, e.line(stmt.Pos())))
		return nil
	}
}

func computeDefUse(nodes []*Node, edges []Edge, entryID string, params []string) []Fact {
	preds := make(map[string][]string, len(nodes))
	for _, edge := range edges {
		preds[edge.To] = append(preds[edge.To], edge.From)
	}
	defMeta := make(map[string]map[string]struct {
		line int
		kind string
	})
	for _, node := range nodes {
		for _, d := range node.Defs {
			if defMeta[node.ID] == nil {
				defMeta[node.ID] = make(map[string]struct {
					line int
					kind string
				})
			}
			defMeta[node.ID][d.Name] = struct {
				line int
				kind string
			}{line: node.Line, kind: d.Kind}
		}
	}

	outDefs := make(map[string]map[string]map[string]bool, len(nodes))
	for _, node := range nodes {
		outDefs[node.ID] = map[string]map[string]bool{}
	}
	changed := true
	for changed {
		changed = false
		for _, node := range nodes {
			incoming := make(map[string]map[string]bool)
			if node.ID == entryID {
				for _, p := range params {
					incoming[p] = map[string]bool{entryID: true}
				}
			} else {
				for _, pred := range preds[node.ID] {
					for name, defs := range outDefs[pred] {
						if incoming[name] == nil {
							incoming[name] = map[string]bool{}
						}
						for defID := range defs {
							incoming[name][defID] = true
						}
					}
				}
			}
			for _, d := range node.Defs {
				incoming[d.Name] = map[string]bool{node.ID: true}
			}
			if !sameDefMap(incoming, outDefs[node.ID]) {
				outDefs[node.ID] = incoming
				changed = true
			}
		}
	}

	facts := make([]Fact, 0)
	for _, node := range nodes {
		current := make(map[string]map[string]bool)
		if node.ID == entryID {
			for _, p := range params {
				current[p] = map[string]bool{entryID: true}
			}
		} else {
			for _, pred := range preds[node.ID] {
				for name, defs := range outDefs[pred] {
					if current[name] == nil {
						current[name] = map[string]bool{}
					}
					for defID := range defs {
						current[name][defID] = true
					}
				}
			}
		}
		for _, use := range node.Uses {
			defs := current[use.Name]
			if len(defs) == 0 {
				facts = append(facts, Fact{
					Var: use.Name, UseNode: node.ID, UseLine: node.Line, Context: use.Context,
				})
			}
			ordered := make([]string, 0, len(defs))
			for defID := range defs {
				ordered = append(ordered, defID)
			}
			sort.Strings(ordered)
			for _, defID := range ordered {
				meta := defMeta[defID][use.Name]
				defNode := defID
				defLine := meta.line
				defKind := meta.kind
				facts = append(facts, Fact{
					Var: use.Name, DefNode: &defNode, DefLine: &defLine, DefKind: &defKind,
					UseNode: node.ID, UseLine: node.Line, Context: use.Context,
				})
			}
		}
		for _, d := range node.Defs {
			current[d.Name] = map[string]bool{node.ID: true}
		}
	}
	sort.SliceStable(facts, func(i, j int) bool {
		if facts[i].UseLine != facts[j].UseLine {
			return facts[i].UseLine < facts[j].UseLine
		}
		if facts[i].UseNode != facts[j].UseNode {
			return facts[i].UseNode < facts[j].UseNode
		}
		if facts[i].Var != facts[j].Var {
			return facts[i].Var < facts[j].Var
		}
		return defLineValue(facts[i]) < defLineValue(facts[j])
	})
	return facts
}

func defLineValue(f Fact) int {
	if f.DefLine == nil {
		return 0
	}
	return *f.DefLine
}

func sameDefMap(a, b map[string]map[string]bool) bool {
	if len(a) != len(b) {
		return false
	}
	for name, defs := range a {
		other, ok := b[name]
		if !ok || len(defs) != len(other) {
			return false
		}
		for defID := range defs {
			if !other[defID] {
				return false
			}
		}
	}
	return true
}

func paramsOf(fn *ast.FuncDecl) []string {
	params := make([]string, 0)
	for _, field := range fn.Type.Params.List {
		for _, name := range field.Names {
			params = append(params, name.Name)
		}
	}
	return params
}

func extractFunction(e *Extractor, fn *ast.FuncDecl) *Function {
	e.funcName = fn.Name.Name
	e.exitID = fmt.Sprintf("go.%s.exit", fn.Name.Name)
	params := paramsOf(fn)
	e.localVars = make(map[string]bool, len(params))
	for _, p := range params {
		e.localVars[p] = true
	}
	defs := make([]Def, 0, len(params))
	for _, p := range params {
		defs = append(defs, Def{Name: p, Kind: "param"})
	}
	entry := e.addNode("entry", fn, "func "+fn.Name.Name+"(...)", []string{"entry"}, defs, nil)
	e.nodes = append(e.nodes, &Node{
		ID: e.exitID, Kind: "exit", Line: e.endLine(fn), EndLine: e.endLine(fn),
		Text: "return", Ops: []string{"exit"}, Defs: []Def{}, Uses: []Use{},
	})
	bodyOut := e.buildBlock(fn.Body.List, []flow{{src: entry.ID, kind: "seq"}})
	for _, out := range bodyOut {
		e.edges = append(e.edges, Edge{From: out.src, To: e.exitID, Kind: "seq"})
	}

	reachable := map[string]bool{}
	stack := []string{entry.ID}
	adjacency := map[string][]string{}
	for _, edge := range e.edges {
		adjacency[edge.From] = append(adjacency[edge.From], edge.To)
	}
	for len(stack) > 0 {
		current := stack[len(stack)-1]
		stack = stack[:len(stack)-1]
		if reachable[current] {
			continue
		}
		reachable[current] = true
		stack = append(stack, adjacency[current]...)
	}
	for _, node := range e.nodes {
		node.Reachable = reachable[node.ID]
	}
	facts := computeDefUse(e.nodes, e.edges, entry.ID, params)
	sort.Strings(e.unsupported)
	if e.calls == nil {
		e.calls = []Call{}
	}
	if e.regions == nil {
		e.regions = []Region{}
	}
	if e.coarse == nil {
		e.coarse = []string{}
	}
	if e.unsupported == nil {
		e.unsupported = []string{}
	}
	return &Function{
		Name: fn.Name.Name, Line: e.line(fn.Pos()), EndLine: e.endLine(fn),
		Params: params, Nodes: e.nodes, Edges: e.edges, DefUse: facts,
		Calls: e.calls, Regions: e.regions, Coarse: e.coarse,
		Unsupported: e.unsupported, ReachableNodes: len(reachable),
	}
}

func extractFile(path string, functionNames []string) (*FileOut, error) {
	src, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	fset := token.NewFileSet()
	file, err := parser.ParseFile(fset, path, src, parser.ParseComments)
	if err != nil {
		return nil, err
	}
	funcs := map[string]*ast.FuncDecl{}
	for _, decl := range file.Decls {
		if fn, ok := decl.(*ast.FuncDecl); ok && fn.Body != nil {
			funcs[fn.Name.Name] = fn
		}
	}
	out := &FileOut{
		File: path, Functions: map[string]*Function{},
	}
	sum := sha256.Sum256(src)
	out.SHA256 = hex.EncodeToString(sum[:])
	for _, name := range functionNames {
		fn := funcs[name]
		if fn == nil {
			return nil, fmt.Errorf("go function not found: %s in %s", name, path)
		}
		extractor := &Extractor{fset: fset, file: file, src: src, funcs: funcs}
		out.Functions[name] = extractFunction(extractor, fn)
	}
	return out, nil
}

func main() {
	file := flag.String("file", "", "Go source file")
	functions := flag.String("func", "", "comma-separated function names")
	flag.Parse()
	if *file == "" || *functions == "" {
		fmt.Fprintln(os.Stderr, "usage: cfg_dfg_go_extract -file <file.go> -func <a,b>")
		os.Exit(2)
	}
	names := make([]string, 0)
	for _, name := range strings.Split(*functions, ",") {
		if strings.TrimSpace(name) != "" {
			names = append(names, strings.TrimSpace(name))
		}
	}
	out, err := extractFile(*file, names)
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	encoder := json.NewEncoder(os.Stdout)
	encoder.SetIndent("", "  ")
	encoder.SetEscapeHTML(false)
	if err := encoder.Encode(out); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
