import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import test from 'node:test';

function sourceFiles(directory: string): string[] {
  return readdirSync(directory, { withFileTypes: true }).flatMap((entry) => {
    const path = join(directory, entry.name);
    return entry.isDirectory()
      ? sourceFiles(path)
      : /\.(css|tsx?)$/.test(entry.name)
        ? [path]
        : [];
  });
}

void test('Inter is bundled locally with variable weights and its license', () => {
  const html = readFileSync('index.html', 'utf8');
  assert.match(html, /rel="preload"[\s\S]*href="\/fonts\/inter-v4\.1\.woff2"/);
  assert.doesNotMatch(html, /fonts\.googleapis\.com|fonts\.gstatic\.com/);
  const css = readFileSync('src/app/styles/base.css', 'utf8');
  for (const file of ['inter-v4.1.woff2', 'inter-italic-v4.1.woff2']) {
    assert.ok(css.includes(`/fonts/${file}`), file);
    const bytes = readFileSync(`public/fonts/${file}`);
    assert.equal(bytes.subarray(0, 4).toString(), 'wOF2', file);
  }
  assert.match(css, /font-weight:\s*100 900/);
  assert.match(css, /font-display:\s*swap/);
  assert.match(
    readFileSync('public/fonts/OFL.txt', 'utf8'),
    /SIL OPEN FONT LICENSE/,
  );
});

void test('body and form controls share the interface font', () => {
  const css = readFileSync('src/app/styles/base.css', 'utf8');
  assert.match(css, /body\s*\{[^}]*font-family:\s*'Inter',\s*sans-serif;/);
  assert.match(
    css,
    /button,\s*input,\s*textarea,\s*select\s*\{\s*font-family:\s*inherit;/,
  );
});

void test('legacy interface fonts cannot override Inter; code remains monospace', () => {
  for (const path of sourceFiles('src')) {
    assert.doesNotMatch(readFileSync(path, 'utf8'), /Manrope|Unbounded/, path);
  }
  const code = readFileSync(
    'src/shared/ui/syntax-highlighted-code/SyntaxHighlightedCode.tsx',
    'utf8',
  );
  assert.match(code, /JetBrains_Mono/);
  assert.match(code, /monospace/);
  const mermaid = readFileSync(
    'src/shared/ui/mermaid-diagram/mermaid-renderer.ts',
    'utf8',
  );
  assert.match(mermaid, /fontFamily:\s*'"Inter", Arial, sans-serif'/);
  const print = readFileSync(
    'src/entities/course/lib/print-lesson-summary.ts',
    'utf8',
  );
  assert.ok(print.includes('/fonts/inter-v4.1.woff2'));
  assert.ok(print.includes('document.fonts.ready'));
});
