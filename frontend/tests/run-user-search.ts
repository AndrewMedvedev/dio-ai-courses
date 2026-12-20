import { buildSync } from 'esbuild';
import { spawnSync } from 'node:child_process';
import { join } from 'node:path';
import { tmpdir } from 'node:os';
const outdir = join(tmpdir(), 'dio-user-search-tests');
buildSync({
  entryPoints: [
    'tests/user-search.test.ts',
    'tests/user-search-behavior.test.tsx',
  ],
  bundle: true,
  platform: 'node',
  format: 'cjs',
  outdir,
  define: { 'import.meta.env': '{}' },
  alias: { '@/shared/api': './tests/fixtures/api.ts', '@': './src' },
});
process.exitCode =
  spawnSync(
    process.execPath,
    [
      '--test',
      '--test-force-exit',
      join(outdir, 'user-search.test.js'),
      join(outdir, 'user-search-behavior.test.js'),
    ],
    { stdio: 'inherit' },
  ).status ?? 1;
