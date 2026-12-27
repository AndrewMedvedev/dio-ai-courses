import { build } from 'esbuild';
import { mkdtemp, rm, rmdir } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { spawnSync } from 'node:child_process';

const directory = await mkdtemp(join(tmpdir(), 'course-state-tests-'));
const documentsOnly = process.env.DOCUMENTS_ONLY === '1';
const allOutputs = [join(directory, 'state.cjs'), join(directory, 'dnd.cjs'), join(directory, 'home.cjs'), join(directory, 'documents.cjs'), join(directory, 'notifications.cjs'), join(directory, 'notificationLifecycle.cjs'), join(directory, 'feedback.cjs'), join(directory, 'lessonChat.cjs'), join(directory, 'contextualRequest.cjs'), join(directory, 'lessonWorkspace.cjs')];
const outputs = documentsOnly ? [allOutputs[3]] : allOutputs;
try {
  if (!documentsOnly) await build({
    entryPoints: { state: 'src/app/state-persistence.test.tsx', dnd: 'src/pages/dnd-course/model/draft.test.ts', home: 'src/pages/home/ui/HomePage.test.tsx', notifications: 'src/entities/notification/api/notification-stream.test.ts', notificationLifecycle: 'src/app/notification-lifecycle.test.tsx', feedback: 'src/app/feedback.test.tsx', lessonChat: 'src/widgets/lesson-chat-workspace/ui/selection.test.ts', contextualRequest: 'src/features/lesson-mentor-chat/ui/contextual-request.test.ts' },
    outdir: directory, outExtension: { '.js': '.cjs' },
    bundle: true, platform: 'node', format: 'cjs', jsx: 'automatic',
    define: { 'import.meta.env': JSON.stringify({ DEV: false }), 'import.meta.glob': 'undefined', 'process.env.NODE_ENV': '"test"' },
    loader: { '.svg': 'text', '.png': 'dataurl' }, logLevel: 'warning',
  });
  await build({
    entryPoints: { documents: 'src/features/create-course-chat/ui/document-library.test.tsx' },
    outdir: directory, outExtension: { '.js': '.cjs' }, bundle: true,
    platform: 'node', format: 'cjs', jsx: 'automatic',
    define: { 'import.meta.env': JSON.stringify({ DEV: false }), 'import.meta.glob': 'undefined', 'process.env.NODE_ENV': '"test"' },
    loader: { '.svg': 'text', '.png': 'dataurl' }, logLevel: 'warning',
    plugins: [{
      name: 'test-portal',
      setup(pluginBuild) {
        pluginBuild.onResolve({ filter: /^react-dom$/ }, () => ({ path: 'test-react-dom-portal', namespace: 'test-portal' }));
        pluginBuild.onLoad({ filter: /.*/, namespace: 'test-portal' }, () => ({ contents: 'export function createPortal(children) { return children; }', loader: 'js' }));
      },
    }],
  });
  await build({
    entryPoints: {
      lessonWorkspace: 'src/widgets/lesson-chat-workspace/ui/LessonChatWorkspace.test.tsx',
    },
    outdir: directory,
    outExtension: { '.js': '.cjs' },
    bundle: true,
    platform: 'node',
    format: 'cjs',
    jsx: 'automatic',
    define: {
      'import.meta.env': JSON.stringify({ DEV: false }),
      'import.meta.glob': 'undefined',
      'process.env.NODE_ENV': '"test"',
    },
    loader: { '.svg': 'text', '.png': 'dataurl' },
    logLevel: 'warning',
    plugins: [
      {
        name: 'workspace-test-portal',
        setup(pluginBuild) {
          pluginBuild.onResolve({ filter: /^react-dom$/ }, () => ({
            path: 'workspace-test-react-dom-portal',
            namespace: 'workspace-test-portal',
          }));
          pluginBuild.onLoad(
            { filter: /.*/, namespace: 'workspace-test-portal' },
            () => ({
              contents:
                'export function createPortal(children) { return children; }',
              loader: 'js',
            }),
          );
        },
      },
    ],
  });
  // React scheduler оставляет MessagePort в имитации браузера после завершения тестов.
  const testNamePattern = process.env.TEST_NAME_PATTERN;
  const result = spawnSync(process.execPath, ['--test', '--test-force-exit', '--test-timeout=30000', ...(testNamePattern ? [`--test-name-pattern=${testNamePattern}`] : []), ...outputs], { stdio: 'inherit' });
  process.exitCode = result.status ?? 1;
} finally {
  await Promise.all(allOutputs.map((file) => rm(file, { force: true })));
  await rmdir(directory);
}
