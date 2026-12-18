/// <reference types="node" />
import assert from 'node:assert/strict';
import { test, beforeEach } from 'node:test';
import {
  act,
  create,
  type ReactTestRenderer,
  type ReactTestInstance,
} from 'react-test-renderer';
import { indexedDB } from 'fake-indexeddb';
import { useState, type ReactElement } from 'react';
import { EmailRowsField, useEmailRows } from '@/features/invite';
import { PageLoadBoundary } from '@/app/router';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';
import { apiFetch, attachmentsApi, requestJson } from '@/shared/api';
import { createRenderCandidates } from '@/shared/ui/mermaid-diagram';
import { getMediaUrl, MEDIA_FOLDERS } from '@/shared/lib/media';
import { fetchModelsPage } from '@/entities/ai-model';
import {
  ContentBlocks,
  getCourseLearningStructure,
  getLessonById,
  getLessonContentBlocks,
  forgetLessonTheory,
  useStudentStore,
  getSelectedCourse,
  getRouteState,
  EMPTY_COURSE,
} from '@/entities/course';
import { CourseViewer } from '@/pages/course-view';
import { AuthPage } from '@/pages/auth';
import {
  getResumeLessonId,
  useCourseProgress,
} from '@/features/course-progress';
import type { LessonProgress } from '@/entities/progress';
import { useRefreshOnReturn } from '@/shared/lib/use-refresh-on-return';
import {
  CreatorChatView,
  CreatorTrainingView,
  useTrainingStore,
} from '@/features/create-course-chat';
import { CourseCatalog } from '@/widgets/course-catalog';
import { Breadcrumbs } from '@/widgets/breadcrumbs';
import { CourseNavigationTree } from '@/entities/course';
import { useUiLayoutStore } from '@/shared/lib/ui-layout';
import { Select } from '@/shared/ui/select';
import {
  LessonContentEditor,
  type LessonContentChange,
} from '@/features/edit-lesson-content';
import {
  useSessionStore,
  usePermissionStore,
  COURSE_PERMISSIONS,
  getPersistenceScope,
} from '@/entities/session';
import {
  createAgentConversationKey,
  useAgentStore,
} from '@/entities/agent-chat';
import {
  generationJobKey,
  useGenerationJobsStore,
} from '@/entities/generation-job';
import {
  LessonPracticeAgent,
  LessonTestAgent,
} from '@/features/lesson-assessment';
import { draftKey, useEditorDraftStore } from '@/features/edit-course-draft';
import {
  useLocalState,
  readStoredFiles,
  writeStoredFiles,
} from '@/shared/lib/storage';

class MemoryStorage implements Storage {
  private values = new Map<string, string>();
  failWrites = false;
  get length() {
    return this.values.size;
  }
  clear() {
    this.values.clear();
  }
  getItem(key: string) {
    return this.values.get(key) ?? null;
  }
  key(index: number) {
    return [...this.values.keys()][index] ?? null;
  }
  removeItem(key: string) {
    this.values.delete(key);
  }
  setItem(key: string, value: string) {
    if (this.failWrites)
      throw new DOMException('Quota exceeded', 'QuotaExceededError');
    this.values.set(key, value);
  }
}
const storage = new MemoryStorage();
const events = new EventTarget();
Object.assign(globalThis, {
  indexedDB,
  window: Object.assign(events, {
    localStorage: storage,
    location: new URL('http://localhost/'),
    matchMedia: () => ({
      matches: false,
      addEventListener() {},
      removeEventListener() {},
    }),
    setTimeout,
    clearTimeout,
    requestAnimationFrame: (callback: FrameRequestCallback) =>
      setTimeout(() => callback(0), 0),
    cancelAnimationFrame: clearTimeout,
  }),
});
let calls: string[] = [];
let responder: (
  url: string,
  options?: RequestInit,
) => Response | Promise<Response>;
globalThis.fetch = (input, options) => {
  const url =
    typeof input === 'string'
      ? input
      : input instanceof URL
        ? input.href
        : input.url;
  calls.push(url);
  return Promise.resolve(responder(url, options));
};
beforeEach(() => {
  calls = [];
  storage.failWrites = false;
  useSessionStore.setState({
    user: { id: 'student-a' },
    identity: null,
    organizationId: 'org-a',
    membershipId: 'member-a',
  });
  storage.setItem(
    'aicolab_session',
    JSON.stringify({
      accessToken: 'mock-only',
      expiresAt: Date.now() / 1000 + 3600,
    }),
  );
  responder = (url) => {
    if (url.includes('/lessons/'))
      return Response.json({
        id: url.split('/').pop(),
        title: 'Current lesson',
      });
    if (url.includes('/agents/check/'))
      return Response.json({ score: 95, ai_feedback: 'Решение верное' });
    if (url.includes('/agents/practices/'))
      return Response.json({
        practice_id: 'practice-mock',
        practice: { title: 'Mock practice', allowed_extensions: ['.py'] },
      });
    if (url.includes('/agents/tests/'))
      return Response.json({
        practice_id: 'test-mock',
        practice: {
          test_type: 'multiple_choice',
          questions: [{ text: '2 + 2?', options: ['4', '5'] }],
        },
      });
    throw new Error(`Unexpected request blocked: ${url}`);
  };
});

const tick = () => new Promise<void>((resolve) => setTimeout(resolve, 15));
async function render(element: ReactElement) {
  let renderer!: ReactTestRenderer;
  await act(async () => {
    renderer = create(element);
    await tick();
  });
  return renderer;
}
const click = async (button: ReactTestInstance) => {
  for (
    let attempt = 0;
    button.props.disabled === true && attempt < 30;
    attempt += 1
  ) {
    await act(tick);
  }
  assert.equal(button.props.disabled === true, false);
  await act(async () => {
    await (button.props.onClick as () => Promise<void>)();
    await tick();
  });
};
function button(renderer: ReactTestRenderer, text: string) {
  return renderer.root.findAllByType('button').find((item) =>
    item.children
      .filter((child) => typeof child === 'string')
      .join('')
      .includes(text),
  )!;
}
const assessmentKey = (lesson: string, kind = 'practice') =>
  `lesson-assessment:${getPersistenceScope()}:module:${lesson}:${kind}:v1`;
async function unmount(renderer: ReactTestRenderer) {
  act(() => renderer.unmount());
  await tick();
}

const mediaUserId = '11111111-1111-4111-8111-111111111111';
const mediaUploadId = '22222222-2222-4222-8222-222222222222';
const mediaObjectId = '33333333-3333-4333-8333-333333333333';
const mediaKey = `course-images/${mediaObjectId}/${mediaUploadId}.png`;
const mediaStorageUrl = 'https://storage.example.test/media.png';

void test('login opens My Courses by default and preserves an explicit destination', async (context) => {
  const { accessToken, expiresAt } = useSessionStore.getState();
  context.after(() => useSessionStore.setState({ accessToken, expiresAt }));
  useSessionStore.setState({
    accessToken: 'mock-only',
    expiresAt: Date.now() / 1000 + 3600,
  });

  function Destination() {
    const { pathname, search, hash } = useLocation();
    return <output>{pathname + search + hash}</output>;
  }

  for (const [login, destination] of [
    ['/login', '/my-courses'],
    ['/login?redirect=%2Fregister', '/my-courses'],
    ['/login?redirect=%2F%2Fexample.test', '/my-courses'],
    [
      '/login?redirect=%2Fprofile%3Ftab%3Dgroups%23members',
      '/profile?tab=groups#members',
    ],
  ]) {
    const renderer = await render(
      <MemoryRouter initialEntries={[login]}>
        <Routes>
          <Route path="/login" element={<AuthPage />} />
          <Route path="*" element={<Destination />} />
        </Routes>
      </MemoryRouter>,
    );
    try {
      assert.deepEqual(renderer.root.findByType('output').children, [
        destination,
      ]);
    } finally {
      await unmount(renderer);
    }
  }
});

void test('avatar sends size and SHA-256, confirms by upload id, and saves the returned object path', async (context) => {
  const file = new File(['abc'], 'avatar.png', { type: 'image/png' });
  const avatarUrl = getMediaUrl(mediaUserId, MEDIA_FOLDERS.AVATAR, mediaKey);
  assert.ok(avatarUrl.endsWith(`/${mediaKey}`));
  assert.ok(
    getMediaUrl(mediaUserId, MEDIA_FOLDERS.AVATAR, 'old.png').endsWith(
      `/avatar/${mediaUserId}/old.png`,
    ),
  );
  const absoluteAvatarUrl = new URL(avatarUrl, window.location.origin).href;
  const { accessToken } = useSessionStore.getState();
  context.after(() => useSessionStore.setState({ accessToken }));
  useSessionStore.setState({
    user: { id: mediaUserId },
    accessToken: 'mock-only',
  });
  responder = (url, options) => {
    const headers = new Headers(options?.headers);
    if (url === mediaStorageUrl) {
      assert.equal(options?.method, 'PUT');
      assert.equal(options?.body, file);
      assert.equal(headers.get('Content-Type'), 'image/png');
      assert.equal(headers.get('X-Upload-Header'), 'mock-value');
      assert.equal(headers.get('Authorization'), null);
      assert.equal(options?.credentials, 'omit');
      return new Response(null, { status: 200 });
    }
    assert.equal(headers.get('Authorization'), 'Bearer mock-only');
    if (url.endsWith('/attachments/presigned-upload')) {
      assert.equal(options?.method, 'POST');
      assert.ok(typeof options?.body === 'string');
      assert.deepEqual(JSON.parse(options.body), {
        filename: 'avatar.png',
        folder: 'avatar',
        content_type: 'image/png',
        size_bytes: 3,
        sha256:
          'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad',
      });
      return Response.json({
        id: mediaUploadId,
        upload: {
          url: mediaStorageUrl,
          method: 'PUT',
          headers: {
            'Content-Type': 'image/png',
            'X-Upload-Header': 'mock-value',
          },
          expiresIn: 1800,
        },
      });
    }
    if (url.endsWith(`/attachments/confirm-upload/${mediaUploadId}`)) {
      assert.equal(options?.method, 'POST');
      assert.equal(options?.body, undefined);
      return Response.json(
        { id: mediaObjectId, storage_key: mediaKey },
        { status: 201 },
      );
    }
    assert.ok(url.endsWith('/users/me'));
    if (options?.method === 'PATCH') {
      assert.ok(typeof options.body === 'string');
      assert.deepEqual(JSON.parse(options.body), {
        avatarUrl: absoluteAvatarUrl,
      });
    }
    return Response.json({ id: mediaUserId, avatarUrl: absoluteAvatarUrl });
  };

  const user = await useSessionStore.getState().uploadAvatar(file);
  assert.equal(user.avatarUrl, avatarUrl);
  const reloadedUser = await useSessionStore.getState().loadCurrentUser();
  assert.equal(reloadedUser?.avatarUrl, avatarUrl);
  assert.deepEqual(calls, [
    '/api/v1/attachments/presigned-upload',
    mediaStorageUrl,
    `/api/v1/attachments/confirm-upload/${mediaUploadId}`,
    '/api/v1/users/me',
    '/api/v1/users/me',
  ]);
});

void test('a rejected storage upload uses the file MIME fallback and skips confirmation', async () => {
  const file = new File(['image'], 'picture.png', { type: 'image/png' });
  responder = (url, options) => {
    if (url === mediaStorageUrl) {
      assert.equal(
        new Headers(options?.headers).get('Content-Type'),
        'image/png',
      );
      return new Response(null, { status: 403 });
    }
    assert.ok(url.endsWith('/attachments/presigned-upload'));
    return Response.json({
      id: mediaUploadId,
      upload: { url: mediaStorageUrl, method: 'PUT', headers: {} },
    });
  };
  await assert.rejects(
    attachmentsApi.uploadAttachment(
      file,
      MEDIA_FOLDERS.COURSE_IMAGES,
      mediaUserId,
    ),
    { code: 'STORAGE_PUT_403' },
  );
  assert.equal(calls.length, 2);
});

void test('attachment metadata and links use Bearer, and storage download omits credentials', async () => {
  responder = (url, options) => {
    const headers = new Headers(options?.headers);
    if (url === mediaStorageUrl) {
      assert.equal(headers.get('Authorization'), null);
      assert.equal(options?.credentials, 'omit');
      return new Response('image bytes');
    }
    assert.equal(headers.get('Authorization'), 'Bearer mock-only');
    if (url.endsWith(`/attachments/${mediaObjectId}/presigned-download`)) {
      return Response.json({ download_url: mediaStorageUrl });
    }
    assert.ok(url.endsWith(`/attachments/${mediaObjectId}`));
    return Response.json({ id: mediaObjectId, storage_key: mediaKey });
  };

  const attachment = await attachmentsApi.getAttachment(mediaObjectId);
  const blob = await attachmentsApi.fetchAttachmentBlob(mediaObjectId);
  assert.equal(attachment.storage_key, mediaKey);
  assert.equal(await blob.text(), 'image bytes');
});

void test('practice: draft, result and AI feedback survive remount and storage hydration without new POST', async () => {
  let page = await render(
    <LessonPracticeAgent moduleId="module" lessonId="practice-1" />,
  );
  await click(button(page, 'Получить задание'));
  act(() => {
    (
      page.root.findByType('textarea').props.onChange as (
        event: unknown,
      ) => void
    )({ target: { value: 'print(42)' } });
  });
  await unmount(page);
  page = await render(
    <LessonPracticeAgent moduleId="module" lessonId="practice-1" />,
  );
  assert.equal(page.root.findByType('textarea').props.value, 'print(42)');
  assert.equal(calls.length, 1);
  await click(button(page, 'Отправить работу'));
  assert.match(JSON.stringify(page.toJSON()), /Решение верное/);
  const saved = storage.getItem(assessmentKey('practice-1'))!;
  await unmount(page);
  storage.setItem(assessmentKey('practice-restored'), saved);
  page = await render(
    <LessonPracticeAgent moduleId="module" lessonId="practice-restored" />,
  );
  assert.match(JSON.stringify(page.toJSON()), /Решение верное/);
  assert.equal(page.root.findByType('textarea').props.value, 'print(42)');
  assert.equal(calls.length, 3);
  assert.equal(button(page, 'Отправлено').props.disabled, true);
  await click(button(page, 'Получить новое задание'));
  assert.equal(page.root.findByType('textarea').props.value, '');
  assert.doesNotMatch(JSON.stringify(page.toJSON()), /Решение верное/);
  assert.equal(calls.length, 4);
  await unmount(page);
});

void test('test: selected answers and checked result restore from localStorage', async () => {
  let page = await render(
    <LessonTestAgent moduleId="module" lessonId="test-1" />,
  );
  await click(button(page, 'Получить вопросы'));
  act(() => {
    (page.root.findAllByType('input')[0].props.onChange as () => void)();
  });
  await unmount(page);
  page = await render(<LessonTestAgent moduleId="module" lessonId="test-1" />);
  assert.equal(page.root.findAllByType('input')[0].props.checked, true);
  await click(button(page, 'Отправить ответы'));
  const saved = storage.getItem(assessmentKey('test-1', 'test'))!;
  await unmount(page);
  storage.setItem(assessmentKey('test-restored', 'test'), saved);
  page = await render(
    <LessonTestAgent moduleId="module" lessonId="test-restored" />,
  );
  assert.equal(button(page, 'Зачтено').props.disabled, true);
  assert.equal(calls.length, 3);
  await unmount(page);
});

void test('late response stays with its original lesson, request is not duplicated on remount', async () => {
  let resolve!: (response: Response) => void;
  responder = () =>
    new Promise<Response>((done) => {
      resolve = done;
    });
  let page = await render(
    <LessonPracticeAgent moduleId="module" lessonId="slow" />,
  );
  let request!: Promise<void>;
  act(() => {
    request = (
      button(page, 'Получить задание').props.onClick as () => Promise<void>
    )();
  });
  await unmount(page);
  page = await render(
    <LessonPracticeAgent moduleId="module" lessonId="slow" />,
  );
  assert.equal(button(page, 'Готовим задание').props.disabled, true);
  assert.equal(calls.length, 1);
  await act(async () => {
    page.update(<LessonPracticeAgent moduleId="module" lessonId="other" />);
    await tick();
  });
  await act(async () => {
    resolve(
      Response.json({
        practice_id: 'slow-id',
        practice: { title: 'Delayed practice' },
      }),
    );
    await request;
  });
  assert.doesNotMatch(JSON.stringify(page.toJSON()), /Delayed practice/);
  await act(async () => {
    page.update(<LessonPracticeAgent moduleId="module" lessonId="slow" />);
    await tick();
  });
  assert.match(JSON.stringify(page.toJSON()), /Delayed practice/);
  await unmount(page);
});

void test('reload during a check shows interrupted status and does not resend', async () => {
  storage.setItem(
    assessmentKey('interrupted'),
    JSON.stringify({
      version: 1,
      state: {
        value: {
          test: null,
          assignment: { title: 'Saved practice' },
          practiceId: 'saved-id',
          answers: {},
          questionIndex: 0,
          solution: 'saved answer',
          entryMode: 'text',
          result: null,
          operation: 'check',
          error: '',
        },
      },
    }),
  );
  const page = await render(
    <LessonPracticeAgent moduleId="module" lessonId="interrupted" />,
  );
  assert.match(JSON.stringify(page.toJSON()), /автоматически не повторяется/);
  assert.equal(calls.length, 0);
  await unmount(page);
});

void test('practice drafts are isolated by account and organization', async () => {
  const page = await render(
    <LessonPracticeAgent moduleId="module" lessonId="isolation" />,
  );
  await click(button(page, 'Получить задание'));
  act(() => {
    useSessionStore.setState({ user: { id: 'student-b' } });
  });
  assert.ok(button(page, 'Получить задание'));
  act(() => {
    useSessionStore.setState({
      user: { id: 'student-a' },
      organizationId: 'org-b',
    });
  });
  assert.ok(button(page, 'Получить задание'));
  act(() => {
    useSessionStore.setState({ organizationId: 'org-a' });
  });
  assert.match(JSON.stringify(page.toJSON()), /Mock practice/);
  assert.equal(calls.length, 1);
  await unmount(page);
});

void test('mentor history and chat_id are persisted; in-flight state never restores as loading', async () => {
  const key = createAgentConversationKey('mentor', 'course', 'lesson');
  const store = useAgentStore.getState();
  store.initializeConversation({ key, courseId: 'course', agent: 'mentor' });
  store.appendMessage(key, 'user', 'Explain this');
  store.appendMessage(key, 'assistant', 'Saved explanation');
  store.setChatId(key, 'saved-chat-id');
  useAgentStore.setState((state) => ({
    conversations: {
      ...state.conversations,
      [key]: {
        ...state.conversations[key],
        status: 'loading',
        activeRequestId: 123,
      },
    },
  }));
  await useAgentStore.persist.rehydrate();
  assert.equal(
    useAgentStore.getState().conversations[key].chatId,
    'saved-chat-id',
  );
  assert.equal(useAgentStore.getState().conversations[key].messages.length, 2);
  assert.equal(useAgentStore.getState().conversations[key].status, 'error');
  assert.equal(
    useAgentStore.getState().conversations[key].activeRequestId,
    null,
  );
  useSessionStore.setState({ user: { id: 'other-student' } });
  assert.notEqual(
    createAgentConversationKey('mentor', 'course', 'lesson'),
    key,
  );
  assert.equal(calls.length, 0);
});

void test('editor drafts restore and clear only for the current account', async () => {
  const draft = {
    kind: 'lesson' as const,
    courseId: 'course',
    entityId: 'lesson',
    entity: { title: 'Old' },
    changes: { title: 'Draft' },
  };
  useEditorDraftStore.getState().recordEdit(draft);
  const key = draftKey('lesson', 'lesson');
  await useEditorDraftStore.persist.rehydrate();
  assert.equal(
    useEditorDraftStore.getState().edits[key].changes.title,
    'Draft',
  );
  useSessionStore.setState({ user: { id: 'other-student' } });
  assert.equal(
    useEditorDraftStore.getState().getCourseEdits('course').length,
    0,
  );
  useEditorDraftStore.getState().clearCourse('course');
  useSessionStore.setState({ user: { id: 'student-a' } });
  assert.equal(
    useEditorDraftStore.getState().getCourseEdits('course').length,
    1,
  );
  useEditorDraftStore.getState().clearCourse('course');
  assert.equal(
    useEditorDraftStore.getState().getCourseEdits('course').length,
    0,
  );
});

void test('binary files round-trip through IndexedDB and are removed independently', async () => {
  const file = new File(['saved solution'], 'solution.py', {
    type: 'text/plain',
  });
  await writeStoredFiles('files-a', [{ file, name: file.name }]);
  const restored = await readStoredFiles<{ file: Blob; name: string }>(
    'files-a',
  );
  assert.equal(restored[0].name, 'solution.py');
  assert.equal(await restored[0].file.text(), 'saved solution');
  assert.deepEqual(await readStoredFiles('files-b'), []);
  await writeStoredFiles('files-a', []);
  assert.deepEqual(await readStoredFiles('files-a'), []);
});

void test('generation job keys are scoped and task identity survives hydration', async () => {
  const key = generationJobKey('module', 'course');
  useGenerationJobsStore.getState().startJob({
    key,
    kind: 'module',
    courseId: 'course',
    taskId: 'task-saved',
  });
  await useGenerationJobsStore.persist.rehydrate();
  assert.equal(
    useGenerationJobsStore.getState().getJob(key)?.taskId,
    'task-saved',
  );
  useSessionStore.setState({ user: { id: 'other-student' } });
  assert.equal(
    useGenerationJobsStore
      .getState()
      .getJob(generationJobKey('module', 'course')),
    null,
  );
});

void test('local drafts recover from malformed JSON and incompatible saved data', async () => {
  function Draft({ name }: { name: string }) {
    const [value] = useLocalState(name, 'initial');
    return <span>{value}</span>;
  }
  storage.setItem('broken-json', '{');
  storage.setItem(
    'broken-shape',
    JSON.stringify({ version: 1, state: { value: {} } }),
  );
  for (const name of ['broken-json', 'broken-shape']) {
    const page = await render(<Draft name={name} />);
    assert.match(JSON.stringify(page.toJSON()), /initial/);
    await unmount(page);
  }
});

void test('quota errors keep the current answer usable and report a warning instead of throwing', async () => {
  let warnings = 0;
  events.addEventListener('local-state-save-error', () => {
    warnings += 1;
  });
  function Draft() {
    const [value, setValue] = useLocalState('quota-test', 'before');
    return <button onClick={() => setValue('after')}>{value}</button>;
  }
  const page = await render(<Draft />);
  storage.failWrites = true;
  await click(button(page, 'before'));
  assert.match(JSON.stringify(page.toJSON()), /after/);
  assert.equal(warnings, 1);
  storage.failWrites = false;
  await unmount(page);
});

void test('uploaded solution restores with its filename and is checked without regenerating', async () => {
  const key = assessmentKey('file-restored');
  storage.setItem(
    key,
    JSON.stringify({
      version: 1,
      state: {
        value: {
          test: null,
          assignment: { title: 'File practice', allowed_extensions: ['.py'] },
          practiceId: 'file-id',
          answers: {},
          questionIndex: 0,
          solution: '',
          entryMode: 'file',
          result: null,
          operation: null,
          error: '',
        },
      },
    }),
  );
  await writeStoredFiles(key, [
    {
      data: new Blob(['print(1)'], { type: 'text/plain' }),
      name: 'saved.py',
      lastModified: 123,
    },
  ]);
  responder = async (url, options) => {
    if (url.includes('/lessons/'))
      return Response.json({ id: 'file-restored', title: 'Current lesson' });
    assert.match(url, /agents\/check\/practices\/file-id/);
    const form = options?.body as FormData;
    const file = form.get('file') as File;
    assert.equal(file.name, 'saved.py');
    assert.equal(await file.text(), 'print(1)');
    return Response.json({ score: 100, ai_feedback: 'File checked' });
  };
  const page = await render(
    <LessonPracticeAgent moduleId="module" lessonId="file-restored" />,
  );
  assert.match(JSON.stringify(page.toJSON()), /saved.py/);
  await click(button(page, 'Отправить работу'));
  assert.match(JSON.stringify(page.toJSON()), /File checked/);
  assert.equal(calls.length, 2);
  await unmount(page);
});

void test('creator retains the same conversation, brief and input when leaving and returning', async () => {
  useSessionStore.setState({ user: { id: 'creator-test' } });
  responder = (url) => {
    assert.match(url, /agents\/courses\/interviewer\//);
    return Response.json({
      content: 'What is your goal?',
      chat_id: 'creator-chat',
    });
  };
  const element = (
    <MemoryRouter>
      <CreatorChatView />
    </MemoryRouter>
  );
  let page = await render(element);
  act(() => {
    (
      page.root.findByType('textarea').props.onChange as (
        event: unknown,
      ) => void
    )({ target: { value: 'Python course' } });
  });
  const activeKey = `creator-active:${getPersistenceScope()}`;
  const activeId = storage.getItem(activeKey);
  assert.ok(activeId);
  const send = page.root
    .findAllByType('button')
    .find((item) => item.props['aria-label'] === 'Отправить')!;
  await click(send);
  act(() => {
    (
      page.root.findByType('textarea').props.onChange as (
        event: unknown,
      ) => void
    )({ target: { value: 'Unsent goal' } });
  });
  await unmount(page);
  page = await render(element);
  assert.equal(storage.getItem(activeKey), activeId);
  assert.equal(page.root.findByType('textarea').props.value, 'Unsent goal');
  assert.match(JSON.stringify(page.toJSON()), /Python course/);
  assert.equal(calls.length, 1);
  await unmount(page);
});

void test('catalog restores filters from the URL without changing API calls', async () => {
  const page = await render(
    <MemoryRouter
      initialEntries={['/courses?q=Python&level=beginner&topic=python']}
    >
      <CourseCatalog
        coursesData={[]}
        openCourse={() => {}}
        openCreator={() => {}}
        canReadCourse
      />
    </MemoryRouter>,
  );
  const input = page.root.findAllByType('input')[0];
  assert.equal(input.props.value, 'Python');
  const selects = page.root.findAllByType(Select);
  assert.equal(selects[0].props.value, 'beginner');
  assert.equal(selects[1].props.value, 'python');
  act(() => {
    (selects[0].props.onChange as (value: string) => void)('advanced');
  });
  assert.equal(page.root.findAllByType(Select)[0].props.value, 'advanced');
  assert.equal(page.root.findAllByType(Select)[1].props.value, 'python');
  assert.equal(calls.length, 0);
  await unmount(page);
});

void test('organization and model breadcrumbs show the current section name', async () => {
  for (const [path, label] of [
    ['/organizations', 'Организации'],
    ['/models', 'AI-модели'],
  ]) {
    const page = await render(
      <MemoryRouter initialEntries={[path]}>
        <Breadcrumbs />
      </MemoryRouter>,
    );
    assert.deepEqual(
      page.root.findByProps({ 'aria-current': 'page' }).children,
      [label],
    );
    await unmount(page);
  }
});

void test('legacy layout drops the profile tab and retains catalog and lesson preferences', async () => {
  const key = useUiLayoutStore.persist.getOptions().name;
  assert.ok(key);
  const previousStorage = storage.getItem(key);
  const previousLayout = useUiLayoutStore.getState();

  storage.setItem(
    key,
    JSON.stringify({
      version: 2,
      state: {
        activeProfileTab: 'active-course',
        coursesPage: 3,
        scrollPositions: { '/courses': 180 },
        activeLessonTabs: { 'account:lesson': 'practice' },
      },
    }),
  );

  try {
    await useUiLayoutStore.persist.rehydrate();
    const layout = useUiLayoutStore.getState();
    assert.equal('activeProfileTab' in layout, false);
    assert.equal(layout.coursesPage, 3);
    assert.equal(layout.getScrollPosition('/courses'), 180);
    assert.equal(layout.getLessonActiveTab('account:lesson'), 'practice');
  } finally {
    useUiLayoutStore.setState(previousLayout);
    if (previousStorage === null) storage.removeItem(key);
    else storage.setItem(key, previousStorage);
  }
});

void test('training tree shares scoped lesson tabs and keeps other accounts separate', async () => {
  const lessonId = 'local-training-lesson';
  const tree = (scope: string) => (
    <CourseNavigationTree
      lessonTabScope={scope}
      selectedCourse={{
        title: 'Training',
        blocks: [{ id: 'module', lessons: [{ id: lessonId }], practice: [] }],
      }}
      selectedBlock={{ id: 'module' }}
      selectedLessonId={lessonId}
      completedLessons={{}}
      completedPractices={{}}
      openBlock={() => {}}
      openLesson={() => {}}
      openPractice={() => {}}
    />
  );
  let page = await render(tree('account-a'));
  await click(page.root.findByProps({ 'aria-label': 'Проверочные вопросы' }));
  assert.equal(
    useUiLayoutStore.getState().getLessonActiveTab(`account-a:${lessonId}`),
    'questions',
  );
  assert.equal(
    useUiLayoutStore.getState().getLessonActiveTab(`account-b:${lessonId}`),
    'theory',
  );
  assert.equal(
    useUiLayoutStore.getState().getLessonActiveTab(lessonId),
    'theory',
  );
  await unmount(page);
  page = await render(tree('account-a'));
  assert.equal(
    page.root.findByProps({ 'aria-label': 'Проверочные вопросы' }).props[
      'aria-pressed'
    ],
    true,
  );
  await unmount(page);
});

void test('resume keeps completed visits and falls back to the latest recorded lesson activity', () => {
  const course = {
    blocks: [
      { lessons: [{ id: 'one' }, { id: 'two' }] },
      { lessons: [{ id: 'three' }] },
    ],
  };
  const partial: LessonProgress = {
    id: 'p',
    lessonId: 'one',
    moduleProgressId: 'm',
    theoryCompletedAt: '2026-11-18T12:00:00Z',
    testCompletedAt: null,
    practiceCompletedAt: null,
  };
  const done: LessonProgress = {
    ...partial,
    testCompletedAt: '2026-11-18T13:00:00Z',
    practiceCompletedAt: '2026-11-18T14:00:00Z',
  };
  const recent = { ...partial, updatedAt: '2026-11-19T12:00:00Z' };
  assert.equal(getResumeLessonId(course, {}, null), null);
  assert.equal(getResumeLessonId(course, {}, 'deleted'), null);
  assert.equal(getResumeLessonId(course, {}, 'two'), 'two');
  assert.equal(getResumeLessonId(course, { one: partial }, null), 'one');
  assert.equal(
    getResumeLessonId(course, { one: done, two: recent }, 'one'),
    'one',
  );
  assert.equal(
    getResumeLessonId(
      course,
      { one: done, two: recent, three: partial },
      'deleted',
    ),
    'two',
  );
  assert.equal(
    getResumeLessonId(course, { one: done, two: recent, three: partial }, null),
    'two',
  );
  assert.equal(
    getResumeLessonId(course, { one: done, two: done, three: done }, 'two'),
    'two',
  );
  assert.equal(getResumeLessonId({ blocks: [] }, {}, 'two'), null);
});

for (const [index, tab] of [
  null,
  'Теория',
  'Проверочные вопросы',
  'Практика',
].entries()) {
  void test(`course entry ${tab ? `restores ${tab} on the last visited completed lesson` : 'opens the structure when there is no progress'}`, async () => {
    const courseId = `80000000-0000-4000-8000-00000000001${index}`;
    const moduleId = '80000000-0000-4000-8000-000000000003';
    const first = '80000000-0000-4000-8000-000000000004';
    const second = '80000000-0000-4000-8000-000000000005';
    const originalDocument = Object.getOwnPropertyDescriptor(
      globalThis,
      'document',
    );
    const originalPermissions = usePermissionStore.getState().permissions;
    Object.defineProperty(globalThis, 'document', {
      configurable: true,
      value: Object.assign(new EventTarget(), {
        visibilityState: 'hidden',
        hidden: true,
        documentElement: { clientWidth: 1440, dataset: {} },
      }),
    });
    usePermissionStore
      .getState()
      .setPermissions([COURSE_PERMISSIONS.COURSE_READ]);
    const basic = {
      id: courseId,
      title: 'Resume course',
      creatorId: 'other-user',
      modules: [{ id: moduleId }],
    };
    responder = (url) => {
      if (url.includes('/progress/')) {
        if (url.includes('/progress/lessons/'))
          return tab
            ? Response.json({
                id: 'p',
                updatedAt: url.endsWith(second)
                  ? '2026-11-19T12:00:00Z'
                  : '2026-11-18T12:00:00Z',
                theoryCompletedAt: '2026-11-18T12:00:00Z',
                testCompletedAt: '2026-11-18T12:00:00Z',
                practiceCompletedAt: '2026-11-18T12:00:00Z',
              })
            : Response.json({ detail: 'Not found' }, { status: 404 });
        return Response.json({ id: 'progress', percent: 0 });
      }
      if (url.includes('/members?')) return Response.json({ items: [basic] });
      if (url.endsWith(`/courses/${courseId}`)) return Response.json(basic);
      if (url.endsWith(`/modules/${moduleId}`))
        return Response.json({
          id: moduleId,
          lessons: [
            { id: first, title: 'Saved completed lesson' },
            { id: second, title: 'More recent progress' },
          ],
        });
      if (url.endsWith('/theory'))
        return tab && tab !== 'Теория'
          ? Response.json({ detail: 'Unavailable' }, { status: 503 })
          : Response.json([
              { content_type: 'text', md_content: 'Lesson text' },
            ]);
      if (url.endsWith(`/lessons/${first}`))
        return Response.json({ id: first, title: 'Saved completed lesson' });
      assert.fail(`Unexpected request: ${url}`);
    };
    const view = (path: string) => (
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/course/:courseId" element={<CourseViewer />} />
          <Route
            path="/course/:courseId/lesson/:lessonId"
            element={<CourseViewer />}
          />
        </Routes>
      </MemoryRouter>
    );
    let page: ReactTestRenderer | undefined;
    try {
      if (tab) {
        page = await render(view(`/course/${courseId}/lesson/${first}`));
        await act(tick);
        await click(page.root.findByProps({ 'aria-label': tab }));
        await unmount(page);
        page = undefined;
        // The resume record must restore the tab even if layout history was cleared.
        useUiLayoutStore.getState().clearLessonActiveTabs();
      }
      page = await render(view(`/course/${courseId}`));
      await act(tick);
      await click(
        button(page, tab ? 'Продолжить обучение' : 'Перейти к обучению'),
      );
      await act(tick);
      assert.equal(
        page.root.findAllByType(LessonTestAgent).length,
        tab === 'Проверочные вопросы' ? 1 : 0,
      );
      assert.equal(
        page.root.findAllByType(LessonPracticeAgent).length,
        tab === 'Практика' ? 1 : 0,
      );
      assert.equal(
        JSON.stringify(page.toJSON()).includes('Lesson text'),
        tab === 'Теория',
      );
      if (tab) {
        const tree = page.root.findByType(CourseNavigationTree);
        assert.equal(tree.props.selectedLessonId, first);
        assert.equal(
          tree.findByProps({ 'aria-label': tab }).props['aria-pressed'],
          true,
        );
        await unmount(page);
        page = undefined;
        useSessionStore.setState({ user: { id: 'different-account' } });
        assert.equal(
          storage.getItem(`course-resume:${getPersistenceScope()}:${courseId}`),
          null,
        );
      }
    } finally {
      if (page) await unmount(page);
      usePermissionStore.getState().setPermissions(originalPermissions);
      if (originalDocument)
        Object.defineProperty(globalThis, 'document', originalDocument);
      else Reflect.deleteProperty(globalThis, 'document');
    }
  });
}

void test('completed training can restart from Quick Start and replay again without old answers or real-course changes', async () => {
  const owner = 'training-replay-owner';
  useSessionStore.setState({ user: { id: owner } });
  const scope = getPersistenceScope();
  const draft = `training-creator:${scope}`;
  const readRun = () =>
    (
      JSON.parse(storage.getItem(`${draft}:lesson-run`)!) as {
        state: { value: number };
      }
    ).state.value;
  storage.setItem(
    `${draft}:finished`,
    JSON.stringify({ version: 1, state: { value: true } }),
  );
  storage.setItem(
    `training-lesson:${scope}:training-lesson-2:result`,
    JSON.stringify({ version: 1, state: { value: 'Учебный пример готов!' } }),
  );
  useUiLayoutStore
    .getState()
    .setLessonActiveTab(`${scope}:training-lesson-2`, 'practice');
  useUiLayoutStore
    .getState()
    .setLessonActiveTab('real-course-lesson', 'questions');
  useTrainingStore.setState({
    courses: {
      [owner]: {
        title: 'Saved example',
        answers: ['Saved example'],
        completed: true,
      },
    },
  });
  const view = (query: string) => (
    <MemoryRouter
      initialEntries={[
        `/quick-start/training?training=creator&lesson=1${query}`,
      ]}
    >
      <CreatorTrainingView />
    </MemoryRouter>
  );
  let page = await render(view('&start=1'));
  try {
    assert.equal(
      page.root.findByProps({ className: 'training-lesson' }).props[
        'data-training-lesson-step'
      ],
      0,
    );
    assert.equal(readRun(), 1);
    await click(button(page, 'Перейти к вопросам'));
    assert.equal(
      page.root.findByProps({ className: 'training-lesson' }).props[
        'data-training-lesson-step'
      ],
      3,
    );
    await unmount(page);
    page = await render(view(''));
    assert.equal(
      page.root.findByProps({ className: 'training-lesson' }).props[
        'data-training-lesson-step'
      ],
      3,
      'reload resumes the new attempt',
    );
    assert.equal(readRun(), 1);
    await click(page.root.findByProps({ 'data-training-finish': true }));
    await click(button(page, 'Повторить обучение'));
    assert.equal(
      page.root.findByProps({ className: 'training-lesson' }).props[
        'data-training-lesson-step'
      ],
      0,
    );
    assert.equal(readRun(), 2);
    assert.equal(
      useTrainingStore.getState().courses[owner].title,
      'Saved example',
    );
    assert.equal(
      useUiLayoutStore.getState().getLessonActiveTab('real-course-lesson'),
      'questions',
    );
    await click(page.root.findByProps({ 'data-training-finish': true }));
    await click(button(page, 'Повторить создание курса'));
    assert.equal(
      page.root.findAll((node) => node.props['data-training-step'] === 0)
        .length,
      1,
    );
    assert.equal(
      calls.length,
      0,
      'replaying training must not call the API or AI',
    );
  } finally {
    await unmount(page);
  }
});

void test('Quick Start resumes unfinished creator answers and clears its start marker', async () => {
  useSessionStore.setState({ user: { id: 'training-resume-owner' } });
  const draft = `training-creator:${getPersistenceScope()}`;
  storage.setItem(
    `${draft}:answers`,
    JSON.stringify({ version: 1, state: { value: ['My course'] } }),
  );
  storage.setItem(
    `${draft}:input`,
    JSON.stringify({ version: 1, state: { value: 'Unfinished answer' } }),
  );
  const page = await render(
    <MemoryRouter
      initialEntries={['/quick-start/training?training=creator&start=1']}
    >
      <CreatorTrainingView />
    </MemoryRouter>,
  );
  try {
    assert.equal(
      page.root.findAll((node) => node.props['data-training-step'] === 1)
        .length,
      1,
    );
    assert.equal(
      page.root.findByType('textarea').props.value,
      'Unfinished answer',
    );
    assert.equal(calls.length, 0);
  } finally {
    await unmount(page);
  }
});

const editorCourse = 'editor-course';

void test('sequence notes retry with escaped semicolons without changing valid syntax', () => {
  const source = [
    'sequenceDiagram',
    'A->>B: Ping',
    'note over A,B: первая часть; вторая часть',
    'Note left of B: #quot;текст#quot; #59; ещё; конец',
    'Note right of A: готово;',
  ].join('\n');
  const [first, retry] = createRenderCandidates(source);
  assert.ok(first.includes('первая часть; вторая часть'));
  assert.equal(
    retry,
    first
      .replace('часть; вторая', 'часть#59; вторая')
      .replace('ещё; конец', 'ещё#59; конец'),
  );
  assert.deepEqual(createRenderCandidates(retry), [retry]);
  assert.equal(
    createRenderCandidates('sequenceDiagram\nA->>B: Ping;B-->>A: Pong').length,
    1,
  );
});

void test('lesson layout recognizes structured Markdown without course-specific titles', async () => {
  const renderer = await render(
    <ContentBlocks
      blocks={[
        {
          content_type: 'text',
          md_content: [
            '## Другой заголовок',
            '',
            '1. Выберите файл',
            '2. Откройте **таблицу**',
            '',
            '## Справочник',
            '',
            '### Число',
            '',
            'Значение для расчётов.',
            '',
            '### Строка',
            '',
            'Последовательность символов.',
            '',
            '## Задачи',
            '',
            '4. Ссылка на [пример](https://example.com)',
            '5. Сравнение',
            '',
            '- **Ввод** — данные',
            '- **Вывод** — результат',
            '',
            'Ввод → **Расчёт** → Ответ',
            '',
            '1. принимает заявку;',
            '2. выполняет операцию — вычисляет сумму;',
            '3. возвращает ответ.',
            '',
            '## Свойства',
            '',
            '1. показатель;',
            '2. единица измерения.',
          ].join('\n'),
        },
      ]}
    />,
  );
  try {
    assert.equal(
      renderer.root.findAllByProps({ className: 'lesson-flow-step' }).length,
      8,
    );
    assert.equal(
      renderer.root.findAllByProps({ className: 'lesson-reading-row' }).length,
      9,
    );
    assert.ok(
      renderer.root
        .findAllByProps({ className: 'lesson-reading-row-number' })
        .some((node) => node.children.includes('04')),
    );
    assert.equal(renderer.root.findAllByType('a').length, 1);
  } finally {
    await unmount(renderer);
  }
});

void test('ordinary sections, separators and quoted flows share the lesson layout', async () => {
  const renderer = await render(
    <ContentBlocks
      blocks={[
        {
          content_type: 'text',
          md_content: [
            '## Первый раздел',
            '',
            'Кратко.',
            '',
            'Пояснение.',
            '',
            '---',
            '',
            '## Второй раздел',
            '',
            '> **А → Б → В**',
            '',
            '### Подраздел',
            '',
            'Основное.',
            '',
            '- Деталь',
            '',
            '---',
            '',
            '### Другой пункт',
            '',
            'Одна строка.',
          ].join('\n'),
        },
      ]}
    />,
  );
  try {
    assert.equal(
      renderer.root.findAllByProps({ className: 'lesson-flow-step' }).length,
      3,
    );
    assert.equal(renderer.root.findAllByType('details').length, 0);
    assert.equal(renderer.root.findAllByType('summary').length, 0);
    assert.ok(
      renderer.root
        .findAllByType('p')
        .some((node) => node.children.includes('Пояснение.')),
    );
    assert.ok(
      renderer.root
        .findAllByProps({ className: 'lesson-reading-row-body' })
        .some((node) => node.children.includes('Деталь')),
    );
    assert.equal(
      renderer.root.findAllByProps({ className: 'lesson-reading-row-title' })
        .length,
      3,
    );
  } finally {
    await unmount(renderer);
  }
});

void test('lesson formulas render loose TeX rows between display equations', async () => {
  const formula = [
    String.raw`\[i=p(N+1)\]`,
    String.raw`\text{Если }1\le i\le N\text{, то }\\`,
    String.raw`\sum_{i=1}^{10} x_i=3120\\`,
    String.raw`\[p_{95}=2000\ \text{ms}\]`,
  ].join('\n');
  const renderer = await render(
    <ContentBlocks blocks={[{ content_type: 'math_formula', formula }]} />,
  );
  try {
    assert.equal(
      renderer.root.findAllByProps({ className: 'katex-display' }).length,
      4,
    );
    assert.equal(
      renderer.root.findAllByProps({ className: 'katex-error' }).length,
      0,
    );
  } finally {
    await unmount(renderer);
  }
});

void test('lesson formulas render multiple LaTeX expressions and retain Markdown explanations', async () => {
  const formula = [
    '**Расчёт**',
    '',
    String.raw`\[\begin{aligned} SLI &= \frac{N_{good}}{N_{valid}} \\[4pt] B &= 1 - SLO \end{aligned}\]`,
    '',
    String.raw`В примере \(SLO = 0{,}999\).`,
    '',
    '```latex',
    String.raw`\[ B = 0{,}001 \]`,
    '```',
  ].join('\n');
  const renderer = await render(
    <ContentBlocks
      blocks={[
        {
          content_type: 'math_formula',
          formula,
          explanation: 'Бюджет ошибок.',
        },
      ]}
    />,
  );
  try {
    assert.equal(
      renderer.root.findAllByProps({ className: 'katex' }).length,
      3,
    );
    assert.equal(
      renderer.root.findAllByProps({ className: 'katex-display' }).length,
      2,
    );
    assert.ok(
      renderer.root
        .findAllByType('strong')
        .some((item) => item.children.includes('Расчёт')),
    );
    assert.ok(
      renderer.root
        .findAllByType('p')
        .some((item) => item.children.includes('Бюджет ошибок.')),
    );
  } finally {
    await unmount(renderer);
  }
});

void test('an empty lesson lets the author write a first block without inserting sample text', async () => {
  const changes: LessonContentChange[] = [];
  const page = await render(
    <LessonContentEditor
      courseId={editorCourse}
      lesson={{ id: 'manual-lesson-content', contentBlocks: [] }}
      allowEmptyLesson
      showInsertControls="after-last"
      onChange={(change) => changes.push(change)}
    />,
  );
  try {
    await click(button(page, 'Написать текст'));
    assert.equal(changes.length, 0);
    const textArea = page.root.findByType('textarea');
    assert.equal(textArea.props.value, '');
    act(() => {
      (textArea.props.onChange as (event: unknown) => void)({
        target: { value: '## Мой урок\n\nТекст автора.' },
      });
    });
    assert.deepEqual(changes[0]?.contentBlocks, [
      {
        content_type: 'text',
        ai_generated: false,
        md_content: '## Мой урок\n\nТекст автора.',
      },
    ]);
    assert.ok(button(page, 'Добавить блок'));
  } finally {
    await unmount(page);
  }
});

const editorBlocks = [
  { content_type: 'text', md_content: 'Original first block' },
  { content_type: 'text', md_content: 'Original second block' },
];
function editorInput(page: ReactTestRenderer) {
  return page.root
    .findAllByType('textarea')
    .find((item) => item.props['aria-label'] === 'Сообщение ИИ-редактору')!;
}
async function openEditor(page: ReactTestRenderer) {
  const preview = page.root.findAll(
    (item) =>
      typeof item.props['aria-label'] === 'string' &&
      item.props['aria-label'].startsWith('Редактировать блок 1:'),
  )[0];
  await click(preview);
  await click(button(page, 'ИИ-редактор'));
}
async function editorProposal(lessonId: string) {
  responder = (url) => {
    assert.match(url, /agents\/editor\/editor-course$/);
    return Response.json({
      chat_id: 'local-editor-chat',
      content: {
        content_type: 'text',
        md_content: 'Proposed first block',
        ai_generated: true,
      },
    });
  };
  const page = await render(
    <LessonContentEditor
      courseId={editorCourse}
      lesson={{ id: lessonId, contentBlocks: editorBlocks }}
      onChange={() => {}}
    />,
  );
  await openEditor(page);
  act(() => {
    (editorInput(page).props.onChange as (event: unknown) => void)({
      target: { value: 'Improve this block' },
    });
  });
  const send = page.root
    .findAllByType('button')
    .find((item) => item.props['aria-label'] === 'Отправить сообщение')!;
  await click(send);
  assert.match(JSON.stringify(page.toJSON()), /Предложено ИИ/);
  return page;
}

void test('AI editor restores an unsent prompt and open panel without making a request', async () => {
  const element = (
    <LessonContentEditor
      courseId={editorCourse}
      lesson={{ id: 'editor-draft', contentBlocks: editorBlocks }}
      onChange={() => {}}
    />
  );
  let page = await render(element);
  await openEditor(page);
  act(() => {
    (editorInput(page).props.onChange as (event: unknown) => void)({
      target: { value: 'Unsent editor prompt' },
    });
  });
  await unmount(page);
  page = await render(element);
  assert.equal(editorInput(page).props.value, 'Unsent editor prompt');
  assert.equal(calls.length, 0);
  await unmount(page);
});

void test('AI proposal restores after UI ids change and applies to its original block', async () => {
  let page = await editorProposal('editor-proposal');
  await unmount(page);
  let change: LessonContentChange | undefined;
  page = await render(
    <LessonContentEditor
      courseId={editorCourse}
      lesson={{ id: 'editor-proposal', contentBlocks: editorBlocks }}
      onChange={(value) => {
        change = value;
      }}
    />,
  );
  assert.match(JSON.stringify(page.toJSON()), /Предложено ИИ/);
  assert.equal(calls.length, 1);
  await click(button(page, 'Применить'));
  assert.equal(change?.contentBlocks[0].md_content, 'Proposed first block');
  assert.equal(change?.contentBlocks[1].md_content, 'Original second block');
  await unmount(page);
  page = await render(
    <LessonContentEditor
      courseId={editorCourse}
      lesson={{ id: 'editor-proposal', contentBlocks: change?.contentBlocks }}
      onChange={() => {}}
    />,
  );
  assert.doesNotMatch(JSON.stringify(page.toJSON()), /Предложено ИИ/);
  assert.equal(calls.length, 1);
  await unmount(page);
});

void test('AI proposal is retained but cannot apply to modified content', async () => {
  let page = await editorProposal('editor-stale');
  await unmount(page);
  page = await render(
    <LessonContentEditor
      courseId={editorCourse}
      lesson={{
        id: 'editor-stale',
        contentBlocks: [
          { content_type: 'text', md_content: 'New server version' },
          editorBlocks[1],
        ],
      }}
      onChange={() => {
        assert.fail('Stale proposal must not be applied');
      }}
    />,
  );
  assert.match(JSON.stringify(page.toJSON()), /Блок изменился/);
  assert.match(JSON.stringify(page.toJSON()), /Proposed first block/);
  assert.equal(
    page.root
      .findAllByType('button')
      .some((item) => item.children.includes('Применить')),
    false,
  );
  assert.equal(calls.length, 1);
  await click(button(page, 'Удалить сохранённую правку'));
  await unmount(page);
  page = await render(
    <LessonContentEditor
      courseId={editorCourse}
      lesson={{ id: 'editor-stale', contentBlocks: editorBlocks }}
      onChange={() => {}}
    />,
  );
  assert.doesNotMatch(JSON.stringify(page.toJSON()), /Предложено ИИ/);
  await unmount(page);
});

void test('AI editor restores reference images from IndexedDB without persisting blob URLs', async () => {
  const images = [{ content_type: 'image', image_id: '' }];
  let page = await render(
    <LessonContentEditor
      courseId={editorCourse}
      lesson={{ id: 'editor-image', contentBlocks: images }}
      onChange={() => {}}
    />,
  );
  await openEditor(page);
  const fileInput = page.root
    .findAllByType('input')
    .find((item) => item.props.accept === 'image/*')!;
  const file = new File(['reference pixels'], 'reference.png', {
    type: 'image/png',
    lastModified: 123,
  });
  await act(async () => {
    (fileInput.props.onChange as (event: unknown) => void)({
      target: { files: [file], value: 'reference.png' },
    });
    await tick();
  });
  const key = `ai-editor-draft:${getPersistenceScope()}:${editorCourse}:editor-image`;
  const saved = storage.getItem(key)!;
  const files = await readStoredFiles(`${key}:references`);
  assert.equal(files.length, 1);
  assert.doesNotMatch(saved, /blob:/);
  await unmount(page);
  const restoredKey = `ai-editor-draft:${getPersistenceScope()}:${editorCourse}:editor-image-restored`;
  storage.setItem(restoredKey, saved);
  await writeStoredFiles(`${restoredKey}:references`, files);
  page = await render(
    <LessonContentEditor
      courseId={editorCourse}
      lesson={{ id: 'editor-image-restored', contentBlocks: images }}
      onChange={() => {}}
    />,
  );
  assert.match(JSON.stringify(page.toJSON()), /reference.png/);
  assert.equal(calls.length, 0);
  await unmount(page);
});

void test('AI editor saves a late proposal after leaving the page and keeps it account-scoped', async () => {
  let resolve!: (response: Response) => void;
  responder = () =>
    new Promise<Response>((done) => {
      resolve = done;
    });
  const element = (
    <LessonContentEditor
      courseId={editorCourse}
      lesson={{ id: 'editor-late', contentBlocks: editorBlocks }}
      onChange={() => {}}
    />
  );
  let page = await render(element);
  await openEditor(page);
  act(() => {
    (editorInput(page).props.onChange as (event: unknown) => void)({
      target: { value: 'Late editor prompt' },
    });
  });
  const send = page.root
    .findAllByType('button')
    .find((item) => item.props['aria-label'] === 'Отправить сообщение')!;
  let request!: Promise<void>;
  act(() => {
    request = (send.props.onClick as () => Promise<void>)();
  });
  await unmount(page);
  await act(async () => {
    resolve(
      Response.json({
        chat_id: 'late-editor-chat',
        content: JSON.stringify({ md_content: 'Late saved proposal' }),
      }),
    );
    await request;
  });
  page = await render(element);
  assert.match(JSON.stringify(page.toJSON()), /Late saved proposal/);
  assert.equal(calls.length, 1);
  act(() => {
    useSessionStore.setState({ user: { id: 'another-editor-user' } });
  });
  assert.doesNotMatch(JSON.stringify(page.toJSON()), /Late saved proposal/);
  await unmount(page);
});

void test('concurrent GET consumers share a request and get independently readable response bodies', async () => {
  let release!: (response: Response) => void;
  responder = () =>
    new Promise<Response>((resolve) => {
      release = resolve;
    });
  const first = requestJson('/audit-read', {}, { auth: false });
  const second = requestJson('/audit-read', {}, { auth: false });
  assert.equal(calls.length, 1);
  release(Response.json({ title: 'Fresh' }));
  assert.deepEqual(await Promise.all([first, second]), [
    { title: 'Fresh' },
    { title: 'Fresh' },
  ]);
  responder = () => Response.json({ title: 'Updated' });
  assert.deepEqual(await requestJson('/audit-read', {}, { auth: false }), {
    title: 'Updated',
  });
  assert.equal(
    calls.length,
    2,
    'completed reads must not suppress later refreshes',
  );
  await Promise.all([
    requestJson(
      '/audit-write',
      { method: 'POST', body: '{}' },
      { auth: false },
    ),
    requestJson(
      '/audit-write',
      { method: 'POST', body: '{}' },
      { auth: false },
    ),
  ]);
  assert.equal(calls.length, 4, 'writes must never be combined');
});

void test('shared GET requests isolate authorization, cancellation and failures', async () => {
  responder = () => Response.json({ ok: true });
  await Promise.all([
    apiFetch(
      '/audit-scope',
      { headers: { Authorization: 'Bearer synthetic-a' } },
      { auth: false },
    ),
    apiFetch(
      '/audit-scope',
      { headers: { Authorization: 'Bearer synthetic-b' } },
      { auth: false },
    ),
  ]);
  assert.equal(calls.length, 2);
  const controller = new AbortController();
  let finishIndependent!: (response: Response) => void;
  responder = (_url, options) =>
    new Promise<Response>((resolve, reject) => {
      if (options?.signal) {
        options.signal.addEventListener(
          'abort',
          () => reject(new DOMException('Cancelled', 'AbortError')),
          { once: true },
        );
      } else finishIndependent = resolve;
    });
  const cancelled = apiFetch(
    '/audit-abort',
    { signal: controller.signal },
    { auth: false },
  );
  const independent = apiFetch('/audit-abort', {}, { auth: false });
  controller.abort();
  await assert.rejects(cancelled, { name: 'AbortError' });
  finishIndependent(Response.json({ ok: true }));
  assert.deepEqual(await (await independent).json(), { ok: true });
  responder = () => Promise.reject(new Error('Offline'));
  await assert.rejects(
    requestJson('/audit-retry', {}, { auth: false }),
    /Offline/,
  );
  responder = () => Response.json({ ok: true });
  assert.deepEqual(await requestJson('/audit-retry', {}, { auth: false }), {
    ok: true,
  });
});

void test('model list uses the current API, shares concurrent searches and maps backend ids', async () => {
  responder = () =>
    Response.json({
      items: [{ id: 'model-id', name: 'Synthetic model' }],
      total: 1,
      pages: 1,
    });
  const [first, second] = await Promise.all([
    fetchModelsPage(),
    fetchModelsPage(),
  ]);
  assert.equal(calls.length, 1);
  assert.ok(calls[0].endsWith('/ai-models/search'));
  assert.equal(first.items[0].uid, 'model-id');
  assert.deepEqual(first, second);
});

void test('course structure shares active requests, loads modules concurrently and preserves order', async () => {
  const courseId = '50000000-0000-4000-8000-000000000001';
  const moduleIds = Array.from(
    { length: 8 },
    (_, index) => `module-concurrent-${index}`,
  );
  let release!: () => void;
  const gate = new Promise<void>((resolve) => {
    release = resolve;
  });
  let active = 0;
  let peak = 0;
  responder = async (url) => {
    if (url.endsWith(`/courses/${courseId}`)) {
      return Response.json({
        id: courseId,
        modules: moduleIds.map((id) => ({ id })),
      });
    }
    const id = url.split('/').pop()!;
    assert.ok(moduleIds.includes(id));
    active += 1;
    peak = Math.max(peak, active);
    await gate;
    active -= 1;
    return Response.json({ id, title: id, lessons: [] });
  };
  const first = getCourseLearningStructure(courseId, true);
  const second = getCourseLearningStructure(courseId, true);
  try {
    await tick();
    assert.equal(
      active,
      6,
      'independent module reads must start before their siblings finish',
    );
    assert.equal(
      calls.filter((url) => url.endsWith(`/courses/${courseId}`)).length,
      1,
    );
  } finally {
    release();
  }
  const courses = await Promise.all([first, second]);
  assert.equal(peak, 6);
  assert.equal(
    calls.length,
    9,
    'one course and one request per module for both consumers',
  );
  for (const course of courses) {
    assert.deepEqual(
      course.blocks.map((block) => block.id),
      moduleIds,
    );
  }
});

void test('a failed shared theory request can be retried', async () => {
  const lessonId = 'failed-theory-request';
  responder = () => Promise.reject(new Error('Connection interrupted'));
  await assert.rejects(
    Promise.all([
      getLessonContentBlocks(lessonId, true),
      getLessonContentBlocks(lessonId, true),
    ]),
    /Connection interrupted/,
  );
  assert.equal(calls.length, 1);
  responder = () =>
    Response.json([{ content_type: 'text', md_content: 'Recovered' }]);
  assert.equal(
    (await getLessonContentBlocks(lessonId, true))[0].md_content,
    'Recovered',
  );
  assert.equal(calls.length, 2);
});

void test('invalidating theory prevents an older in-flight response from replacing saved content', async () => {
  const lessonId = 'invalidated-theory-request';
  let release!: (response: Response) => void;
  responder = () =>
    new Promise<Response>((resolve) => {
      release = resolve;
    });
  const oldRequest = getLessonContentBlocks(lessonId, true);
  forgetLessonTheory(lessonId);
  responder = () =>
    Response.json([{ content_type: 'text', md_content: 'New content' }]);
  await getLessonContentBlocks(lessonId, true);
  release(Response.json([{ content_type: 'text', md_content: 'Old content' }]));
  await oldRequest;
  assert.equal(
    (await getLessonContentBlocks(lessonId))[0].md_content,
    'New content',
  );
});

void test('deep lesson reload requests theory immediately and ignores changes to the separate editor tree', async () => {
  const courseId = '60000000-0000-4000-8000-000000000001';
  const moduleId = '60000000-0000-4000-8000-000000000002';
  const lessonId = '60000000-0000-4000-8000-000000000003';
  const originalDocument = Object.getOwnPropertyDescriptor(
    globalThis,
    'document',
  );
  const originalPermissions = usePermissionStore.getState().permissions;
  const originalMatchMedia = Object.getOwnPropertyDescriptor(
    window,
    'matchMedia',
  );
  Object.assign(window, {
    matchMedia: () => ({
      matches: false,
      addEventListener() {},
      removeEventListener() {},
    }),
  });
  Object.defineProperty(globalThis, 'document', {
    configurable: true,
    value: Object.assign(new EventTarget(), {
      visibilityState: 'hidden',
      hidden: true,
      documentElement: { clientWidth: 1440, dataset: {} },
    }),
  });
  usePermissionStore
    .getState()
    .setPermissions([COURSE_PERMISSIONS.COURSE_READ]);
  let release!: () => void;
  const gate = new Promise<void>((resolve) => {
    release = resolve;
  });
  responder = async (url) => {
    if (url.includes('/progress/courses/'))
      return Response.json({ id: 'owner-progress', courseId, percent: 0 });
    if (url.endsWith('/progress/modules/' + moduleId))
      return Response.json({ id: 'owner-module', moduleId });
    if (url.endsWith('/progress/lessons/' + lessonId))
      return Response.json({
        id: 'owner-lesson',
        lessonId,
        moduleProgressId: 'owner-module',
        theory_completed_at: '2026-12-18T10:00:00Z',
      });
    if (url.endsWith(`/courses/${courseId}`)) {
      return Response.json({ id: courseId, modules: [{ id: moduleId }] });
    }
    if (url.endsWith(`/modules/${moduleId}`)) {
      await gate;
      return Response.json({ id: moduleId, lessons: [{ id: lessonId }] });
    }
    if (url.endsWith(`/lessons/${lessonId}/theory`)) return Response.json([]);
    if (url.endsWith(`/lessons/${lessonId}`))
      return Response.json({ id: lessonId });
    if (url.includes('/members?')) return Response.json({ items: [] });
    if (url.endsWith('/courses/my-courses')) {
      return Response.json({
        items: [{ id: courseId, creatorId: 'student-a' }],
      });
    }
    if (url.includes('/progress/theory-sessions/'))
      return Response.json({ id: 'synthetic-session' });
    assert.fail(`Unexpected request: ${url}`);
  };
  const element = (title: string) => (
    <MemoryRouter initialEntries={[`/course/${courseId}/lesson/${lessonId}`]}>
      <Routes>
        <Route
          path="/course/:courseId/lesson/:lessonId"
          element={
            <CourseViewer localCourse={{ id: courseId, title, blocks: [] }} />
          }
        />
      </Routes>
    </MemoryRouter>
  );
  let page: ReactTestRenderer | undefined;
  try {
    page = await render(element('Editor tree before its own fetch'));
    assert.equal(
      calls.filter((url) => url.endsWith(`/lessons/${lessonId}/theory`)).length,
      1,
    );
    release();
    await act(tick);
    await act(tick);
    assert.equal(
      page.root.findAll(
        (node) => node.props.className === 'lesson-theory-content',
      ).length,
      1,
      'an author must see their own lesson even when they are not enrolled and the catalogue was not loaded',
    );
    assert.equal(useStudentStore.getState().isCourseEnrolled(courseId), false);
    assert.equal(
      page.root
        .findByProps({ 'aria-label': 'Теория' })
        .findAllByProps({ 'data-progress-status': 'completed' }).length,
      1,
      'an unenrolled author sees saved theory progress',
    );
    assert.equal(
      calls.filter((url) => url.endsWith('/courses/my-courses')).length,
      1,
    );
    await act(async () => {
      page!.update(element('Editor tree updated'));
      await tick();
    });
    assert.equal(
      calls.filter(
        (url) =>
          !url.includes('/progress/') && url.endsWith(`/courses/${courseId}`),
      ).length,
      1,
    );
    assert.equal(calls.filter((url) => url.includes('/members?')).length, 1);
    assert.equal(
      calls.filter((url) => url.endsWith(`/lessons/${lessonId}/theory`)).length,
      1,
    );
    const chatButtons = () =>
      page!.root.findAllByProps({ 'aria-label': 'Открыть ИИ-чат' });
    assert.equal(chatButtons().length, 1);
    for (const tab of ['Проверочные вопросы', 'Практика']) {
      await click(page.root.findByProps({ 'aria-label': tab }));
      assert.equal(chatButtons().length, 0);
    }
    await click(page.root.findByProps({ 'aria-label': 'Теория' }));
    assert.equal(chatButtons().length, 1);
  } finally {
    if (page) await unmount(page);
    release();
    await tick();
    usePermissionStore.getState().setPermissions(originalPermissions);
    if (originalMatchMedia)
      Object.defineProperty(window, 'matchMedia', originalMatchMedia);
    else Reflect.deleteProperty(window, 'matchMedia');
    if (originalDocument)
      Object.defineProperty(globalThis, 'document', originalDocument);
    else Reflect.deleteProperty(globalThis, 'document');
  }
});

void test('failed page loading shows recovery controls and permits navigation without remounting healthy pages', async () => {
  let mounts = 0;
  function Page({ fail }: { fail: boolean }) {
    useState(() => {
      mounts += 1;
      return null;
    });
    if (fail) throw new Error('Synthetic chunk download failure');
    return <p>Page content</p>;
  }
  const page = await render(
    <PageLoadBoundary pathname="/course/one/lesson/one">
      <Page fail={false} />
    </PageLoadBoundary>,
  );
  const originalError = console.error;
  try {
    await act(async () => {
      page.update(
        <PageLoadBoundary pathname="/course/one/lesson/two">
          <Page fail={false} />
        </PageLoadBoundary>,
      );
      await tick();
    });
    assert.equal(
      mounts,
      1,
      'ordinary route changes must preserve the mounted viewer',
    );
    console.error = () => {};
    await act(async () => {
      page.update(
        <PageLoadBoundary pathname="/broken">
          <Page fail={true} />
        </PageLoadBoundary>,
      );
      await tick();
    });
    assert.equal(
      page.root.findByProps({ role: 'alert' }).findAllByType('button').length,
      1,
    );
    await act(async () => {
      page.update(
        <PageLoadBoundary pathname="/courses">
          <Page fail={false} />
        </PageLoadBoundary>,
      );
      await tick();
    });
    assert.deepEqual(page.root.findByType('p').children, ['Page content']);
  } finally {
    console.error = originalError;
    await unmount(page);
  }
});

void test('leaving the invitation email field keeps layout stable and sends the draft with the chosen role once', async () => {
  const sent: Array<{ email: string; role: string }> = [];
  responder = () => Response.json({ items: [] });
  function Probe() {
    const emails = useEmailRows();
    const [role, setRole] = useState('student');
    return (
      <>
        <EmailRowsField id="invite-email" emails={emails} />
        <span>{emails.rows.length}</span>
        <button onClick={() => setRole('teacher')}>Choose teacher</button>
        <button
          onClick={() =>
            emails.sendAll(
              (email) => {
                sent.push({ email, role });
                return Promise.resolve();
              },
              () => 'Failed',
            )
          }
        >
          Send invite
        </button>
      </>
    );
  }
  const page = await render(<Probe />);
  try {
    const input = page.root.findByType('input');
    await act(async () => {
      (input.props.onChange as (event: { target: { value: string } }) => void)({
        target: { value: 'learner@example.test' },
      });
      await tick();
    });
    await act(async () => {
      (input.props.onBlur as (() => void) | undefined)?.();
      await tick();
    });
    assert.equal(input.props.value, 'learner@example.test');
    assert.equal(
      page.root.findAllByType('li').length,
      0,
      'blur must not insert a row and move the role cards under the pointer',
    );
    await click(button(page, 'Choose teacher'));
    await click(button(page, 'Send invite'));
    assert.deepEqual(sent, [
      { email: 'learner@example.test', role: 'teacher' },
    ]);
  } finally {
    await unmount(page);
  }
});

void test('an explicit course route never edits the first cached course while its own data is missing', () => {
  const first = { id: 'first-course', title: 'First course', blocks: [] };
  const second = {
    id: 'requested-course',
    title: 'Requested course',
    blocks: [],
  };
  const route = '/course/requested-course/edit';
  const selectedId = getRouteState(route, [first]).courseId;
  assert.equal(selectedId, second.id);
  assert.equal(getSelectedCourse([first], selectedId), EMPTY_COURSE);
  assert.equal(getSelectedCourse([first, second], selectedId), second);
  assert.equal(getSelectedCourse([first], null), first);
  assert.equal(getSelectedCourse([], selectedId), EMPTY_COURSE);
});

void test('opening a lesson waits for initial progress instead of reading and ensuring it twice', async () => {
  const courseId = '70000000-0000-4000-8000-000000000001';
  const moduleId = '70000000-0000-4000-8000-000000000002';
  const lessonId = '70000000-0000-4000-8000-000000000003';
  let release!: () => void;
  const gate = new Promise<void>((resolve) => {
    release = resolve;
  });
  const lessonProgress = { id: 'existing-progress', lesson_id: lessonId };
  let lessonReads = 0;
  responder = async (url, options) => {
    if (url.endsWith(`/progress/lessons/${lessonId}`)) {
      lessonReads += 1;
      await gate;
      return Response.json(lessonProgress);
    }
    if (url.includes(`/progress/courses/${courseId}`))
      return Response.json({ id: 'course-progress', course_id: courseId });
    if (url.endsWith(`/courses/${courseId}`))
      return Response.json({ id: courseId, modules: [{ id: moduleId }] });
    if (url.endsWith(`/modules/${moduleId}`))
      return Response.json({ id: moduleId, lessons: [{ id: lessonId }] });
    assert.fail(`Unexpected ${options?.method || 'GET'} request: ${url}`);
  };
  let progress!: ReturnType<typeof useCourseProgress>;
  function Probe() {
    progress = useCourseProgress(courseId);
    return null;
  }
  const page = await render(<Probe />);
  let tracked = false;
  const tracking = progress.trackLesson(moduleId, lessonId).then((result) => {
    tracked = true;
    return result;
  });
  try {
    await tick();
    assert.equal(lessonReads, 1);
    assert.equal(
      tracked,
      false,
      'tracking must wait for the existing course read',
    );
    await act(async () => {
      release();
      await tracking;
      await tick();
    });
    assert.equal((await tracking)?.id, 'existing-progress');
    assert.equal(lessonReads, 1);
    assert.equal(
      progress.lessonProgressById[lessonId]?.id,
      'existing-progress',
    );
  } finally {
    release();
    await tracking;
    await unmount(page);
  }
});

void test('forced refresh bypasses course, module, lesson and theory caches', async () => {
  const courseId = '40000000-0000-4000-8000-000000000001';
  const moduleId = '40000000-0000-4000-8000-000000000002';
  const lessonId = '40000000-0000-4000-8000-000000000003';
  let version = 'Old';
  const requestModes: (RequestCache | undefined)[] = [];
  responder = (url, options) => {
    requestModes.push(options?.cache);
    if (url.endsWith(`/courses/${courseId}`))
      return Response.json({
        id: courseId,
        title: `${version} course`,
        modules: [{ id: moduleId }],
      });
    if (url.endsWith(`/modules/${moduleId}`))
      return Response.json({
        id: moduleId,
        title: `${version} module`,
        lessons: [{ id: lessonId, title: `${version} lesson` }],
      });
    if (url.endsWith(`/lessons/${lessonId}/theory`))
      return Response.json([
        { content_type: 'text', md_content: `${version} theory` },
      ]);
    if (url.endsWith(`/lessons/${lessonId}`))
      return Response.json({ id: lessonId, title: `${version} lesson` });
    assert.fail(`Unexpected request: ${url}`);
  };
  await getCourseLearningStructure(courseId, true);
  await getLessonById(lessonId, true);
  await getLessonContentBlocks(lessonId, true);
  const count = calls.length;
  version = 'New';
  assert.equal(
    (await getCourseLearningStructure(courseId)).title,
    'Old course',
  );
  assert.equal((await getLessonById(lessonId)).title, 'Old lesson');
  assert.equal(
    (await getLessonContentBlocks(lessonId))[0].md_content,
    'Old theory',
  );
  assert.equal(calls.length, count);
  const current = await getCourseLearningStructure(courseId, true);
  assert.equal(current.title, 'New course');
  assert.equal(current.blocks[0].title, 'New module');
  assert.equal((await getLessonById(lessonId, true)).title, 'New lesson');
  assert.equal(
    (await getLessonContentBlocks(lessonId, true))[0].md_content,
    'New theory',
  );
  assert.ok(requestModes.every((mode) => mode === 'no-store'));
  assert.equal(
    calls.some((url) => url.includes('/agents/')),
    false,
  );
});

void test('return refresh ignores screenshot focus and short interruptions, refreshes on real return and online, and cleans up listeners', async () => {
  const originalDocument = Object.getOwnPropertyDescriptor(
    globalThis,
    'document',
  );
  const originalNow = Date.now;
  let time = 1000;
  Date.now = () => time;
  const doc = Object.assign(new EventTarget(), { visibilityState: 'visible' });
  Object.defineProperty(globalThis, 'document', {
    configurable: true,
    value: doc,
  });
  function Revision() {
    return <span>{useRefreshOnReturn()}</span>;
  }
  let page: ReactTestRenderer | undefined;
  try {
    page = await render(<Revision />);
    assert.deepEqual(page.toJSON() && page.root.findByType('span').children, [
      '0',
    ]);
    act(() => {
      events.dispatchEvent(new Event('focus'));
      doc.dispatchEvent(new Event('visibilitychange'));
    });
    assert.deepEqual(page.root.findByType('span').children, ['0']);
    time += 500;
    doc.visibilityState = 'hidden';
    act(() => {
      doc.dispatchEvent(new Event('visibilitychange'));
      events.dispatchEvent(new Event('focus'));
    });
    assert.deepEqual(page.root.findByType('span').children, ['0']);
    doc.visibilityState = 'visible';
    act(() => {
      doc.dispatchEvent(new Event('visibilitychange'));
    });
    assert.deepEqual(page.root.findByType('span').children, ['0']);
    act(() => {
      doc.visibilityState = 'hidden';
      doc.dispatchEvent(new Event('visibilitychange'));
      time += 6000;
      doc.visibilityState = 'visible';
      doc.dispatchEvent(new Event('visibilitychange'));
    });
    assert.deepEqual(page.root.findByType('span').children, ['1']);
    act(() => {
      events.dispatchEvent(new Event('online'));
    });
    assert.deepEqual(page.root.findByType('span').children, ['2']);
  } finally {
    if (page) await unmount(page);
    Date.now = originalNow;
    if (originalDocument)
      Object.defineProperty(globalThis, 'document', originalDocument);
    else Reflect.deleteProperty(globalThis, 'document');
  }
});

void test('lesson preflight blocks a paid check on 404 and retains the typed solution', async () => {
  const element = (
    <LessonPracticeAgent moduleId="module" lessonId="preflight" />
  );
  let page = await render(element);
  await click(button(page, 'Получить задание'));
  act(() => {
    (
      page.root.findByType('textarea').props.onChange as (
        event: unknown,
      ) => void
    )({ target: { value: 'Keep my solution' } });
  });
  responder = (url) => {
    assert.match(url, /\/lessons\/preflight$/);
    return Response.json({ detail: 'Lesson removed' }, { status: 404 });
  };
  await click(button(page, 'Отправить работу'));
  assert.equal(
    calls.some((url) => url.includes('/agents/check/')),
    false,
  );
  assert.equal(
    page.root.findByType('textarea').props.value,
    'Keep my solution',
  );
  assert.match(JSON.stringify(page.toJSON()), /Урок или модуль не найден/);
  await unmount(page);
  page = await render(element);
  assert.equal(
    page.root.findByType('textarea').props.value,
    'Keep my solution',
  );
  assert.equal(
    calls.filter((url) => url.includes('/agents/practices/')).length,
    1,
  );
  await unmount(page);
});

void test('detailed answers: show all questions, require nonblank responses and submit in order', async () => {
  responder = (url) => {
    assert.match(url, /agents\/tests\//);
    return Response.json({
      practice_id: 'multi',
      practice: {
        test_type: 'detailed_answer',
        questions: [{ text: 'GET?' }, { text: 'POST?' }],
      },
    });
  };
  const page = await render(
    <LessonTestAgent moduleId="module" lessonId="details" />,
  );
  await click(button(page, 'Получить вопросы'));
  const fields = page.root.findAllByType('textarea');
  assert.equal(fields.length, 2);
  const typeAnswer = (i: number, value: string) =>
    act(() => {
      (fields[i].props.onChange as (event: unknown) => void)({
        target: { value },
      });
    });
  typeAnswer(1, ' POST ');
  typeAnswer(0, '   ');
  assert.equal(button(page, 'Отправить ответы').props.disabled, true);
  typeAnswer(0, 'GET');
  assert.equal(button(page, 'Отправить ответы').props.disabled, false);
  let payload: unknown;
  responder = (url, options) => {
    if (url.includes('/lessons/'))
      return Response.json({ id: 'details', title: 'Lesson' });
    assert.ok(typeof options?.body === 'string');
    payload = JSON.parse(options.body);
    return Response.json({ score: 85 });
  };
  await click(button(page, 'Отправить ответы'));
  assert.deepEqual((payload as { answers: unknown }).answers, {
    'GET?': 'GET',
    'POST?': 'POST',
  });
  assert.ok(fields.every((field) => field.props.disabled));
  await unmount(page);
});

void test('practice: dropped files respect formats, single-file limit and removal', async () => {
  const page = await render(
    <LessonPracticeAgent moduleId="module" lessonId="drop" />,
  );
  await click(button(page, 'Получить задание'));
  await click(button(page, 'Загрузить файл'));
  const drop = (...names: string[]) =>
    act(() => {
      const zone = page.root
        .findAllByType('label')
        .find((item) => item.props.onDrop)!;
      (zone.props.onDrop as (event: unknown) => void)({
        preventDefault: () => {},
        dataTransfer: { files: names.map((name) => new File(['test'], name)) },
      });
    });
  const disabled = () =>
    Boolean(button(page, 'Отправить работу').props.disabled);
  drop('wrong.txt');
  assert.equal(disabled(), true);
  drop('one.py', 'two.py');
  assert.equal(disabled(), true);
  drop('report.PY');
  assert.equal(disabled(), false);
  drop('wrong.txt');
  assert.equal(disabled(), true);
  assert.match(JSON.stringify(page.toJSON()), /report.PY/);
  await click(page.root.findByProps({ 'aria-label': 'Удалить файл' }));
  assert.doesNotMatch(JSON.stringify(page.toJSON()), /report.PY/);
  assert.equal(disabled(), true);
  await unmount(page);
});

void test('theory retries a failed save, deduplicates requests and shows partial progress for the selected lesson', async () => {
  const courseId = '70000000-0000-4000-8000-000000000011';
  const moduleId = '70000000-0000-4000-8000-000000000012';
  const lessonId = '70000000-0000-4000-8000-000000000013';
  const record = { id: 'student-progress', lesson_id: lessonId };
  let writes = 0;
  responder = (url, options) => {
    if (url.endsWith('/progress/lessons/' + lessonId)) {
      if (options?.method !== 'PATCH') return Response.json(record);
      writes++;
      return writes === 1
        ? Response.json({ detail: 'Interrupted' }, { status: 409 })
        : Response.json({
            ...record,
            theory_completed_at: '2026-12-18T12:00:00Z',
          });
    }
    if (url.includes('/progress/courses/' + courseId))
      return Response.json({ id: 'c', course_id: courseId, percent: 0 });
    if (url.endsWith('/courses/' + courseId))
      return Response.json({ id: courseId, modules: [{ id: moduleId }] });
    if (url.endsWith('/modules/' + moduleId))
      return Response.json({ id: moduleId, lessons: [{ id: lessonId }] });
    assert.fail(url);
  };
  let progress!: ReturnType<typeof useCourseProgress>;
  function Probe() {
    progress = useCourseProgress(courseId);
    return (
      <CourseNavigationTree
        compact
        selectedCourse={{
          title: 'Course',
          blocks: [
            {
              id: moduleId,
              lessons: [{ id: lessonId, title: 'Lesson' }],
              practice: [],
            },
          ],
        }}
        selectedBlock={{ id: moduleId }}
        selectedLessonId={lessonId}
        completedLessons={{}}
        completedPractices={{}}
        openBlock={() => {}}
        openLesson={() => {}}
        openPractice={() => {}}
        lessonProgressById={progress.lessonProgressById}
      />
    );
  }
  const page = await render(<Probe />);
  try {
    const complete = () => progress.completeTheory(moduleId, lessonId);
    await act(async () => {
      await Promise.all([complete(), complete()]);
    });
    assert.equal(writes, 1);
    assert.ok(!progress.lessonProgressById[lessonId]?.theoryCompletedAt);
    await act(async () => {
      await complete();
      await complete();
    });
    assert.equal(writes, 2);
    assert.equal(progress.summary.completed, 0);
    assert.equal(progress.summary.started, 1);
    assert.equal(
      page.root
        .findByProps({ 'aria-label': 'Теория' })
        .findAllByProps({ 'data-progress-status': 'completed' }).length,
      1,
    );
    assert.equal(
      page.root
        .findByProps({ 'aria-current': 'page' })
        .findAllByProps({ 'data-progress-status': 'in_progress' }).length,
      1,
    );
  } finally {
    await unmount(page);
  }
});

void test('questions without a test type use options for both rendering and submission', async () => {
  responder = () =>
    Response.json({
      practice_id: 'mixed',
      practice: {
        questions: [
          { text: 'Method?', options: ['GET', 'POST'] },
          { text: 'Why?' },
        ],
      },
    });
  const page = await render(
    <LessonTestAgent moduleId="module" lessonId="mixed" />,
  );
  await click(button(page, 'Получить вопросы'));
  const radios = page.root.findAllByProps({ type: 'radio' });
  assert.equal(radios.length, 2);
  act(() => {
    (radios[1].props.onChange as () => void)();
    (
      page.root.findByType('textarea').props.onChange as (
        event: unknown,
      ) => void
    )({ target: { value: ' Create ' } });
  });
  let payload: unknown;
  responder = (url, options) => {
    if (url.includes('/lessons/')) return Response.json({ id: 'mixed' });
    assert.ok(typeof options?.body === 'string');
    payload = JSON.parse(options.body);
    return Response.json({ score: 85 });
  };
  await click(button(page, 'Отправить ответы'));
  assert.deepEqual((payload as { answers: unknown }).answers, {
    'Method?': 'POST',
    'Why?': 'Create',
  });
  await unmount(page);
});

void test('practice submits the selected source extension after restoring a draft', async () => {
  responder = () =>
    Response.json({
      practice_id: 'code',
      practice: { title: 'Code', allowed_extensions: ['.pdf', '.py', '.cpp'] },
    });
  const element = <LessonPracticeAgent moduleId="module" lessonId="code" />;
  let page = await render(element);
  await click(button(page, 'Получить задание'));
  await click(button(page, 'Написать решение'));
  const select = page.root.findByType('select');
  assert.deepEqual(
    select.findAllByType('option').map((o) => String(o.props.value)),
    ['.py', '.cpp'],
  );
  act(() => {
    (select.props.onChange as (e: unknown) => void)({
      target: { value: '.cpp' },
    });
    (page.root.findByType('textarea').props.onChange as (e: unknown) => void)({
      target: { value: 'int main() {}' },
    });
  });
  await unmount(page);
  page = await render(element);
  assert.equal(page.root.findByType('select').props.value, '.cpp');
  let submitted: File | null = null;
  responder = (url, options) => {
    if (url.includes('/lessons/')) return Response.json({ id: 'code' });
    submitted = (options?.body as FormData).get('file') as File;
    return Response.json({ score: 100 });
  };
  await click(button(page, 'Отправить работу'));
  assert.ok(submitted);
  assert.equal((submitted as File).name, 'solution.cpp');
  assert.equal(await (submitted as File).text(), 'int main() {}');
  await unmount(page);
});
