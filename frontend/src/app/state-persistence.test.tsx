import { lessonLocks, lessonPolicy } from '@/entities/course';
import {
  AssessmentBank,
  usePassedAssessments,
  ReviewQueue,
  AssignmentEditor,
} from '@/features/lesson-assessment';
import { getLessonProgressStatus } from '@/entities/progress';
/// <reference types="node" />
import assert from 'node:assert/strict';
import { test, beforeEach, type TestContext } from 'node:test';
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
  cancelAndResolveGeneration,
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
  readGenerationState,
  writeGenerationState,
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
  MAX_AGENT_MESSAGE_LENGTH,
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
import { useGenerationJobsWatcher } from '@/features/track-generation';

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
    setInterval,
    clearInterval,
    requestAnimationFrame: (callback: FrameRequestCallback) =>
      setTimeout(() => callback(0), 0),
    cancelAnimationFrame: clearTimeout,
  }),
});
const uploadAttachment = attachmentsApi.uploadAttachment.bind(attachmentsApi);
let uploadedFile: File | undefined;
let calls: string[] = [];
let responder: (
  url: string,
  options?: RequestInit,
) => Response | Promise<Response>;
let mockPassedEvaluation = true;
globalThis.fetch = (input, options) => {
  const url =
    typeof input === 'string'
      ? input
      : input instanceof URL
        ? input.href
        : input.url;
  calls.push(url);
  if (url.includes('/versions/courses/'))
    return Promise.resolve(
      Response.json({ items: [{ id: url.split('/').pop() }] }),
    );
  if (mockPassedEvaluation && url.includes('/evaluations/my/attempt/'))
    return Promise.resolve(
      Response.json({
        items: [
          {
            status: 'completed',
            result: 'passed',
            score: 95,
            feedback: 'Решение верное',
          },
        ],
      }),
    );
  return Promise.resolve(responder(url, options));
};
beforeEach(() => {
  useGenerationJobsStore.setState({ jobs: {} });
  storage.removeItem('ai-course-generation-jobs-v1');
  mockPassedEvaluation = true;
  calls = [];
  uploadedFile = undefined;
  attachmentsApi.uploadAttachment = async (file, owner, id, options) => {
    if (owner !== 'practice') return uploadAttachment(file, owner, id, options);
    uploadedFile = file;
    return {
      id: 'stored-file',
      storage_key: 'stored-file',
      content_type: file.type,
      size_bytes: file.size,
      sha256: 'test-hash',
    };
  };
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
    if (url.endsWith('/submit')) return new Response(null, { status: 202 });
    if (url.endsWith('/assignment-type/practice'))
      return Response.json({
        attemptId: 'practice-mock-' + calls.length,
        version: {
          title: 'Mock practice',
          content: { type: 'practice', allowedExtensions: ['.py'] },
        },
      });
    if (url.endsWith('/assignment-type/test'))
      return Response.json({
        attemptId: 'test-mock',
        version: {
          content: {
            type: 'test',
            testType: 'multiple_choice',
            questions: [{ text: '2 + 2?', options: ['4', '5'] }],
          },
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
  `lesson-assessment:${getPersistenceScope()}:module:${lesson}:${kind}:v2`;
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
    <LessonPracticeAgent
      courseId="course"
      moduleId="module"
      lessonId="practice-1"
    />,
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
    <LessonPracticeAgent
      courseId="course"
      moduleId="module"
      lessonId="practice-1"
    />,
  );
  assert.equal(page.root.findByType('textarea').props.value, 'print(42)');
  assert.equal(calls.length, 1);
  await click(button(page, 'Отправить работу'));
  assert.match(JSON.stringify(page.toJSON()), /Решение верное/);
  const saved = storage.getItem(assessmentKey('practice-1'))!;
  await unmount(page);
  storage.setItem(assessmentKey('practice-restored'), saved);
  page = await render(
    <LessonPracticeAgent
      courseId="course"
      moduleId="module"
      lessonId="practice-restored"
    />,
  );
  assert.match(JSON.stringify(page.toJSON()), /Решение верное/);
  assert.equal(page.root.findByType('textarea').props.value, 'print(42)');
  assert.equal(calls.length, 4);
  assert.equal(button(page, 'Отправлено').props.disabled, true);
  await click(button(page, 'Получить новое задание'));
  assert.equal(page.root.findByType('textarea').props.value, '');
  assert.doesNotMatch(JSON.stringify(page.toJSON()), /Решение верное/);
  assert.equal(calls.length, 5);
  await unmount(page);
});

void test('test: selected answers and checked result restore from localStorage', async () => {
  let page = await render(
    <LessonTestAgent courseId="course" moduleId="module" lessonId="test-1" />,
  );
  await click(button(page, 'Получить вопросы'));
  act(() => {
    (page.root.findAllByType('input')[0].props.onChange as () => void)();
  });
  await unmount(page);
  page = await render(
    <LessonTestAgent courseId="course" moduleId="module" lessonId="test-1" />,
  );
  assert.equal(page.root.findAllByType('input')[0].props.checked, true);
  await click(button(page, 'Отправить ответы'));
  const saved = storage.getItem(assessmentKey('test-1', 'test'))!;
  await unmount(page);
  storage.setItem(assessmentKey('test-restored', 'test'), saved);
  page = await render(
    <LessonTestAgent
      courseId="course"
      moduleId="module"
      lessonId="test-restored"
    />,
  );
  assert.equal(button(page, 'Зачтено').props.disabled, true);
  assert.equal(calls.length, 4);
  await unmount(page);
});

void test('late response stays with its original lesson, request is not duplicated on remount', async () => {
  let resolve!: (response: Response) => void;
  responder = () =>
    new Promise<Response>((done) => {
      resolve = done;
    });
  let page = await render(
    <LessonPracticeAgent courseId="course" moduleId="module" lessonId="slow" />,
  );
  let request!: Promise<void>;
  act(() => {
    request = (
      button(page, 'Получить задание').props.onClick as () => Promise<void>
    )();
  });
  await unmount(page);
  page = await render(
    <LessonPracticeAgent courseId="course" moduleId="module" lessonId="slow" />,
  );
  assert.equal(button(page, 'Готовим задание').props.disabled, true);
  assert.equal(calls.length, 1);
  await act(async () => {
    page.update(
      <LessonPracticeAgent
        courseId="course"
        moduleId="module"
        lessonId="other"
      />,
    );
    await tick();
  });
  await act(async () => {
    resolve(
      Response.json({
        attemptId: 'slow-id',
        version: { title: 'Delayed practice', content: { type: 'practice' } },
      }),
    );
    await request;
  });
  assert.doesNotMatch(JSON.stringify(page.toJSON()), /Delayed practice/);
  await act(async () => {
    page.update(
      <LessonPracticeAgent
        courseId="course"
        moduleId="module"
        lessonId="slow"
      />,
    );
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
    <LessonPracticeAgent
      courseId="course"
      moduleId="module"
      lessonId="interrupted"
    />,
  );
  assert.match(JSON.stringify(page.toJSON()), /автоматически не повторяется/);
  assert.equal(calls.length, 0);
  await unmount(page);
});

void test('practice drafts are isolated by account and organization', async () => {
  const page = await render(
    <LessonPracticeAgent
      courseId="course"
      moduleId="module"
      lessonId="isolation"
    />,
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

void test('course generation cancellation states restore without losing task identity', () => {
  const scope = getPersistenceScope();
  const record = {
    versionId: 'course-version',
    chatId: 'chat-id',
    taskId: 'generation-task',
    generatedCourseId: null,
    generationStartedAt: '2026-12-20T10:00:00Z',
    status: 'cancelling',
  };
  writeGenerationState(record, scope);
  assert.deepEqual(readGenerationState(record.versionId, scope), record);
  writeGenerationState({ ...record, status: 'cancelled' }, scope);
  assert.equal(
    readGenerationState(record.versionId, scope)?.status,
    'cancelled',
  );
});

void test('a failed POST and GET leave a running module job recoverable by the next watcher poll', async () => {
  const taskId = 'task-cancel-network-failure';
  const courseId = '71000000-0000-4000-8000-000000000001';
  const key = generationJobKey('module', courseId);
  useGenerationJobsStore.getState().startJob({
    key,
    kind: 'module',
    courseId,
    taskId,
    chatKey: 'module-chat',
  });
  responder = () => {
    throw new Error('network unavailable');
  };
  await assert.rejects(
    cancelAndResolveGeneration(taskId),
    /Не удалось подтвердить состояние генерации/,
  );
  assert.equal(
    useGenerationJobsStore.getState().getJob(key)?.status,
    'running',
  );

  responder = (url) => {
    assert.ok(url.endsWith(`/generation-sessions/${taskId}`));
    return Response.json({
      id: 'session-id',
      createdAt: '2026-12-20T10:00:00Z',
      updatedAt: '2026-12-20T10:02:00Z',
      creatorId: 'creator-id',
      generationKey: taskId,
      status: 'running',
    });
  };
  function Watcher() {
    useGenerationJobsWatcher({});
    return null;
  }
  const page = await render(<Watcher />);
  try {
    assert.equal(
      useGenerationJobsStore.getState().getJob(key)?.status,
      'running',
    );
    assert.equal(
      calls.filter((url) => url.endsWith(`/generation-sessions/${taskId}`))
        .length,
      2,
    );
  } finally {
    await unmount(page);
    useGenerationJobsStore.getState().removeJob(key);
  }
});

for (const kind of ['module', 'lesson'] as const) {
  void test(`${kind} watcher preserves confirmed cancellation against a stale running response`, async () => {
    const taskId = `task-stale-${kind}`;
    const courseId =
      kind === 'module'
        ? '72000000-0000-4000-8000-000000000001'
        : '73000000-0000-4000-8000-000000000001';
    const moduleId = '74000000-0000-4000-8000-000000000001';
    const key = generationJobKey(
      kind,
      courseId,
      kind === 'lesson' ? moduleId : '',
    );
    useGenerationJobsStore.getState().startJob({
      key,
      kind,
      courseId,
      moduleId: kind === 'lesson' ? moduleId : undefined,
      taskId,
      chatKey: `${kind}-chat`,
      status: 'cancelling',
    });
    responder = (url) => {
      assert.ok(url.endsWith(`/generation-sessions/${taskId}`));
      return Response.json({
        id: 'session-id',
        createdAt: '2026-12-20T10:00:00Z',
        updatedAt: '2026-12-20T10:01:00Z',
        creatorId: 'creator-id',
        generationKey: taskId,
        status: 'running',
      });
    };
    function Watcher() {
      useGenerationJobsWatcher({});
      return null;
    }
    const page = await render(<Watcher />);
    try {
      assert.equal(
        useGenerationJobsStore.getState().getJob(key)?.status,
        'cancelling',
      );
    } finally {
      await unmount(page);
      useGenerationJobsStore.getState().removeJob(key);
    }
  });
}

for (const kind of ['module', 'lesson'] as const) {
  void test(`${kind} completed during cancellation updates the editor once and terminates the job`, async () => {
    const taskId = `task-completed-${kind}`;
    const courseId =
      kind === 'module'
        ? '75000000-0000-4000-8000-000000000001'
        : '76000000-0000-4000-8000-000000000001';
    const moduleId = '77000000-0000-4000-8000-000000000001';
    const lessonId = '78000000-0000-4000-8000-000000000001';
    const key = generationJobKey(
      kind,
      courseId,
      kind === 'lesson' ? moduleId : '',
    );
    useGenerationJobsStore.getState().startJob({
      key,
      kind,
      courseId,
      moduleId: kind === 'lesson' ? moduleId : undefined,
      order: 1,
      taskId,
      chatKey: `${kind}-chat`,
      status: 'cancelling',
    });
    let editorUpdates = 0;
    let completions = 0;
    responder = (url) => {
      if (url.endsWith(`/generation-sessions/${taskId}`)) {
        return Response.json({
          id: 'session-id',
          createdAt: '2026-12-20T10:00:00Z',
          updatedAt: '2026-12-20T10:02:00Z',
          creatorId: 'creator-id',
          generationKey: taskId,
          status: 'completed',
        });
      }
      if (kind === 'module' && url.endsWith(`/versions/courses/${courseId}`)) {
        return Response.json({
          items: [{ id: '79000000-0000-4000-8000-000000000001' }],
        });
      }
      if (
        kind === 'module' &&
        (url.endsWith(`/versions/${courseId}/basic-info`) ||
          url.endsWith(
            '/versions/79000000-0000-4000-8000-000000000001/basic-info',
          ))
      ) {
        return Response.json({
          modules: [{ id: moduleId, title: 'Generated module', order: 1 }],
        });
      }
      if (url.endsWith(`/modules/${moduleId}`)) {
        return Response.json({
          id: moduleId,
          title: 'Generated module',
          lessons:
            kind === 'lesson'
              ? [{ id: lessonId, title: 'Generated lesson', order: 1 }]
              : [],
        });
      }
      if (url.endsWith(`/lessons/${lessonId}`)) {
        return Response.json({
          id: lessonId,
          title: 'Generated lesson',
          order: 1,
        });
      }
      throw new Error(`Unexpected generation request: ${url}`);
    };
    function Watcher() {
      useGenerationJobsWatcher({
        onModule: () => {
          editorUpdates += 1;
        },
        onLesson: () => {
          editorUpdates += 1;
        },
        onDone: () => {
          completions += 1;
        },
      });
      return null;
    }
    const page = await render(<Watcher />);
    try {
      assert.equal(editorUpdates, 1);
      assert.equal(completions, 1);
      assert.equal(
        useGenerationJobsStore.getState().getJob(key)?.status,
        'done',
      );
      assert.equal(
        calls.filter((url) => url.endsWith(`/generation-sessions/${taskId}`))
          .length,
        1,
      );
    } finally {
      await unmount(page);
      useGenerationJobsStore.getState().removeJob(key);
    }
  });
}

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
  useGenerationJobsStore.getState().updateJob(key, { status: 'cancelling' });
  await useGenerationJobsStore.persist.rehydrate();
  assert.equal(
    useGenerationJobsStore.getState().getJob(key)?.status,
    'cancelling',
  );
  useGenerationJobsStore.getState().updateJob(key, { status: 'cancelled' });
  await useGenerationJobsStore.persist.rehydrate();
  assert.equal(
    useGenerationJobsStore.getState().getJob(key)?.status,
    'cancelled',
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
    assert.ok(
      url.endsWith(
        '/attempts/file-id/unit/file-restored/unit-type/lesson/submit',
      ),
    );
    assert.ok(typeof options?.body === 'string');
    assert.deepEqual(JSON.parse(options.body), {
      type: 'practice',
      storedObjectId: 'stored-file',
    });
    const file = uploadedFile!;
    assert.equal(file.name, 'saved.py');
    assert.equal(await file.text(), 'print(1)');
    return Response.json({ score: 100, ai_feedback: 'Решение верное' });
  };
  const page = await render(
    <LessonPracticeAgent
      courseId="course"
      moduleId="module"
      lessonId="file-restored"
    />,
  );
  assert.match(JSON.stringify(page.toJSON()), /saved.py/);
  await click(button(page, 'Отправить работу'));
  assert.match(JSON.stringify(page.toJSON()), /Решение верное/);
  assert.equal(calls.length, 3);
  await unmount(page);
});

void test('creator retains the same conversation, brief and input when leaving and returning', async () => {
  useSessionStore.setState({ user: { id: 'creator-test' } });
  responder = (url) => {
    assert.ok(url.endsWith('/agents/courses/interviewer'));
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

void test('tree restores only passed attempts for the pinned course version', async () => {
  mockPassedEvaluation = false;
  responder = (url) => {
    const pathname = new URL(url, window.location.origin).pathname;
    if (pathname.includes('/attempts/my/'))
      return Response.json({
        items: [
          {
            id: 'old',
            courseVersionId: 'previous',
            unitId: 'lesson',
            unitType: 'lesson',
            status: 'submitted',
          },
          {
            id: pathname.includes('/type/test') ? 'good' : 'bad',
            courseVersionId: 'pinned',
            unitId: pathname.includes('/unit/lesson/') ? 'lesson' : 'pinned',
            unitType: pathname.includes('/unit/lesson/')
              ? 'lesson'
              : 'course_version',
            status: 'submitted',
          },
        ],
      });
    return Response.json({
      items: [
        {
          id: 'evaluation-' + pathname,
          examinerId: 'teacher-id',
          examinerType: 'teacher',
          canEdit: false,
          status: 'completed',
          result: pathname.endsWith('/bad') ? 'failed' : 'passed',
          score: 85,
          feedback: 'Проверено',
          completedAt: null,
        },
      ],
    });
  };
  function Probe() {
    const { isPassed } = usePassedAssessments(
      {
        id: 'course',
        versionId: 'pinned',
        assignmentTypes: ['TEST', 'PRACTICE'],
        title: 'Course',
        category: '',
        description: '',
        duration: '',
        level: '',
        difficulty: '',
        format: '',
        tags: [],
        learningObjectives: [],
        learning_objectives: [],
        blocks: [],
        modules: [],
      },
      'student',
      0,
      { id: 'lesson', assignmentTypes: ['TEST', 'PRACTICE'] },
    );
    return (
      <span
        data-test-passed={isPassed('lesson', 'TEST')}
        data-practice-passed={isPassed('lesson', 'PRACTICE')}
      >
        {String(isPassed('pinned', 'TEST'))}:
        {String(isPassed('pinned', 'PRACTICE'))}
      </span>
    );
  }
  const page = await render(<Probe />);
  try {
    await act(tick);
    const lesson = page.root.findByType('span');
    assert.equal(lesson.props['data-test-passed'], true);
    assert.equal(lesson.props['data-practice-passed'], false);
    assert.ok(
      calls.some((url) =>
        url.includes('/unit/lesson/unit-type/lesson/type/test?'),
      ),
    );
    assert.deepEqual(page.root.findByType('span').children, [
      'true',
      ':',
      'false',
    ]);
    assert.equal(
      calls.some((url) =>
        new URL(url, window.location.origin).pathname.endsWith('/old'),
      ),
      false,
    );
  } finally {
    await unmount(page);
  }
});

void test('lesson tree opens parent editors only for the author', async () => {
  const calls: string[] = [];
  for (const editing of [false, true]) {
    const page = await render(
      <CourseNavigationTree
        selectedCourse={{
          title: 'Course',
          blocks: [
            {
              id: 'm',
              title: 'Module',
              lessons: [{ id: 'l', title: 'Lesson' }],
              practice: [],
            },
          ],
        }}
        selectedBlock={{ id: 'm' }}
        selectedLessonId="l"
        completedLessons={{}}
        completedPractices={{}}
        openCourseEditor={editing ? () => calls.push('course') : undefined}
        openBlock={(id) => calls.push(id)}
        openLesson={() => {}}
        openPractice={() => {}}
      />,
    );
    try {
      const byTitle = (title: string) =>
        page.root
          .findAllByType('button')
          .find(
            (item) => item.findAllByProps({ 'data-tip': title }).length > 0,
          );
      await click(byTitle('Module')!);
      if (editing) {
        await click(byTitle('Course')!);
        assert.deepEqual(calls, ['m', 'course']);
      } else {
        assert.equal(byTitle('Course'), undefined);
        assert.equal(byTitle('Module')!.props['aria-expanded'], false);
        assert.deepEqual(calls, []);
      }
    } finally {
      await unmount(page);
    }
  }
});

void test('tree marks passed assignments by unit and type without marking neighbouring items', async () => {
  const page = await render(
    <CourseNavigationTree
      lessonTabScope="student"
      selectedCourse={{
        title: 'Course',
        versionId: 'v',
        assignmentTypes: ['TEST', 'PRACTICE'],
        blocks: [
          {
            id: 'm',
            assignmentTypes: ['TEST', 'PRACTICE'],
            lessons: [{ id: 'l', assignmentTypes: ['TEST', 'PRACTICE'] }],
            practice: [],
          },
        ],
      }}
      selectedBlock={{ id: 'm' }}
      selectedLessonId="l"
      completedLessons={{}}
      completedPractices={{}}
      openBlock={() => {}}
      openLesson={() => {}}
      openPractice={() => {}}
      onOpenAssessment={() => {}}
      isAssessmentPassed={(unit, type) =>
        type === (unit === 'm' ? 'PRACTICE' : 'TEST')
      }
    />,
  );
  try {
    const marked = page.root.findAllByProps({ 'aria-description': 'Зачтено' });
    assert.equal(marked.length, 3);
    for (const item of marked) {
      assert.doesNotMatch(String(item.props.className), /progress-done/);
      assert.match(
        String(
          item.findByProps({ 'data-progress-status': 'completed' }).props
            .className,
        ),
        /progress-done/,
      );
      assert.ok(item.findByProps({ 'data-progress-status': 'completed' }));
    }
    assert.equal(
      page.root.findByProps({ 'aria-label': 'Практика' }).props[
        'aria-description'
      ],
      undefined,
    );
  } finally {
    await unmount(page);
  }
});

void test('training tree shares scoped lesson tabs and keeps other accounts separate', async () => {
  const lessonId = 'local-training-lesson';
  const tree = (scope: string) => (
    <CourseNavigationTree
      lessonTabScope={scope}
      selectedCourse={{
        title: 'Training',
        blocks: [
          {
            id: 'module',
            lessons: [{ id: lessonId, assignmentTypes: ['TEST', 'PRACTICE'] }],
            practice: [],
          },
        ],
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
  assert.equal(
    getLessonProgressStatus({
      ...partial,
      requiredParts: { practice: false, test: false },
    }),
    'completed',
  );
  assert.equal(
    getLessonProgressStatus({
      ...partial,
      requiredParts: { practice: false, test: true },
    }),
    'in_progress',
  );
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

function authenticateViewer(context: TestContext) {
  const { accessToken, expiresAt } = useSessionStore.getState();
  context.after(() => useSessionStore.setState({ accessToken, expiresAt }));
  useSessionStore.setState({
    accessToken: 'mock-only',
    expiresAt: Date.now() / 1000 + 3600,
  });
}

for (const [index, tab] of [
  null,
  'Теория',
  'Проверочные вопросы',
  'Практика',
].entries()) {
  void test(`course entry ${tab ? `restores ${tab} on the last visited completed lesson` : 'opens the first available lesson directly when there is no progress'}`, async (context) => {
    authenticateViewer(context);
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
    const versionId = `80000000-0000-4000-8000-00000000002${index}`;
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
      if (url.endsWith(`/members/${versionId}/permissions`))
        return Response.json(['course:read']);
      if (url.includes('/members?')) return Response.json({ items: [basic] });
      if (url.endsWith('/courses/' + courseId + '/learning'))
        return Response.json({
          ...basic,
          versionId,
          modules: [
            {
              id: moduleId,
              lessons: [
                { id: first, title: 'Saved completed lesson' },
                { id: second, title: 'More recent progress' },
              ],
            },
          ],
        });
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
        return Response.json({
          id: first,
          title: 'Saved completed lesson',
          assignmentTypes: ['TEST', 'PRACTICE'],
        });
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
      assert.equal(button(page, 'Продолжить обучение'), undefined);
      assert.equal(button(page, 'Перейти к обучению'), undefined);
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
        !tab || tab === 'Теория',
      );
      const tree = page.root.findByType(CourseNavigationTree);
      assert.equal(tree.props.selectedLessonId, first);
      if (tab) {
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

void test('course publication keeps flowchart node references and subgraph terminators distinct', () => {
  const source =
    'flowchart TD\nsubgraph API\nend_user["Client"]\nend_user --> mode{ "Sync?" }\nend';
  const candidates = createRenderCandidates(source);
  assert.ok(
    candidates.some((value) =>
      value.includes(
        'node_end_user["Client"]\nnode_end_user --> mode{"Sync?"}\nend',
      ),
    ),
  );
  assert.ok(
    createRenderCandidates(
      'stateDiagram-v2\nstate Ready as "Ready now"',
    ).includes('stateDiagram-v2\nstate "Ready now" as Ready'),
  );
});

void test('sequence retries preserve messages and reject an isolated unmatched deactivation', () => {
  const source =
    'sequenceDiagram\nparticipant A\nactivate A\nalt ok\nA->>B: BEGIN; SELECT\ndeactivate A\nelse error\nA->>B: failed\ndeactivate A\nend';
  const [original, retry] = createRenderCandidates(source);
  assert.equal(original, source);
  assert.match(retry, /BEGIN#59; SELECT/);
  assert.match(retry, /A->>B: failed/);
  assert.equal(retry.match(/deactivate A/g)?.length, 1);
  const invalid = 'sequenceDiagram\nparticipant A\ndeactivate A';
  assert.deepEqual(createRenderCandidates(invalid), [invalid]);
});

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
      versionId="editor-version"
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
void test('lesson author can switch and edit content blocks without randomUUID', async () => {
  const descriptor = Object.getOwnPropertyDescriptor(
    globalThis.crypto,
    'randomUUID',
  );
  const changes: LessonContentChange[] = [];
  const page = await render(
    <LessonContentEditor
      courseId={editorCourse}
      versionId="editor-version"
      lesson={{ id: 'editor-block-selection', contentBlocks: editorBlocks }}
      floatingAiEditor
      onChange={(change) => changes.push(change)}
    />,
  );
  try {
    Object.defineProperty(globalThis.crypto, 'randomUUID', {
      configurable: true,
      value: undefined,
    });
    for (const index of [1, 0]) {
      const preview = page.root.find(
        (item) =>
          typeof item.props['aria-label'] === 'string' &&
          item.props['aria-label'].startsWith(
            `Редактировать блок ${index + 1}:`,
          ),
      );
      await click(preview);
      const field = page.root.findByType('textarea');
      assert.equal(field.props.value, editorBlocks[index].md_content);
      act(() => {
        (field.props.onChange as (event: unknown) => void)({
          target: { value: `Updated ${index}` },
        });
      });
    }
    assert.deepEqual(
      changes
        .at(-1)
        ?.contentBlocks.map((block) =>
          'md_content' in block ? block.md_content : '',
        ),
      ['Updated 0', 'Updated 1'],
    );
  } finally {
    if (descriptor)
      Object.defineProperty(globalThis.crypto, 'randomUUID', descriptor);
    else Reflect.deleteProperty(globalThis.crypto, 'randomUUID');
    await unmount(page);
  }
});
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
    assert.match(url, /agents\/editor\/editor-version$/);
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
      versionId="editor-version"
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
      versionId="editor-version"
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
      versionId="editor-version"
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
      versionId="editor-version"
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
      versionId="editor-version"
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
      versionId="editor-version"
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
      versionId="editor-version"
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
      versionId="editor-version"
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
      versionId="editor-version"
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
    if (url.endsWith(`/versions/${courseId}/basic-info`)) {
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
      calls.filter((url) => url.endsWith(`/versions/${courseId}/basic-info`))
        .length,
      1,
    );
  } finally {
    release();
  }
  const courses = await Promise.all([first, second]);
  assert.equal(peak, 6);
  assert.equal(
    calls.length,
    10,
    'one version listing, one basic info request and one request per module for both consumers',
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

void test('deep lesson reload requests theory immediately and ignores changes to the separate editor tree', (context) =>
  checkLessonReload(context));
void test('selected teacher version loads its own modules on a deep lesson link', (context) =>
  checkLessonReload(context, '60000000-0000-4000-8000-000000000004'));

async function checkLessonReload(context: TestContext, selected?: string) {
  authenticateViewer(context);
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
  const permissions = selected
    ? [COURSE_PERMISSIONS.COURSE_READ, 'course:update']
    : [COURSE_PERMISSIONS.COURSE_READ];
  usePermissionStore.getState().setPermissions(permissions);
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
    if (selected && url.endsWith(`/versions/${selected}`))
      return Response.json({ id: selected, courseId });
    if (selected && url.endsWith(`/versions/${selected}/basic-info`))
      return Response.json({ id: selected, modules: [{ id: moduleId }] });
    if (url.endsWith(`/versions/${courseId}/basic-info`)) {
      if (selected) return Response.json({ id: courseId, modules: [] });
      return Response.json({ id: courseId, modules: [{ id: moduleId }] });
    }
    if (url.endsWith(`/modules/${moduleId}`)) {
      await gate;
      return Response.json({ id: moduleId, lessons: [{ id: lessonId }] });
    }
    if (url.endsWith(`/lessons/${lessonId}/theory`)) return Response.json([]);
    if (url.endsWith(`/lessons/${lessonId}`))
      return Response.json({
        id: lessonId,
        assignmentTypes: ['TEST', 'PRACTICE'],
      });
    if (url.endsWith(`/members/${courseId}/permissions`))
      return Response.json(permissions);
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
    <MemoryRouter
      initialEntries={[
        `/course/${courseId}/lesson/${lessonId}${selected ? `?version=${selected}` : ''}`,
      ]}
    >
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
      calls.some((url) => url.includes('/progress/')),
      false,
      'author preview does not create member progress',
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
          !url.includes('/progress/') &&
          url.endsWith(`/versions/${courseId}/basic-info`),
      ).length,
      1,
    );
    assert.equal(calls.filter((url) => url.includes('/members?')).length, 1);
    assert.equal(
      calls.filter((url) => url.endsWith(`/lessons/${lessonId}/theory`)).length,
      1,
    );
    const persistentChatButtons = () =>
      page!.root.findAllByProps({ 'aria-label': 'Открыть ИИ-чат' });
    assert.equal(persistentChatButtons().length, 0);
    for (const tab of ['Проверочные вопросы', 'Практика']) {
      await click(page.root.findByProps({ 'aria-label': tab }));
      assert.equal(persistentChatButtons().length, 0);
    }
    await click(page.root.findByProps({ 'aria-label': 'Теория' }));
    assert.equal(persistentChatButtons().length, 0);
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
}

void test('mentor retry reuses the failed user message and sends pinned course context once', async () => {
  const key = createAgentConversationKey(
    'mentor',
    'mentor-course-retry',
    'pinned-version:mentor-lesson-retry',
  );
  const content = 'Объяснить проще\n\nВыделенный фрагмент:\n«Выбранная цитата»';

  const payloads: Array<Record<string, unknown>> = [];
  let attempts = 0;
  responder = (url, options) => {
    assert.ok(url.endsWith('/agents/mentor/pinned-version'));
    const requestBody = options?.body;
    if (typeof requestBody !== 'string')
      throw new Error('Mentor request body must be JSON text.');
    payloads.push(JSON.parse(requestBody) as Record<string, unknown>);
    attempts += 1;
    if (attempts === 1)
      return new Response('temporary failure', { status: 500 });
    return Response.json({
      content: 'Фактический ответ',
      chat_id: 'mentor-chat',
    });
  };

  const store = useAgentStore.getState();
  store.initializeConversation({
    key,
    agent: 'mentor',
    courseId: 'mentor-course-retry',
  });
  const request = {
    key,
    agent: 'mentor' as const,
    courseId: 'mentor-course-retry',
    versionId: 'pinned-version',
    content,
  };
  await assert.rejects(store.sendMessage(request));
  assert.equal(useAgentStore.getState().conversations[key].messages.length, 1);
  assert.equal(
    useAgentStore.getState().conversations[key].error.length > 0,
    true,
  );

  await store.sendMessage({ ...request, retryLastUserMessage: true });
  const conversation = useAgentStore.getState().conversations[key];
  assert.equal(conversation.messages.length, 2);
  assert.equal(conversation.messages[0].text, content);
  assert.equal(conversation.messages[1].text, 'Фактический ответ');
  assert.equal(conversation.status, 'success');
  assert.equal(attempts, 2);
  assert.deepEqual(payloads[0], payloads[1]);
  assert.deepEqual(payloads[0], { role: 'user', content });
});

void test('agent message limit rejects the complete oversized context without sending it', async () => {
  const key = createAgentConversationKey(
    'mentor',
    'mentor-course-limit',
    'pinned-version:mentor-lesson-limit',
  );
  let sent = false;
  responder = () => {
    sent = true;
    return Response.json({ content: 'Unexpected response' });
  };
  useAgentStore.getState().initializeConversation({
    key,
    agent: 'mentor',
    courseId: 'mentor-course-limit',
  });
  await assert.rejects(
    useAgentStore.getState().sendMessage({
      key,
      agent: 'mentor',
      courseId: 'mentor-course-limit',
      versionId: 'pinned-version',
      content: 'x'.repeat(MAX_AGENT_MESSAGE_LENGTH + 1),
    }),
    /Максимум — 10000 символов/,
  );
  assert.equal(sent, false);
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
    if (url.endsWith('/courses/' + courseId + '/learning'))
      return Response.json({
        id: courseId,
        versionId: 'pinned',
        modules: [{ id: moduleId, lessons: [{ id: lessonId }] }],
      });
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
    if (url.endsWith(`/versions/${courseId}/basic-info`))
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
    <LessonPracticeAgent
      courseId="course"
      moduleId="module"
      lessonId="preflight"
    />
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
    calls.some((url) => url.endsWith('/submit')),
    false,
  );
  assert.equal(
    page.root.findByType('textarea').props.value,
    'Keep my solution',
  );
  assert.match(JSON.stringify(page.toJSON()), /Задание или попытка недоступны/);
  await unmount(page);
  page = await render(element);
  assert.equal(
    page.root.findByType('textarea').props.value,
    'Keep my solution',
  );
  assert.equal(
    calls.filter((url) => url.endsWith('/assignment-type/practice')).length,
    1,
  );
  await unmount(page);
});

void test('detailed answers: show all questions, require nonblank responses and submit in order', async () => {
  responder = (url) => {
    assert.ok(url.endsWith('/assignment-type/test'));
    return Response.json({
      attemptId: 'multi',
      version: {
        content: {
          type: 'test',
          testType: 'detailed_answer',
          questions: [{ text: 'GET?' }, { text: 'POST?' }],
        },
      },
    });
  };
  const page = await render(
    <LessonTestAgent courseId="course" moduleId="module" lessonId="details" />,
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
  assert.deepEqual(payload, {
    type: 'test',
    testType: 'detailed_answer',
    responses: [
      { questionIndex: 0, text: 'GET' },
      { questionIndex: 1, text: 'POST' },
    ],
  });
  assert.ok(fields.every((field) => field.props.disabled));
  await unmount(page);
});

void test('practice: dropped files respect formats, single-file limit and removal', async () => {
  const page = await render(
    <LessonPracticeAgent courseId="course" moduleId="module" lessonId="drop" />,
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
    if (url.endsWith('/courses/' + courseId + '/learning'))
      return Response.json({
        id: courseId,
        versionId: 'pinned',
        modules: [{ id: moduleId, lessons: [{ id: lessonId }] }],
      });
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

void test('rejects mixed responses which cannot be submitted as a single test type', async () => {
  responder = () =>
    Response.json({
      attemptId: 'mixed',
      version: {
        content: {
          type: 'test',
          questions: [
            { text: 'Method?', options: ['GET', 'POST'] },
            { text: 'Why?' },
          ],
        },
      },
    });
  const page = await render(
    <LessonTestAgent courseId="course" moduleId="module" lessonId="mixed" />,
  );
  await click(button(page, 'Получить вопросы'));
  assert.match(JSON.stringify(page.toJSON()), /формат вопросов/);
  assert.equal(
    calls.some((url) => url.endsWith('/submit')),
    false,
  );
  await unmount(page);
});
void test('practice submits the selected source extension after restoring a draft', async () => {
  responder = () =>
    Response.json({
      attemptId: 'code',
      version: {
        title: 'Code',
        content: {
          type: 'practice',
          allowedExtensions: ['.pdf', '.py', '.cpp'],
        },
      },
    });
  const element = (
    <LessonPracticeAgent courseId="course" moduleId="module" lessonId="code" />
  );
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
    assert.ok(typeof options?.body === 'string');
    assert.deepEqual(JSON.parse(options.body), {
      type: 'practice',
      storedObjectId: 'stored-file',
    });
    submitted = uploadedFile!;
    return Response.json({ score: 100 });
  };
  await click(button(page, 'Отправить работу'));
  assert.ok(submitted);
  assert.equal((submitted as File).name, 'solution.cpp');
  assert.equal(await (submitted as File).text(), 'int main() {}');
  await unmount(page);
});

for (const [unitType, route, unitId] of [
  ['COURSE_VERSION', 'course_version', 'version-bank'],
  ['MODULE', 'module', 'module-bank'],
  ['LESSON', 'lesson', 'lesson-bank'],
] as const) {
  for (const [kind, Agent, label] of [
    ['TEST', LessonTestAgent, 'Получить вопросы'],
    ['PRACTICE', LessonPracticeAgent, 'Получить задание'],
  ] as const) {
    void test(`${unitType} ${kind}: opening history does not start an attempt`, async () => {
      const fallback = responder;
      const requests: string[] = [];
      responder = (url, options) => {
        requests.push(
          `${options?.method ?? 'GET'} ${url.slice(url.indexOf('/attempts/'))}`,
        );
        if (url.includes('/attempts/my/')) return Response.json({ items: [] });
        return fallback(url, options);
      };
      const page = await render(
        <Agent
          courseId="course-bank"
          courseVersionId="version-bank"
          unitId={unitId}
          unitType={unitType}
          lessonId={unitType === 'LESSON' ? unitId : undefined}
        />,
      );
      try {
        assert.equal(calls.length, 0);
        await act(async () => {
          (
            page.root.findByType('details').props.onToggle as (
              event: unknown,
            ) => void
          )({ currentTarget: { open: true } });
          await tick();
        });
        assert.match(JSON.stringify(page.toJSON()), /Попыток пока нет/);
        const history = `GET /attempts/my/unit/${unitId}/unit-type/${route}/type/${kind.toLowerCase()}?page=1&size=10`;
        assert.deepEqual(requests, [history]);
        await click(button(page, label));
        assert.deepEqual(requests, [
          history,
          `POST /attempts/unit/${unitId}/unit-type/${route}/assignment-type/${kind.toLowerCase()}`,
        ]);
        assert.equal(button(page, label), undefined);
      } finally {
        await unmount(page);
      }
    });
  }
}

void test('teacher bank loads current titles and opens actions only inside the assignment', async () => {
  responder = (url) => {
    if (url.includes('/versions?'))
      return Response.json({
        items: [2, 1].map((version) => ({
          id: 'v' + version,
          version,
          title: 'API ' + version,
          content: { type: 'test', testType: 'multiple_choice' },
          rules: {},
        })),
      });
    return Response.json({
      items: [{ id: 'task', type: 'test', status: 'draft' }],
    });
  };
  const page = await render(
    <AssessmentBank
      course={{
        id: 'course-bank',
        versionId: 'version-bank',
        title: 'Course',
        category: '',
        description: '',
        duration: '',
        level: '',
        difficulty: '',
        format: '',
        tags: [],
        learningObjectives: [],
        learning_objectives: [],
        blocks: [],
        modules: [],
      }}
    />,
  );
  try {
    const row = page.root.findByType('tbody').findByType('tr');
    assert.deepEqual(row.findByType('button').children, ['API 2']);
    assert.equal(row.findAllByType('details').length, 0);
    await click(row);
    assert.ok(button(page, 'Опубликовать'));
    assert.ok(button(page, 'Удалить'));
    assert.equal(calls.length, 2);
    assert.ok(calls[1].includes('/assignments/task/versions?'));
  } finally {
    await unmount(page);
  }
});

void test('teacher creates and publishes a test without starting a student attempt', async () => {
  let sent: unknown;
  responder = (url, options) => {
    if (url.endsWith('/assignments/task/publish'))
      return Response.json({ status: 'published' });
    assert.ok(url.endsWith('/assignments/unit/lesson/lesson-author'));
    if (options?.method === 'POST') {
      assert.ok(typeof options.body === 'string');
      sent = JSON.parse(options.body);
      return Response.json({
        assignment: { id: 'task' },
        version: { id: 'v1' },
      });
    }
    return Response.json({ items: [] });
  };
  const page = await render(
    <AssignmentEditor lessonId="lesson-author" kind="test" />,
  );
  try {
    const change = (field: ReactTestInstance, value: string) =>
      act(() => {
        (field.props.onChange as (e: unknown) => void)({ target: { value } });
      });
    change(page.root.findAllByType('textarea')[0], 'HTTP');
    await click(button(page, 'Далее'));
    await click(button(page, 'Далее'));
    const fields = page.root.findAllByType('textarea');
    change(fields[0], 'Какой метод получает данные?');
    change(page.root.findByProps({ 'aria-label': 'Вариант 1' }), 'GET');
    change(page.root.findByProps({ 'aria-label': 'Вариант 2' }), 'POST');
    await act(async () => {
      (page.root.findByType('form').props.onSubmit as (e: unknown) => void)({
        preventDefault: () => undefined,
      });
      await tick();
    });
    assert.deepEqual((sent as { content: unknown }).content, {
      type: 'test',
      testType: 'multiple_choice',
      questions: [
        {
          text: 'Какой метод получает данные?',
          options: ['GET', 'POST'],
          correctAnswer: 0,
        },
      ],
    });
    await click(button(page, 'Опубликовать задание'));
    assert.ok(calls.at(-1)?.endsWith('/assignments/task/publish'));
    assert.equal(
      calls.some((url) => url.includes('/attempts/')),
      false,
    );
  } finally {
    await unmount(page);
  }
});
void test('review queue is permission gated and grades a pinned attempt rather than a course version', async () => {
  const permissions = usePermissionStore.getState().permissions;
  usePermissionStore.getState().setPermissions([]);
  let sent: unknown;
  let created = false;
  let historyFails = true;
  let putCount = 0;
  let evaluationGetCount = 0;
  const updatedBodies: Record<string, unknown>[] = [];
  let currentScore = 8;
  let currentFeedback = 'Верно';
  let freshCanEdit = true;
  let putMode: 'success' | 'confirm-after-network' | 'not-saved' = 'success';
  let failNextEvaluationGet = false;
  responder = (url, options) => {
    if (
      new URL(url, window.location.origin).pathname ===
        '/api/v1/attempts/courses/course' &&
      new URL(url, window.location.origin).searchParams.get('needs_review') ===
        'true'
    )
      return Response.json({
        items: [
          {
            id: 'submission',
            memberId: 'member',
            assignmentId: 'task',
            versionId: 'v2',
            courseVersion: 3,
            courseVersionId: 'course-version',
            unitType: 'lesson',
            unitId: 'lesson-id',
          },
        ],
      });
    if (url.endsWith('/attempts/submission/courses/course'))
      return Response.json({
        status: 'submitted',
        answers: { responses: [{ question_index: 0, option_index: 1 }] },
      });
    if (url.endsWith('/assignments/task/versions/v2'))
      return Response.json({
        title: 'Test',
        rules: { maxScore: 10 },
        content: {
          questions: [
            { text: 'Method?', options: ['GET', 'POST'], correctAnswer: 1 },
          ],
        },
      });
    if (url.endsWith('/courses/course/evaluations/graded')) {
      if (options?.method !== 'PUT' && failNextEvaluationGet) {
        failNextEvaluationGet = false;
        return Response.json({ error: 'temporary' }, { status: 500 });
      }
      if (options?.method === 'PUT') {
        putCount += 1;
        const body = JSON.parse(
          typeof options.body === 'string' ? options.body : '{}',
        ) as Record<string, unknown>;
        updatedBodies.push(body);
        if (putMode !== 'not-saved') {
          if (typeof body.score === 'number') currentScore = body.score;
          if (typeof body.feedback === 'string')
            currentFeedback = body.feedback;
        }
        if (putMode !== 'success')
          return Promise.reject(new TypeError('network unavailable'));
      } else {
        evaluationGetCount += 1;
      }
      return Response.json({
        id: 'graded',
        examinerId: 'teacher-id',
        examinerType: 'teacher',
        canEdit: freshCanEdit,
        status: 'completed',
        result: 'passed',
        score: currentScore,
        feedback: currentFeedback,
        completedAt: null,
      });
    }
    if (
      new URL(url, window.location.origin).pathname ===
      '/api/v1/courses/course/evaluations/attempt/submission'
    ) {
      if (historyFails)
        return Response.json({ error: 'history unavailable' }, { status: 500 });
      const pageNumber = new URL(url, window.location.origin).searchParams.get(
        'page',
      );
      if (created && pageNumber === '1')
        return Response.json({
          items: [
            {
              id: 'foreign-teacher',
              examinerId: 'other-id',
              examinerType: 'teacher',
              canEdit: false,
              status: 'completed',
              result: 'failed',
              score: 2,
              feedback: 'Другой проверяющий',
              completedAt: null,
            },
            {
              id: 'ai-review',
              examinerId: null,
              examinerType: 'ai',
              canEdit: false,
              status: 'completed',
              result: 'passed',
              score: 10,
              feedback: 'AI',
              completedAt: null,
            },
          ],
          meta: { hasNext: true },
        });
      return Response.json({
        items: created
          ? [
              {
                id: 'graded',
                examinerId: 'teacher-id',
                examinerType: 'teacher',
                canEdit: true,
                status: 'completed',
                result: 'passed',
                score: 8,
                feedback: 'Верно',
                completedAt: null,
              },
            ]
          : [
              {
                id: 'foreign-teacher',
                examinerId: 'other-id',
                examinerType: 'teacher',
                canEdit: false,
                status: 'completed',
                result: 'failed',
                score: 2,
                feedback: 'Другой проверяющий',
                completedAt: null,
              },
              {
                id: 'ai-review',
                examinerId: null,
                examinerType: 'ai',
                canEdit: false,
                status: 'completed',
                result: 'passed',
                score: 10,
                feedback: 'AI',
                completedAt: null,
              },
            ],
        meta: { hasNext: false },
      });
    }
    assert.ok(url.endsWith('/courses/course/evaluations/submission'));
    assert.equal(options?.method, 'POST');
    assert.ok(typeof options.body === 'string');
    sent = JSON.parse(options.body);
    created = true;
    return Response.json({
      id: 'graded',
      examinerId: 'teacher-id',
      examinerType: 'teacher',
      canEdit: true,
      status: 'completed',
      result: 'passed',
      score: 8,
      feedback: 'Верно',
      completedAt: null,
    });
  };
  const page = await render(
    <ReviewQueue
      courseId="course"
      evaluationPolicy="HYBRID"
      evaluationPolicyVersionId="course-version"
    />,
  );
  try {
    assert.equal(page.toJSON(), null);
    await act(async () => {
      usePermissionStore.getState().setPermissions(['assessment:read_review']);
      await tick();
    });
    await act(async () => {
      await tick();
    });
    await click(button(page, 'Открыть'));
    await act(async () => {
      await tick();
    });
    assert.equal(
      calls.some(
        (url) =>
          new URL(url, window.location.origin).pathname ===
          '/api/v1/assignments/task',
      ),
      false,
    );
    await click(button(page, '3. Задание и ответ'));
    assert.match(JSON.stringify(page.toJSON()), /POST/);
    assert.equal(page.root.findAllByType('form').length, 0);
    await act(async () => {
      usePermissionStore
        .getState()
        .setPermissions(['assessment:read_review', 'assessment:review']);
      await tick();
    });
    assert.equal(page.root.findAllByType('form').length, 0);
    assert.match(
      JSON.stringify(page.toJSON()),
      /Не удалось проверить историю оценок/,
    );
    historyFails = false;
    await click(button(page, '← К работам учащихся'));
    await click(button(page, 'Открыть'));
    await act(async () => {
      await tick();
    });
    await click(button(page, '2. История проверок'));
    const detailButtons = page.root.findAllByType('button').filter((item) =>
      item.children
        .filter((child) => typeof child === 'string')
        .join('')
        .includes('Актуальные подробности'),
    );
    await click(detailButtons.at(-1)!);
    await act(async () => {
      await tick();
    });
    assert.ok(
      calls.some((url) =>
        /\/evaluations\/(ai-review|foreign-teacher|graded)(\?|$)/.test(url),
      ),
    );
    assert.doesNotMatch(JSON.stringify(page.toJSON()), /Invalid Date/);
    assert.match(JSON.stringify(page.toJSON()), /Дата не указана/);
    await click(button(page, '3. Задание и ответ'));
    assert.equal(page.root.findAllByType('form').length, 1);
    const change = (field: ReactTestInstance, value: string) =>
      act(() => {
        (field.props.onChange as (e: unknown) => void)({ target: { value } });
      });
    change(
      page.root
        .findAllByType('input')
        .find((field) => field.props.type === 'number')!,
      '8',
    );
    change(
      page.root
        .findAllByType('select')
        .find((field) =>
          field
            .findAllByType('option')
            .some((option) => option.props.value === 'passed'),
        )!,
      'passed',
    );
    change(page.root.findByType('textarea'), 'Верно');
    await act(async () => {
      const submit = page.root.findByType('form').props.onSubmit as (
        e: unknown,
      ) => void;
      submit({ preventDefault: () => undefined });
      submit({ preventDefault: () => undefined });
      await tick();
    });
    assert.deepEqual(sent, { score: 8, result: 'passed', feedback: 'Верно' });
    assert.equal(
      calls.filter((url) =>
        url.endsWith('/courses/course/evaluations/submission'),
      ).length,
      1,
    );
    await act(async () => {
      await tick();
    });
    assert.equal(page.root.findAllByType('form').length, 0);
    assert.match(JSON.stringify(page.toJSON()), /Оценка сохранена/);
    await click(button(page, 'Обновить'));
    await act(async () => {
      await tick();
    });
    await click(button(page, 'Открыть'));
    await act(async () => {
      await tick();
    });
    await click(button(page, '3. Задание и ответ'));
    assert.equal(page.root.findAllByType('form').length, 0);
    assert.match(JSON.stringify(page.toJSON()), /Ваша оценка/);
    freshCanEdit = false;
    const getsBeforeReadOnlyCheck = evaluationGetCount;
    await click(button(page, 'Редактировать'));
    await act(async () => {
      await tick();
    });
    assert.equal(page.root.findAllByType('form').length, 0);
    assert.equal(evaluationGetCount, getsBeforeReadOnlyCheck + 1);
    freshCanEdit = true;
    await click(button(page, 'Редактировать'));
    await act(async () => {
      await tick();
    });
    assert.equal(page.root.findAllByType('form').length, 1);
    assert.equal(page.root.findByType('textarea').props.value, 'Верно');
    const editSubmit = async () => {
      await act(async () => {
        const handler = page.root.findByType('form').props.onSubmit as (
          e: unknown,
        ) => void;
        handler({ preventDefault: () => undefined });
        handler({ preventDefault: () => undefined });
        await tick();
      });
    };
    change(page.root.findByType('textarea'), 'Первое изменение');
    await editSubmit();
    assert.equal(putCount, 1);
    assert.equal(page.root.findAllByType('form').length, 0);
    assert.match(JSON.stringify(page.toJSON()), /Первое изменение/);
    await click(button(page, 'Редактировать'));
    assert.equal(
      page.root.findByType('textarea').props.value,
      'Первое изменение',
    );
    change(
      page.root
        .findAllByType('input')
        .find((field) => field.props.type === 'number')!,
      '9',
    );
    await editSubmit();
    assert.equal(putCount, 2);
    assert.deepEqual(updatedBodies, [
      { feedback: 'Первое изменение' },
      { score: 9 },
    ]);
    assert.equal(currentScore, 9);
    assert.equal(page.root.findAllByType('form').length, 0);
    assert.equal(
      calls.filter((url) =>
        url.endsWith('/courses/course/evaluations/submission'),
      ).length,
      1,
    );
    putMode = 'confirm-after-network';
    await click(button(page, 'Редактировать'));
    await act(async () => {
      await tick();
    });
    change(page.root.findByType('textarea'), 'Подтверждено после ошибки сети');
    await editSubmit();
    assert.equal(putCount, 3);
    assert.equal(page.root.findAllByType('form').length, 0);
    assert.match(
      JSON.stringify(page.toJSON()),
      /Подтверждено после ошибки сети/,
    );

    putMode = 'not-saved';
    await click(button(page, 'Редактировать'));
    await act(async () => {
      await tick();
    });
    change(page.root.findByType('textarea'), 'Черновик без подтверждения');
    await editSubmit();
    assert.equal(putCount, 4);
    assert.equal(page.root.findAllByType('form').length, 1);
    assert.equal(
      page.root.findByType('textarea').props.value,
      'Черновик без подтверждения',
    );
    putMode = 'success';
    await editSubmit();
    assert.equal(putCount, 5);
    assert.equal(page.root.findAllByType('form').length, 0);

    putMode = 'confirm-after-network';
    freshCanEdit = false;
    failNextEvaluationGet = true;
    await click(button(page, 'Редактировать'));
    await act(async () => {
      await tick();
    });
    assert.equal(page.root.findAllByType('form').length, 0);
    freshCanEdit = true;
    await click(button(page, 'Редактировать'));
    await act(async () => {
      await tick();
    });
    change(page.root.findByType('textarea'), 'Неопределённый ответ');
    failNextEvaluationGet = true;
    await editSubmit();
    assert.equal(putCount, 6);
    assert.equal(page.root.findAllByType('form').length, 1);
    assert.equal(
      page.root.findByType('textarea').props.value,
      'Неопределённый ответ',
    );
    freshCanEdit = false;
    await click(button(page, 'Сверить оценку'));
    await act(async () => {
      await tick();
    });
    assert.equal(putCount, 6);
    assert.equal(page.root.findAllByType('form').length, 0);
    assert.match(
      JSON.stringify(page.toJSON()),
      /недоступна для редактирования/,
    );
  } finally {
    await unmount(page);
    usePermissionStore.getState().setPermissions(permissions);
  }
});

void test('review policy gates creation and editing only for the matching course version', async () => {
  const previousPermissions = usePermissionStore.getState().permissions;
  usePermissionStore
    .getState()
    .setPermissions(['assessment:read_review', 'assessment:review']);
  let evaluations: Array<Record<string, unknown>> = [];
  let createCount = 0;
  responder = (url, options) => {
    const pathname = new URL(url, window.location.origin).pathname;
    if (pathname === '/api/v1/attempts/courses/policy-course')
      return Response.json({
        items: [
          {
            id: 'policy-attempt',
            memberId: 'learner',
            assignmentId: 'policy-task',
            versionId: 'task-version',
            courseVersionId: 'attempt-version',
            unitType: 'lesson',
            unitId: 'lesson',
          },
        ],
      });
    if (pathname === '/api/v1/attempts/policy-attempt/courses/policy-course')
      return Response.json({ status: 'submitted', answers: {} });
    if (pathname === '/api/v1/assignments/policy-task/versions/task-version')
      return Response.json({
        title: 'Policy test',
        version: 1,
        rules: { maxScore: 10 },
        content: {},
      });
    if (
      pathname ===
      '/api/v1/courses/policy-course/evaluations/attempt/policy-attempt'
    )
      return Response.json({ items: evaluations, meta: { hasNext: false } });
    if (
      pathname === '/api/v1/courses/policy-course/evaluations/policy-attempt' &&
      options?.method === 'POST'
    ) {
      createCount += 1;
      return Response.json({
        id: 'new-evaluation',
        examinerId: 'teacher',
        examinerType: 'teacher',
        canEdit: true,
        status: 'completed',
        result: 'passed',
        score: 10,
        feedback: 'ok',
        completedAt: null,
      });
    }
    throw new Error('Unexpected request: ' + pathname);
  };
  async function openReview(policy: string, policyVersionId: string) {
    const page = await render(
      <ReviewQueue
        courseId="policy-course"
        evaluationPolicy={policy}
        evaluationPolicyVersionId={policyVersionId}
      />,
    );
    await click(button(page, 'Открыть'));
    await act(async () => {
      await tick();
    });
    await click(button(page, '3. Задание и ответ'));
    return page;
  }
  try {
    evaluations = [];
    const aiOnlyCreate = await openReview('AI_ONLY', 'attempt-version');
    assert.equal(aiOnlyCreate.root.findAllByType('form').length, 0);
    assert.match(JSON.stringify(aiOnlyCreate.toJSON()), /AI_ONLY/);
    await unmount(aiOnlyCreate);

    evaluations = [
      {
        id: 'own',
        examinerId: 'teacher',
        examinerType: 'teacher',
        canEdit: true,
        status: 'completed',
        result: 'passed',
        score: 10,
        feedback: 'ok',
        completedAt: null,
      },
    ];
    const aiOnlyEdit = await openReview('AI_ONLY', 'attempt-version');
    assert.equal(
      aiOnlyEdit.root
        .findAllByType('button')
        .some((item) => item.children.includes('Редактировать')),
      false,
    );
    assert.match(JSON.stringify(aiOnlyEdit.toJSON()), /AI_ONLY/);
    await unmount(aiOnlyEdit);

    evaluations = [
      {
        id: 'ai-pending',
        examinerId: null,
        examinerType: 'ai',
        canEdit: false,
        status: 'processing',
        result: 'needs_revision',
        score: 4,
        feedback: 'pending',
        completedAt: null,
      },
    ];
    const hybridPending = await openReview('HYBRID', 'attempt-version');
    assert.equal(hybridPending.root.findAllByType('form').length, 0);
    assert.match(
      JSON.stringify(hybridPending.toJSON()),
      /после завершения проверки ИИ/,
    );
    await unmount(hybridPending);

    evaluations = [];
    const mismatchedVersion = await openReview('AI_ONLY', 'different-version');
    assert.equal(mismatchedVersion.root.findAllByType('form').length, 1);
    assert.equal(createCount, 0);
    await unmount(mismatchedVersion);
  } finally {
    usePermissionStore.getState().setPermissions(previousPermissions);
  }
});

void test('late evaluation GET cannot overwrite the queue after switching courses', async () => {
  const previousPermissions = usePermissionStore.getState().permissions;
  usePermissionStore
    .getState()
    .setPermissions(['assessment:read_review', 'assessment:review']);
  let resolvePending: ((response: Response) => void) | undefined;
  responder = (url) => {
    const pathname = new URL(url, window.location.origin).pathname;
    if (pathname === '/api/v1/attempts/courses/course-one')
      return Response.json({
        items: [
          {
            id: 'attempt-one',
            memberId: 'learner-one',
            assignmentId: 'task-one',
            versionId: 'version-one',
            courseVersionId: 'course-version-one',
            unitType: 'lesson',
            unitId: 'lesson-one',
          },
        ],
      });
    if (pathname === '/api/v1/attempts/courses/course-two')
      return Response.json({
        items: [
          {
            id: 'attempt-two',
            memberId: 'learner-two',
            assignmentId: 'task-two',
            versionId: 'version-two',
            courseVersionId: 'course-version-two',
            unitType: 'lesson',
            unitId: 'lesson-two',
          },
        ],
      });
    if (
      pathname === '/api/v1/attempts/attempt-one/courses/course-one' ||
      pathname === '/api/v1/attempts/attempt-two/courses/course-two'
    )
      return Response.json({ status: 'submitted', answers: {} });
    if (
      pathname === '/api/v1/assignments/task-one/versions/version-one' ||
      pathname === '/api/v1/assignments/task-two/versions/version-two'
    )
      return Response.json({
        title: 'Task',
        rules: { maxScore: 10 },
        content: {},
      });
    if (
      pathname === '/api/v1/courses/course-one/evaluations/attempt/attempt-one'
    )
      return Response.json({
        items: [
          {
            id: 'evaluation-one',
            examinerId: 'teacher',
            examinerType: 'teacher',
            canEdit: true,
            status: 'completed',
            result: 'passed',
            score: 9,
            feedback: 'stale old evaluation',
            completedAt: null,
          },
        ],
        meta: { hasNext: false },
      });
    if (
      pathname === '/api/v1/courses/course-two/evaluations/attempt/attempt-two'
    )
      return Response.json({ items: [], meta: { hasNext: false } });
    if (pathname === '/api/v1/courses/course-one/evaluations/evaluation-one')
      return new Promise<Response>((resolve) => {
        resolvePending = resolve;
      });
    throw new Error('Unexpected request: ' + pathname);
  };
  const page = await render(<ReviewQueue courseId="course-one" />);
  try {
    await click(button(page, 'Открыть'));
    await act(async () => {
      await tick();
    });
    await click(button(page, '3. Задание и ответ'));
    await click(button(page, 'Редактировать'));
    assert.ok(resolvePending);
    await act(async () => {
      page.update(<ReviewQueue courseId="course-two" />);
      await tick();
    });
    const resolve = resolvePending;
    assert.ok(resolve);
    await act(async () => {
      resolve(
        Response.json({
          id: 'evaluation-one',
          examinerId: 'teacher',
          examinerType: 'teacher',
          canEdit: true,
          status: 'completed',
          result: 'passed',
          score: 9,
          feedback: 'stale old evaluation',
          completedAt: null,
        }),
      );
      await tick();
    });
    const tree = JSON.stringify(page.toJSON());
    assert.match(tree, /rner-two/);
    assert.doesNotMatch(tree, /stale old evaluation/);
  } finally {
    await unmount(page);
    usePermissionStore.getState().setPermissions(previousPermissions);
  }
});

void test('PUT reconciliation rebases unchanged fields and requires explicit resolution for same-field conflicts', async () => {
  const previousPermissions = usePermissionStore.getState().permissions;
  usePermissionStore
    .getState()
    .setPermissions(['assessment:read_review', 'assessment:review']);
  let evaluation: Record<string, unknown> = {
    id: 'rebase-evaluation',
    examinerId: 'teacher',
    examinerType: 'teacher',
    canEdit: true,
    status: 'completed',
    result: 'passed',
    score: 8,
    feedback: 'Original feedback',
    completedAt: null,
  };
  let failNextPut = false;
  let scoreOnNextGet: number | null = null;
  const putBodies: Record<string, unknown>[] = [];
  responder = (url, options) => {
    const pathname = new URL(url, window.location.origin).pathname;
    if (pathname === '/api/v1/attempts/courses/rebase-course')
      return Response.json({
        items: [
          {
            id: 'rebase-attempt',
            memberId: 'learner',
            assignmentId: 'rebase-task',
            versionId: 'rebase-version',
            courseVersionId: 'rebase-course-version',
            unitType: 'lesson',
            unitId: 'lesson',
          },
        ],
      });
    if (pathname === '/api/v1/attempts/rebase-attempt/courses/rebase-course')
      return Response.json({ status: 'submitted', answers: {} });
    if (pathname === '/api/v1/assignments/rebase-task/versions/rebase-version')
      return Response.json({
        title: 'Rebase test',
        rules: { maxScore: 10 },
        content: {},
      });
    if (
      pathname ===
      '/api/v1/courses/rebase-course/evaluations/attempt/rebase-attempt'
    )
      return Response.json({ items: [evaluation], meta: { hasNext: false } });
    if (
      pathname === '/api/v1/courses/rebase-course/evaluations/rebase-evaluation'
    ) {
      if (options?.method === 'PUT') {
        const body = JSON.parse(
          typeof options.body === 'string' ? options.body : '{}',
        ) as Record<string, unknown>;
        putBodies.push(body);
        if (failNextPut) {
          failNextPut = false;
          return Promise.reject(new TypeError('network unavailable'));
        }
        evaluation = {
          ...evaluation,
          ...(typeof body.result === 'string' ? { result: body.result } : {}),
          ...(typeof body.score === 'number' ? { score: body.score } : {}),
          ...(typeof body.feedback === 'string'
            ? { feedback: body.feedback }
            : {}),
        };
        return Response.json(evaluation);
      }
      if (scoreOnNextGet !== null) {
        evaluation = { ...evaluation, score: scoreOnNextGet };
        scoreOnNextGet = null;
      }
      return Response.json(evaluation);
    }
    throw new Error('Unexpected request: ' + pathname);
  };
  const page = await render(<ReviewQueue courseId="rebase-course" />);
  try {
    await click(button(page, 'Открыть'));
    await act(async () => {
      await tick();
    });
    await click(button(page, '3. Задание и ответ'));
    await click(button(page, 'Редактировать'));
    await act(async () => {
      await tick();
    });
    const change = (field: ReactTestInstance, value: string) =>
      act(() => {
        (field.props.onChange as (event: unknown) => void)({
          target: { value },
        });
      });
    const submit = async () =>
      act(async () => {
        const handler = page.root.findByType('form').props.onSubmit as (
          event: unknown,
        ) => void;
        handler({ preventDefault: () => undefined });
        await tick();
      });

    change(page.root.findByType('textarea'), 'Updated feedback');
    failNextPut = true;
    scoreOnNextGet = 9;
    await submit();
    assert.equal(page.root.findByType('input').props.value, '9');
    assert.equal(
      page.root.findByType('textarea').props.value,
      'Updated feedback',
    );
    await submit();
    assert.deepEqual(putBodies, [
      { feedback: 'Updated feedback' },
      { feedback: 'Updated feedback' },
    ]);
    assert.equal(evaluation.score, 9);
    assert.equal(evaluation.feedback, 'Updated feedback');

    await click(button(page, 'Редактировать'));
    await act(async () => {
      await tick();
    });
    change(
      page.root
        .findAllByType('input')
        .find((field) => field.props.type === 'number')!,
      '10',
    );
    failNextPut = true;
    scoreOnNextGet = 7;
    await submit();
    assert.equal(
      page.root
        .findAllByType('input')
        .find((field) => field.props.type === 'number')!.props.value,
      '7',
    );
    assert.match(JSON.stringify(page.toJSON()), /10 баллов/);
    await click(button(page, 'Применить мой черновик'));
    assert.equal(
      page.root
        .findAllByType('input')
        .find((field) => field.props.type === 'number')!.props.value,
      '10',
    );
    await submit();
    assert.deepEqual(putBodies.at(-1), { score: 10 });
    assert.equal(evaluation.score, 10);
  } finally {
    await unmount(page);
    usePermissionStore.getState().setPermissions(previousPermissions);
  }
});

void test('review queue remains hidden without read-review permission', async () => {
  const permissions = usePermissionStore.getState().permissions;
  usePermissionStore.getState().setPermissions([]);
  const page = await render(<ReviewQueue courseId="course" />);
  try {
    assert.equal(page.toJSON(), null);
    assert.equal(
      calls.some((url) => url.includes('/attempts/courses/course')),
      false,
    );
  } finally {
    await unmount(page);
    usePermissionStore.getState().setPermissions(permissions);
  }
});

void test('lesson availability respects course switches and actual lesson assignments', () => {
  const course = {
    courseSettings: { mentorEnabled: false },
    assignmentSettings: { testsEnabled: false, creationPolicy: 'ai_only' },
  };
  const p = lessonPolicy(course, { assignmentTypes: ['test', 'practice'] });
  assert.equal(p.tests, false);
  assert.equal(p.practice, true);
  assert.equal(p.manual, false);
  assert.equal(p.mentor, false);
  assert.equal(
    lessonPolicy({}, { assignmentTypes: [] }).allows('questions'),
    false,
  );
  assert.equal(lessonPolicy({}, { assignmentTypes: ['test'] }).practice, false);
  assert.equal(
    lessonPolicy(
      { assignmentSettings: { autoGenerateMissing: true } },
      { assignmentTypes: [] },
    ).tests,
    false,
  );
  assert.equal(lessonPolicy({}, {}).tests, false);
  assert.equal(lessonPolicy({}, { assignmentTypes: ['TEST'] }).tests, true);
});
void test('navigation checks the preceding lesson across modules and skips disabled parts', () => {
  const course = {
    courseSettings: { navigationPolicy: 'sequential' },
    assignmentSettings: { practiceEnabled: false },
    blocks: [
      { lessons: [{ id: 'one', assignmentTypes: ['TEST'] }] },
      { lessons: [{ id: 'two', assignmentTypes: ['TEST'] }] },
    ],
  };
  assert.equal(lessonLocks(course, {}).has('two'), true);
  assert.equal(lessonLocks(course, { one: { id: 'progress' } }).size, 0);
  course.courseSettings.navigationPolicy = 'require_completion';
  assert.equal(
    lessonLocks(course, { one: { theoryCompletedAt: 'now' } }).has('two'),
    true,
  );
  assert.equal(
    lessonLocks(course, {
      one: { theoryCompletedAt: 'now', testCompletedAt: 'now' },
    }).size,
    0,
  );
  course.courseSettings.navigationPolicy = 'free';
  assert.equal(lessonLocks(course, {}).size, 0);
});
