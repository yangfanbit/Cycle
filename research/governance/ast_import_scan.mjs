// ast_import_scan.mjs —— 用 TypeScript Compiler API 解析 src/ 下的 JS/TS AST，
// 输出所有可能读取产物 / 动态加载 / 测试 helper 中转的引用点。
//
// 由 research/governance/check_consumption_boundary.py 调用；只读，不写任何文件。
// 输出（stdout JSON）：{parser, typescript_version, files: [{file, parse_errors, refs}]}
// refs 每项：{kind, specifier|null, dynamic, line, base_import_meta_url?}
//   kind ∈ import / export / dynamic_import / require / vi_mock / import_meta_glob / fetch / new_url
import fs from 'node:fs';
import path from 'node:path';
import ts from 'typescript';

const EXTS = new Set(['.ts', '.tsx', '.js', '.jsx', '.mjs', '.cjs']);

function scriptKindFor(file) {
  if (file.endsWith('.tsx')) return ts.ScriptKind.TSX;
  if (file.endsWith('.jsx')) return ts.ScriptKind.JSX;
  if (file.endsWith('.js') || file.endsWith('.mjs') || file.endsWith('.cjs')) return ts.ScriptKind.JS;
  return ts.ScriptKind.TS;
}

function walk(dir, out) {
  let entries;
  try {
    entries = fs.readdirSync(dir, { withFileTypes: true });
  } catch {
    return;
  }
  entries.sort((a, b) => (a.name < b.name ? -1 : a.name > b.name ? 1 : 0));
  for (const ent of entries) {
    if (ent.name === 'node_modules' || ent.name === 'dist') continue;
    const full = path.join(dir, ent.name);
    if (ent.isDirectory()) {
      walk(full, out);
    } else if (ent.isFile() && EXTS.has(path.extname(ent.name))) {
      out.push(full);
    }
  }
}

function staticString(node) {
  if (!node) return null;
  if (ts.isStringLiteral(node) || ts.isNoSubstitutionTemplateLiteral(node)) return node.text;
  if (ts.isParenthesizedExpression(node)) return staticString(node.expression);
  if (ts.isBinaryExpression(node) && node.operatorToken.kind === ts.SyntaxKind.PlusToken) {
    const l = staticString(node.left);
    const r = staticString(node.right);
    if (l !== null && r !== null) return l + r;
    return null;
  }
  if (ts.isTemplateExpression(node)) {
    if (!node.templateSpans || node.templateSpans.length === 0) return node.head.text;
    return null;
  }
  return null;
}

function isImportMeta(node) {
  return Boolean(
    node &&
      ts.isMetaProperty(node) &&
      node.keywordToken === ts.SyntaxKind.ImportKeyword &&
      node.name &&
      node.name.text === 'meta',
  );
}

function isImportMetaUrl(node) {
  return Boolean(
    node &&
      ts.isPropertyAccessExpression(node) &&
      node.name.text === 'url' &&
      isImportMeta(node.expression),
  );
}

function scanFile(root, full) {
  const rel = path.relative(root, full).split(path.sep).join('/');
  const source = fs.readFileSync(full, 'utf8');
  const sf = ts.createSourceFile(rel, source, ts.ScriptTarget.Latest, true, scriptKindFor(full));
  const refs = [];
  const lineOf = (node) => sf.getLineAndCharacterOfPosition(node.getStart(sf)).line + 1;

  function push(kind, node, spec, extra) {
    refs.push({
      kind,
      specifier: spec,
      dynamic: spec === null,
      line: lineOf(node),
      ...(extra || {}),
    });
  }

  function visit(node) {
    if (ts.isImportDeclaration(node) && node.moduleSpecifier) {
      if (ts.isStringLiteralLike(node.moduleSpecifier)) {
        push('import', node, node.moduleSpecifier.text);
      } else {
        push('import', node, null);
      }
    } else if (ts.isExportDeclaration(node) && node.moduleSpecifier) {
      if (ts.isStringLiteralLike(node.moduleSpecifier)) {
        push('export', node, node.moduleSpecifier.text);
      } else {
        push('export', node, null);
      }
    } else if (
      ts.isImportEqualsDeclaration(node) &&
      ts.isExternalModuleReference(node.moduleReference) &&
      node.moduleReference.expression
    ) {
      push('require', node, staticString(node.moduleReference.expression));
    } else if (ts.isCallExpression(node)) {
      const expr = node.expression;
      if (expr.kind === ts.SyntaxKind.ImportKeyword) {
        const arg = node.arguments[0];
        push('dynamic_import', node, staticString(arg));
      } else if (ts.isIdentifier(expr) && expr.text === 'require') {
        const arg = node.arguments[0];
        push('require', node, staticString(arg));
      } else if (ts.isIdentifier(expr) && expr.text === 'fetch') {
        const arg = node.arguments[0];
        push('fetch', node, staticString(arg));
      } else if (
        ts.isPropertyAccessExpression(expr) &&
        expr.name.text === 'mock' &&
        ts.isIdentifier(expr.expression) &&
        expr.expression.text === 'vi'
      ) {
        const arg = node.arguments[0];
        push('vi_mock', node, staticString(arg));
      } else if (
        ts.isPropertyAccessExpression(expr) &&
        expr.name.text === 'glob' &&
        isImportMeta(expr.expression)
      ) {
        const arg = node.arguments[0];
        push('import_meta_glob', node, staticString(arg));
      } else if (
        ts.isElementAccessExpression(expr) &&
        isImportMeta(expr.expression) &&
        expr.argumentExpression &&
        ts.isStringLiteralLike(expr.argumentExpression) &&
        expr.argumentExpression.text === 'glob'
      ) {
        const arg = node.arguments[0];
        push('import_meta_glob', node, staticString(arg));
      }
    } else if (
      ts.isNewExpression(node) &&
      ts.isIdentifier(node.expression) &&
      node.expression.text === 'URL'
    ) {
      const args = node.arguments || [];
      const base = args[1] ? isImportMetaUrl(args[1]) : false;
      push('new_url', node, staticString(args[0]), { base_import_meta_url: base });
    }
    ts.forEachChild(node, visit);
  }

  visit(sf);
  const parseErrors = [];
  for (const d of sf.parseDiagnostics || []) {
    parseErrors.push({
      line: d.start != null ? sf.getLineAndCharacterOfPosition(d.start).line + 1 : null,
      message: ts.flattenDiagnosticMessageText(d.messageText, ' '),
    });
  }
  refs.sort((a, b) =>
    a.line - b.line || a.kind.localeCompare(b.kind) ||
    String(a.specifier ?? '').localeCompare(String(b.specifier ?? '')));
  return { file: rel, parse_errors: parseErrors, refs };
}

function main() {
  const root = path.resolve(process.argv[2] || '.');
  const src = path.join(root, 'src');
  const files = [];
  walk(src, files);
  files.sort((a, b) => {
    const ra = path.relative(root, a).split(path.sep).join('/');
    const rb = path.relative(root, b).split(path.sep).join('/');
    return ra < rb ? -1 : ra > rb ? 1 : 0;
  });
  const out = {
    parser: 'typescript-compiler-api',
    typescript_version: ts.version,
    files: files.map((f) => scanFile(root, f)),
  };
  process.stdout.write(JSON.stringify(out));
}

main();
