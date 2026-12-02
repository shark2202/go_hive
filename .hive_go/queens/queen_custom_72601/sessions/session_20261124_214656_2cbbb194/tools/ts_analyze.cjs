const ts = require('typescript');
const fs = require('fs'), path = require('path');

const ROOT = path.resolve('src');
function walkDir(d, out=[]) {
  for (const e of fs.readdirSync(d, {withFileTypes:true})) {
    const p = path.join(d, e.name);
    if (e.isDirectory()) walkDir(p, out);
    else if (/\.(ts|tsx)$/.test(e.name)) out.push(p);
  }
  return out;
}
const files = walkDir(ROOT);
const isTest = f => /\.test\.(ts|tsx)$/.test(f) || /\.spec\./.test(f);

// ---------- part 1: ancestor conditions around navigate("/org-chart") ----------
function analyzeAncestors(file, target) {
  const src = fs.readFileSync(file, 'utf8');
  const sf = ts.createSourceFile(file, src, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
  const parents = new Map();
  (function visit(n){ ts.forEachChild(n, c => { parents.set(c, n); visit(c); }); })(sf);
  const hits = [];
  (function visit(n){
    if (ts.isCallExpression(n) && ts.isIdentifier(n.expression) && n.expression.text === 'navigate'
        && n.arguments.length && ts.isStringLiteral(n.arguments[0]) && n.arguments[0].text === target) {
      const chain = [];
      let p = parents.get(n);
      while (p) {
        let kind = ts.SyntaxKind[p.kind];
        let note = null;
        if (ts.isJsxExpression(p) && p.expression) {
          if (ts.isBinaryExpression(p.expression) && p.expression.operatorToken.kind === ts.SyntaxKind.AmpersandAmpersandToken) { kind = 'JSX_CONDITIONAL_&&'; note = p.expression.getText().slice(0,60); }
          if (ts.isConditionalExpression(p.expression)) { kind = 'JSX_TERNARY'; note = p.expression.getText().slice(0,60); }
        }
        if (ts.isIfStatement(p)) { kind = 'IF_STATEMENT'; note = p.expression.getText().slice(0,60); }
        if (ts.isConditionalExpression(p)) { kind = 'TERNARY'; note = 'cond='+p.condition.getText().slice(0,60); }
        if (kind === 'JSX_CONDITIONAL_&&' || kind === 'JSX_TERNARY' || kind === 'IF_STATEMENT' || kind === 'TERNARY') {
          const {line} = sf.getLineAndCharacterOfPosition(p.getStart(sf));
          chain.push({line: line+1, kind, note});
        }
        p = parents.get(p);
      }
      const {line} = sf.getLineAndCharacterOfPosition(n.getStart(sf));
      hits.push({line: line+1, guards: chain});
    }
    ts.forEachChild(n, visit);
  })(sf);
  return hits;
}

console.log('=== PART 1: navigate("/org-chart") 的祖先条件 ===');
for (const f of ['src/components/Sidebar.tsx', 'src/App.tsx', 'src/pages/queen-profile.tsx']) {
  const abs = path.resolve(f);
  if (!fs.existsSync(abs)) continue;
  const hits = analyzeAncestors(abs, '/org-chart');
  console.log(f, JSON.stringify(hits, null, 1));
}

// ---------- part 2: extract API call paths ----------
const API_METHODS = new Set(['get','post','put','patch','delete']);
const calls = [];
for (const f of files) {
  if (isTest(f)) continue;
  const src = fs.readFileSync(f, 'utf8');
  const sf = ts.createSourceFile(f, src, ts.ScriptTarget.Latest, true, f.endsWith('.tsx') ? ts.ScriptKind.TSX : ts.ScriptKind.TS);
  (function visit(n){
    if (ts.isCallExpression(n)) {
      const callee = n.expression;
      let kind = null;
      if (ts.isPropertyAccessExpression(callee) && ts.isIdentifier(callee.expression) && callee.expression.text === 'api' && API_METHODS.has(callee.name.text)) kind = 'api.'+callee.name.text;
      else if (ts.isIdentifier(callee) && (callee.text === 'subscribeSse' || callee.text === 'apiUrl')) kind = callee.text;
      if (kind && n.arguments.length) {
        const a = n.arguments[0];
        let p = null;
        if (ts.isStringLiteral(a) || ts.isNoSubstitutionTemplateLiteral(a)) p = a.text;
        else if (ts.isTemplateExpression(a)) {
          let s = a.head.text;
          for (const sp of a.templateSpans) s += '${}' + sp.literal.text;
          p = s;
        }
        if (p) {
          const {line} = sf.getLineAndCharacterOfPosition(n.getStart(sf));
          calls.push({file: path.relative(ROOT, f), line: line+1, kind, path: p});
        }
      }
    }
    ts.forEachChild(n, visit);
  })(sf);
}
fs.writeFileSync('/tmp/frontend_calls.json', JSON.stringify(calls, null, 1));
console.log('\n=== PART 2: 前端调用点 ===');
console.log('total call sites:', calls.length);
const byKind = {};
for (const c of calls) byKind[c.kind] = (byKind[c.kind]||0)+1;
console.log(byKind);
