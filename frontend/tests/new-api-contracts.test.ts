import {
  createSession,
  updateSession,
} from '../src/entities/progress/api/theory-session-api';
import { useCourseProgram } from '../src/entities/course/model/use-course-program';
import { useCourseAccess, usePermissionStore } from '../src/entities/session';
import { extractTaskId } from '../src/entities/agent-chat/lib/agent-chat-utils';
import '../src/entities/feedback/api/feedback-api.test';
import test from 'node:test';
import assert from 'node:assert/strict';
import { createElement } from 'react';
import { act, create } from 'react-test-renderer';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';
import {
  fetchNotifications,
  fetchUnreadCount,
  markNotificationRead,
} from '../src/entities/notification';
import { NotificationsPage } from '../src/pages/notifications';
import { NotificationPreview } from '../src/widgets/header/ui/NotificationPreview';
import { GenerationControl } from '../src/shared/ui/ai-chat/GenerationControl';

import {
  calls,
  requestBodyProvided,
  requestOptions,
  setResponder,
} from './fixtures/api';
import { ApiError, createApiError } from '../src/shared/api/api-error';
import { apiFetch } from '../src/shared/api/backend';
import {
  readStoredSession,
  saveStoredSession,
} from '../src/shared/api/session';
import { cancelAndResolveGeneration } from '../src/entities/course/api/cancel-generation';
import { getErrorMessage } from '../src/shared/lib/errors';
import {
  inviteToCourse,
  fetchCourseInvitationsPage,
  revokeCourseInvitation,
  acceptCourseInvitation,
} from '../src/entities/invitation/api/invitation-api';
import {
  fetchCourseMembersPage,
  normalizeCourseStudentsPage,
} from '../src/entities/course/api/members-api';
import { CourseMetricsSummary } from '../src/widgets/course-metrics/ui/CourseMetricsSummary';
import { LessonMetricsDashboard } from '../src/widgets/course-metrics/ui/LessonMetricsDashboard';
import { CourseInviteDialog } from '../src/features/invite/ui/CourseInviteDialog';
import { fetchCourseStudentsProgress } from '../src/entities/progress/api/progress-api';
import {
  createCourse,
  getStudentProgram,
  updateCourse,
  publishCourse,
  setCourseInviteOnly,
  createModule,
  createLesson,
  updateModule,
  updateLesson,
  updateLessonContentBlocks,
  assignLessonToModule,
  getGenerationSession,
  cancelGenerationSession,
} from '../src/entities/course/api/course-api';
import {
  askInterviewerAgent,
  askModuleInterviewerAgent,
  askLessonInterviewerAgent,
  askEditorAgent,
  askMentorAgent,
} from '../src/entities/agent-chat/api/agent-api';
import {
  createAssignment,
  createAssignmentVersion,
  getAssignment,
  getAssignmentVersion,
  listUnitAssignments,
  submitAssessmentTest,
  updateAssignmentStatus,
  deleteDraftAssignment,
  getEvaluation,
  getEvaluationById,
  updateEvaluation,
  listAttemptEvaluations,
  startAssessmentAttempt,
  generateLessonTest,
  checkLessonTest,
  generateLessonPractice,
  checkLessonPractice,
} from '../src/features/lesson-assessment/api/assessment-api';
import {
  courseBasicToLearningCourse,
  lessonBasicToLearningLesson,
} from '../src/entities/course/lib/mappers';
const C = '10000000-0000-4000-8000-000000000001';

/* eslint-disable @typescript-eslint/no-unnecessary-type-assertion, @typescript-eslint/no-unsafe-call, @typescript-eslint/no-unsafe-return, @typescript-eslint/require-await */
function renderedText(node: unknown): string {
  if (typeof node === 'string' || typeof node === 'number') return String(node);
  if (Array.isArray(node)) return node.map(renderedText).join(' ');
  if (node && typeof node === 'object' && 'children' in node)
    return renderedText((node as { children?: unknown }).children);
  return '';
}

void test('course permissions follow the pinned program and editor version', async () => {
  setResponder((path) => {
    if (path.startsWith('/members?'))
      return { items: [{ courseId: C, id: L }] };
    if (path === `/courses/${C}/learning`)
      return { courseId: C, id: L, modules: [] };
    if (path === `/versions/courses/${C}`) return { items: [{ id: M }] };
    if (path.startsWith(`/versions/${M}`)) return { id: M, modules: [] };
    if (path.endsWith('/permissions')) return ['course:update'];
    throw new Error(path);
  });
  usePermissionStore.getState().setPermissions(['course:update']);
  function Probe({ mode }: { mode: 'editor' | 'viewer' }) {
    const program = useCourseProgram(C, mode);
    const access = useCourseAccess(program.course?.versionId);
    assert.equal(access.canEdit && (program.pending || access.pending), false);
    return createElement('span', null, access.canEdit ? 'allowed' : 'closed');
  }
  let view: ReturnType<typeof create> | undefined;
  try {
    await act(async () => {
      view = create(createElement(Probe, { mode: 'viewer' }));
    });
    assert.equal(renderedText(view?.toJSON()), 'allowed');
    await act(async () => {
      view?.update(createElement(Probe, { mode: 'editor' }));
    });
    assert.equal(renderedText(view?.toJSON()), 'allowed');
    assert.deepEqual(
      calls
        .map(({ path }) => path)
        .filter((path) => path.endsWith('/permissions')),
      [`/members/${L}/permissions`, `/members/${M}/permissions`],
    );
  } finally {
    act(() => view?.unmount());
    usePermissionStore.getState().resetPermissions();
  }
});

void test('CourseInviteDialog paginates members forward/back and renders role', async () => {
  Object.defineProperty(globalThis, 'document', {
    configurable: true,
    value: {
      activeElement: null,
      querySelector() {
        return null;
      },
      body: { style: { overflow: '' } },
    },
  });
  Object.defineProperty(globalThis, 'HTMLElement', {
    configurable: true,
    value: class HTMLElement {},
  });
  Object.defineProperty(globalThis, 'window', {
    configurable: true,
    value: {
      setTimeout,
      clearTimeout,
      addEventListener() {},
      removeEventListener() {},
    },
  });
  const requests: string[] = [];
  let failNextCursorOnce = true;
  setResponder((path) => {
    requests.push(path);
    if (path.startsWith('/members/')) {
      const cursor = new URL(`http://local${path}`).searchParams.get('cursor');
      if (cursor && failNextCursorOnce) {
        failNextCursorOnce = false;
        throw new Error('member page failed');
      }
      return cursor
        ? {
            items: [{ id: 'm2', user_id: 'u2', role: 'teacher' }],
            meta: {
              type: 'cursor',
              next_cursor: null,
              has_next: false,
              size: 20,
            },
          }
        : {
            items: [{ id: 'm1', user_id: 'u1', role: 'member' }],
            meta: {
              type: 'cursor',
              next_cursor: 'cursor-2',
              has_next: true,
              size: 20,
            },
          };
    }
    if (path.startsWith('/courses/invitations/'))
      return {
        items: [],
        page: 1,
        size: 20,
        total: 0,
        pages: 1,
        has_next: false,
      };
    if (path.startsWith('/users/'))
      return { id: path.split('/').at(-1), full_name: 'Участник' };
    return {};
  });
  let view: ReturnType<typeof create> | undefined;
  await act(async () => {
    view = create(
      createElement(CourseInviteDialog, {
        open: true,
        onClose() {},
        courseId: C,
        canViewMembers: true,
      }),
    );
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
  const memberTab = view!.root.findAll(
    (node) =>
      node.type === 'button' &&
      renderedText(node.props.children).includes('Участники'),
  )[0]!;
  await act(async () => {
    memberTab.props.onClick();
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
  assert.equal(
    requests.find((path) => path.startsWith('/members/')),
    `/members/${C}?size=20`,
  );
  assert.match(renderedText(view?.toJSON()), /Студент/);
  const more = view!.root.findAll(
    (node) =>
      node.type === 'button' &&
      renderedText(node.props.children) === 'Показать ещё',
  )[0]!;
  await act(async () => {
    more.props.onClick();
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
  assert.ok(requests.includes(`/members/${C}?size=20&cursor=cursor-2`));
  assert.match(renderedText(view?.toJSON()), /member page failed/);
  assert.match(renderedText(view?.toJSON()), /Участник/);
  const retry = view!.root.findAll(
    (node) =>
      node.type === 'button' &&
      renderedText(node.props.children) === 'Повторить',
  )[0]!;
  await act(async () => {
    retry.props.onClick();
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
  assert.equal(
    requests.filter((path) => path === `/members/${C}?size=20&cursor=cursor-2`)
      .length,
    2,
  );
  assert.match(renderedText(view?.toJSON()), /Преподаватель/);
  const back = view!.root.findAll(
    (node) =>
      node.type === 'button' && renderedText(node.props.children) === 'Назад',
  )[0]!;
  await act(async () => {
    back.props.onClick();
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
  assert.equal(
    requests.filter((path) => path === `/members/${C}?size=20`).length,
    2,
  );
  act(() => view?.unmount());
});

void test('CourseInviteDialog resets course cursor state and ignores a late request after context switch and close', async () => {
  const secondCourse = 'different-course';
  let resolveFirst: ((value: Record<string, unknown>) => void) | undefined;
  setResponder((path) => {
    if (path === `/members/${C}?size=20`)
      return new Promise((resolve) => {
        resolveFirst = resolve;
      });
    if (path.startsWith('/members/'))
      return {
        items: [{ id: 'm-new', user_id: 'u-new', role: 'moderator' }],
        meta: { type: 'cursor', next_cursor: null, has_next: false, size: 20 },
      };
    if (path.startsWith('/courses/invitations/'))
      return {
        items: [],
        page: 1,
        size: 20,
        total: 0,
        pages: 1,
        has_next: false,
      };
    if (path.startsWith('/users/'))
      return { id: 'u-new', full_name: 'Новый участник' };
    return {};
  });
  let view: ReturnType<typeof create> | undefined;
  await act(async () => {
    view = create(
      createElement(CourseInviteDialog, {
        open: true,
        onClose() {},
        courseId: C,
        canViewMembers: true,
      }),
    );
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
  const tab = view!.root.findAll(
    (node) =>
      node.type === 'button' &&
      renderedText(node.props.children).includes('Участники'),
  )[0]!;
  await act(async () => {
    tab.props.onClick();
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
  const memberRequest = calls.findIndex(
    (call) => call.path === `/members/${C}?size=20`,
  );
  await act(async () => {
    view!.update(
      createElement(CourseInviteDialog, {
        open: true,
        onClose() {},
        courseId: secondCourse,
        canViewMembers: true,
      }),
    );
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
  const secondTab = view!.root.findAll(
    (node) =>
      node.type === 'button' &&
      renderedText(node.props.children).includes('Участники'),
  )[0]!;
  await act(async () => {
    secondTab.props.onClick();
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
  assert.ok(
    calls.some((call) => call.path === `/members/${secondCourse}?size=20`),
  );
  assert.equal(requestOptions[memberRequest]?.signal?.aborted, true);
  await act(async () => {
    resolveFirst?.({
      items: [{ id: 'stale', user_id: 'stale-user', role: 'teacher' }],
      meta: {
        type: 'cursor',
        next_cursor: 'stale-next',
        has_next: true,
        size: 20,
      },
    });
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
  assert.doesNotMatch(renderedText(view?.toJSON()), /stale/i);
  const secondMemberRequest = calls.findIndex(
    (call) => call.path === `/members/${secondCourse}?size=20`,
  );
  await act(async () => {
    view!.update(
      createElement(CourseInviteDialog, {
        open: false,
        onClose() {},
        courseId: secondCourse,
        canViewMembers: true,
      }),
    );
  });
  assert.equal(requestOptions[secondMemberRequest]?.signal?.aborted, true);
  act(() => view?.unmount());
});

void test('LessonMetricsDashboard loads next cursor page without replacing the selected student', async () => {
  setResponder((path) => {
    if (path.startsWith('/members/')) {
      const cursor = new URL(`http://local${path}`).searchParams.get('cursor');
      return cursor
        ? {
            items: [
              { id: 'm2', user_id: 'u2', role: 'member' },
              { id: 'm2', user_id: 'u2', role: 'member' },
            ],
            meta: {
              type: 'cursor',
              next_cursor: 'cursor-2',
              has_next: true,
              size: 20,
            },
          }
        : {
            items: [{ id: 'm1', user_id: 'u1', role: 'member' }],
            meta: {
              type: 'cursor',
              next_cursor: 'cursor-2',
              has_next: true,
              size: 20,
            },
          };
    }
    if (path.startsWith('/users/'))
      return {
        id: path.split('/').at(-1),
        full_name: path.endsWith('u2') ? 'Second User' : 'First User',
      };
    return { items: [] };
  });
  let view: ReturnType<typeof create> | undefined;
  await act(async () => {
    view = create(
      createElement(LessonMetricsDashboard, { courseId: C, lesson: { id: L } }),
    );
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
  const select = view!.root.findByType('select');
  await act(async () => select.props.onChange({ target: { value: 'u1' } }));
  const loadMore = view!.root.findAll(
    (node) =>
      node.type === 'button' &&
      renderedText(node.props.children) === 'Загрузить ещё учащихся',
  )[0]!;
  await act(async () => {
    loadMore.props.onClick();
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
  assert.equal(view!.root.findByType('select').props.value, 'u1');
  assert.deepEqual(
    view!.root
      .findAllByType('option')
      .map((option) => option.props.value)
      .filter(Boolean),
    ['u1', 'u2'],
  );
  await act(async () =>
    view!.root.findByType('select').props.onChange({ target: { value: 'u2' } }),
  );
  assert.equal(view!.root.findByType('select').props.value, 'u2');
  assert.equal(
    view!.root.findAll(
      (node) =>
        node.type === 'button' &&
        renderedText(node.props.children) === 'Загрузить ещё учащихся',
    ).length,
    0,
  );
  assert.equal(
    calls.filter((call) => call.path.startsWith(`/members/${C}`)).length,
    2,
  );
  act(() => view?.unmount());
});

void test('LessonMetricsDashboard retries a failed cursor and clears participants on course change', async () => {
  const secondCourse = 'different-course';
  let failOnce = true;
  const memberPaths: string[] = [];
  setResponder((path) => {
    if (path.startsWith('/members/')) {
      memberPaths.push(path);
      if (path.includes('cursor=cursor-retry') && failOnce) {
        failOnce = false;
        throw new Error('retry this page');
      }
      if (path.startsWith(`/members/${secondCourse}`))
        return {
          items: [{ id: 'm3', user_id: 'u3', role: 'member' }],
          meta: {
            type: 'cursor',
            next_cursor: null,
            has_next: false,
            size: 20,
          },
        };
      if (path.includes('cursor=cursor-retry'))
        return {
          items: [{ id: 'm2', user_id: 'u2', role: 'member' }],
          meta: {
            type: 'cursor',
            next_cursor: null,
            has_next: false,
            size: 20,
          },
        };
      return {
        items: [{ id: 'm1', user_id: 'u1', role: 'member' }],
        meta: {
          type: 'cursor',
          next_cursor: 'cursor-retry',
          has_next: true,
          size: 20,
        },
      };
    }
    if (path.startsWith('/users/'))
      return { id: path.split('/').at(-1), full_name: 'Student' };
    return { items: [] };
  });
  let view: ReturnType<typeof create> | undefined;
  await act(async () => {
    view = create(
      createElement(LessonMetricsDashboard, { courseId: C, lesson: { id: L } }),
    );
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
  const clickLoadMore = async () => {
    const button = view!.root.findAll(
      (node) =>
        node.type === 'button' &&
        renderedText(node.props.children).includes('Загрузить ещё учащихся'),
    )[0]!;
    await act(async () => {
      button.props.onClick();
      await new Promise((resolve) => setTimeout(resolve, 0));
    });
  };
  await clickLoadMore();
  assert.deepEqual(
    view!.root
      .findAllByType('option')
      .map((option) => option.props.value)
      .filter(Boolean),
    ['u1'],
  );
  await clickLoadMore();
  assert.equal(
    memberPaths.filter(
      (path) => path === `/members/${C}?size=20&cursor=cursor-retry`,
    ).length,
    2,
  );
  assert.deepEqual(
    view!.root
      .findAllByType('option')
      .map((option) => option.props.value)
      .filter(Boolean),
    ['u1', 'u2'],
  );
  await act(async () => {
    view!.update(
      createElement(LessonMetricsDashboard, {
        courseId: secondCourse,
        lesson: { id: L },
      }),
    );
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
  assert.deepEqual(
    view!.root
      .findAllByType('option')
      .map((option) => option.props.value)
      .filter(Boolean),
    ['u3'],
  );
  act(() => view?.unmount());
});

/* eslint-enable @typescript-eslint/no-unnecessary-type-assertion, @typescript-eslint/no-unsafe-call, @typescript-eslint/no-unsafe-return, @typescript-eslint/require-await */
void test('member normalization retains backend role and member fields', () => {
  const page = normalizeCourseStudentsPage(
    {
      items: [
        {
          id: 'm',
          course_id: C,
          user_id: 'u',
          role: 'member',
          created_at: 'created',
          updated_at: 'updated',
          deleted_at: null,
        },
      ],
      meta: { type: 'cursor', next_cursor: null, has_next: false, size: 20 },
    },
    20,
  );
  assert.equal(page.items[0]?.role, 'member');
  assert.equal(page.items[0]?.courseId, C);
  assert.equal(page.items[0]?.userId, 'u');
  assert.equal(page.items[0]?.createdAt, 'created');
});

void test('course summary loads all cursor pages, excludes non-members, and joins independent order by member id', async () => {
  const students = Array.from({ length: 151 }, (_, index) => ({
    id: `m${index}`,
    course_id: C,
    user_id: `u${index}`,
    role: 'member',
  }));
  students.push({
    id: 'teacher',
    course_id: C,
    user_id: 'teacher-user',
    role: 'teacher',
  });
  setResponder((path) => {
    if (path.startsWith('/members/')) {
      const cursor = new URL(`http://local${path}`).searchParams.get('cursor');
      return cursor
        ? {
            items: students.slice(100),
            meta: {
              type: 'cursor',
              next_cursor: null,
              has_next: false,
              size: 100,
            },
          }
        : {
            items: students.slice(0, 100),
            meta: {
              type: 'cursor',
              next_cursor: 'members-2',
              has_next: true,
              size: 100,
            },
          };
    }
    const cursor = new URL(`http://local${path}`).searchParams.get('cursor');
    const allProgress = students.slice(0, 151).map((member, index) => ({
      id: `p${index}`,
      member_id: member.id,
      progress_percent: index === 150 ? 100 : 0,
    }));
    return cursor
      ? {
          items: allProgress.slice(100),
          meta: {
            type: 'cursor',
            next_cursor: null,
            has_next: false,
            size: 100,
          },
        }
      : {
          items: allProgress.slice(0, 100).reverse(),
          meta: {
            type: 'cursor',
            next_cursor: 'progress-2',
            has_next: true,
            size: 100,
          },
        };
  });
  let view: ReturnType<typeof create> | undefined;
  await act(async () => {
    view = create(createElement(CourseMetricsSummary, { courseId: C }));
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
  const rendered = JSON.stringify(view?.toJSON());
  assert.match(rendered, /151/);
  assert.equal(
    calls.filter((call) => call.path.startsWith('/members/')).length,
    2,
  );
  assert.equal(
    calls.filter((call) => call.path.includes('/progress/courses/')).length,
    2,
  );
  act(() => view?.unmount());
});

void test('course summary rejects has_next without a cursor and does not publish partial metrics', async () => {
  setResponder((path) =>
    path.startsWith('/members/')
      ? {
          items: [{ id: 'm1', user_id: 'u1', role: 'member' }],
          meta: {
            type: 'cursor',
            next_cursor: null,
            has_next: true,
            size: 100,
          },
        }
      : {
          items: [],
          meta: {
            type: 'cursor',
            next_cursor: null,
            has_next: false,
            size: 100,
          },
        },
  );
  let view: ReturnType<typeof create> | undefined;
  await act(async () => {
    view = create(createElement(CourseMetricsSummary, { courseId: C }));
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
  const rendered = JSON.stringify(view?.toJSON());
  assert.match(rendered, /не вернул курсор следующей страницы участников/i);
  assert.doesNotMatch(rendered, /Студентов<\/span>[\s\S]{0,150}>1</);
  act(() => view?.unmount());
});

void test('course summary hides all metrics when an intermediate progress page fails', async () => {
  setResponder((path) => {
    if (path.startsWith('/members/'))
      return {
        items: [{ id: 'm1', user_id: 'u1', role: 'member' }],
        meta: { type: 'cursor', next_cursor: null, has_next: false, size: 100 },
      };
    if (new URL(`http://local${path}`).searchParams.has('cursor'))
      throw new Error('progress page failed');
    return {
      items: [{ id: 'p1', member_id: 'm1', progress_percent: 100 }],
      meta: {
        type: 'cursor',
        next_cursor: 'progress-next',
        has_next: true,
        size: 100,
      },
    };
  });
  let view: ReturnType<typeof create> | undefined;
  await act(async () => {
    view = create(createElement(CourseMetricsSummary, { courseId: C }));
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
  const rendered = JSON.stringify(view?.toJSON());
  assert.match(rendered, /progress page failed/);
  assert.doesNotMatch(rendered, /Завершили курс[\s\S]{0,220}>1</);
  act(() => view?.unmount());
});

void test('course member and progress lists use cursor meta and preserve opaque cursors', async () => {
  const opaque = 'opaque+/=cursor';
  setResponder((path) => {
    if (path.startsWith('/members/'))
      return {
        items: [{ id: 'm1', course_id: C, user_id: 'u1' }],
        meta: { type: 'cursor', next_cursor: opaque, has_next: true, size: 20 },
      };
    return {
      items: [{ id: 'p1', member_id: 'm1' }],
      meta: { type: 'cursor', next_cursor: null, has_next: false, size: 100 },
    };
  });
  const members = await fetchCourseMembersPage(C, { size: 20 });
  assert.equal(calls[0]?.path, `/members/${C}?size=20`);
  assert.equal(members.nextCursor, opaque);
  assert.equal(members.hasNext, true);
  await fetchCourseMembersPage(C, { cursor: opaque, size: 20 });
  assert.equal(
    calls[1]?.path,
    `/members/${C}?size=20&cursor=${encodeURIComponent(opaque)}`,
  );
  assert.doesNotMatch(calls[0]?.path || '', /page=/);
  const progress = await fetchCourseStudentsProgress(C, { size: 100 });
  assert.equal(calls[2]?.path, `/progress/courses/${C}/members?size=100`);
  assert.equal(progress.items[0]?.member_id, 'm1');
  assert.equal(progress.hasNext, false);
});
const M = '20000000-0000-4000-8000-000000000001';
const L = '30000000-0000-4000-8000-000000000001';

void test('notifications pass the unread filter and mark a single notification as read', async () => {
  const signal = new AbortController().signal;
  const notification = {
    id: C,
    title: 'Приглашение на курс',
    message: 'Вас пригласили на курс.',
    type: 'course_invited',
    created_at: '2026-01-01T12:00:00Z',
    data: {},
    read: false,
  };
  setResponder((path, method) => {
    if (method === 'PATCH') return { ...notification, read: true };
    if (path.endsWith('/unread-count')) return { unread_count: null };
    return { items: [notification], total: 1, has_next: false };
  });

  assert.deepEqual((await fetchNotifications(2, true, signal)).items, [
    notification,
  ]);
  assert.deepEqual((await fetchNotifications(1, false, signal, 3)).items, [
    notification,
  ]);
  assert.equal(await fetchUnreadCount(signal), 0);
  assert.equal((await markNotificationRead(C)).read, true);
  assert.deepEqual(
    calls.map(({ path, method }) => [method, path]),
    [
      ['GET', '/notifications?page=2&size=10&unread_only=true'],
      ['GET', '/notifications?page=1&size=3&unread_only=false'],
      ['GET', '/notifications/unread-count'],
      ['PATCH', `/notifications/${C}/read`],
    ],
  );
});

void test('the demo invitation disappears from Unread and the page returns to its opening route', () => {
  setResponder(() => assert.fail('Demo notifications must not call the API'));
  const invitation = {
    id: C,
    email: '',
    user_id: null,
    title: 'Приглашение на курс',
    message: 'Основы работы с ИИ',
    type: 'course_invited' as const,
    read: false,
    created_at: '',
    data: {},
  };
  let readId = '';
  const props = {
    demoItems: [invitation],
    onRead: (id: string) => {
      readId = id;
    },
    onRefresh: () => assert.fail('Demo notifications must not fetch a count'),
  };
  function PreviousPage() {
    const { pathname, search, hash } = useLocation();
    return createElement('output', null, `${pathname}${search}${hash}`);
  }
  const previousRoute = '/courses?level=beginner#catalog';
  const page = (currentProps: typeof props) =>
    createElement(
      MemoryRouter,
      {
        initialEntries: [
          previousRoute,
          {
            pathname: '/notifications',
            search: '?notifications-demo=1',
            hash: '#previous-view',
            state: { fromNotificationPreview: true },
          },
        ],
      },
      createElement(
        Routes,
        null,
        createElement(Route, {
          path: '/courses',
          element: createElement(PreviousPage),
        }),
        createElement(Route, {
          path: '/notifications',
          element: [
            createElement(NotificationPreview, {
              key: 'preview',
              href: '/notifications?notifications-demo=1',
              count: 0,
              demoItems: currentProps.demoItems,
              buttonClass: '',
            }),
            createElement(NotificationsPage, { key: 'page', ...currentProps }),
          ],
        }),
      ),
    );
  const view = create(page(props));
  const click = (label: string) => {
    const button = view.root
      .findAllByType('button')
      .find((node) =>
        node.children.some(
          (child) => typeof child === 'string' && child.trim() === label,
        ),
      );
    assert.ok(button);
    const onClick = button.props.onClick as () => void;
    act(onClick);
  };
  Object.defineProperty(globalThis, 'document', {
    configurable: true,
    value: new EventTarget(),
  });
  try {
    click('Непрочитанные');
    assert.equal(view.root.findAllByType('li').length, 1);
    click('Отметить прочитанным');
    assert.equal(readId, C);
    act(() =>
      view.update(
        page({
          ...props,
          demoItems: [{ ...invitation, read: true }],
        }),
      ),
    );
    assert.equal(view.root.findAllByType('li').length, 0);
    click('Все');
    assert.equal(view.root.findAllByType('li').length, 1);
    assert.ok(
      view.root
        .findAllByType('button')
        .some((node) => node.children.includes('Прочитано')),
    );
    assert.deepEqual(calls, []);
    const bell = view.root.findByProps({ title: 'Уведомления' });
    act(bell.props.onClick as () => void);
    const allNotifications = view.root
      .findAllByType('a')
      .find(
        (link) => link.props.href === '/notifications?notifications-demo=1',
      );
    assert.ok(allNotifications);
    const followLink = allNotifications.props.onClick as (event: {
      button: number;
      preventDefault: () => void;
    }) => void;
    act(() => followLink({ button: 0, preventDefault() {} }));
    click('Вернуться назад');
    assert.deepEqual(view.root.findByType('output').children, [previousRoute]);
  } finally {
    act(() => view.unmount());
    Reflect.deleteProperty(globalThis, 'document');
  }
});

void test('internal response validation under HTTP 400 stays out of user messages and retains diagnostics', async () => {
  const diagnostic =
    "1 validation error for InvitationResponse email Input should be a valid string [type=string_type, input_value=Email('synthetic@example.com'), input_type=Email] For further information visit https://errors.pydantic.dev/2.13/v/string_type";
  const payload = {
    error: {
      grant: 'VALIDATION_ERROR',
      message: diagnostic,
      status: 400,
      details: {},
    },
  };
  const error = await createApiError(
    Response.json(payload, { status: 400 }),
    'Ошибка запроса POST /courses/invitations/example',
  );
  assert.equal(error.status, 400);
  assert.equal(error.isInternalError, true);
  assert.deepEqual(error.payload, payload);
  assert.equal(error.message, error.userMessage);
  assert.doesNotMatch(
    error.userMessage,
    /InvitationResponse|input_value|pydantic|synthetic@/,
  );
  assert.equal(
    getErrorMessage(error, 'Не удалось загрузить приглашения.'),
    'Не удалось загрузить приглашения.',
  );
});

void test('server errors, HTML proxy pages and unknown status fallbacks do not expose implementation details', async () => {
  for (const response of [
    new Response('Traceback (most recent call last): synthetic failure', {
      status: 500,
    }),
    new Response('<html><body>upstream unavailable</body></html>', {
      status: 502,
      headers: { 'Content-Type': 'text/html' },
    }),
    Response.json(
      { detail: 'database pool configuration failed' },
      { status: 503 },
    ),
  ]) {
    const error = await createApiError(
      response,
      'Ошибка запроса GET /internal-resource',
    );
    assert.equal(error.isInternalError, true);
    assert.equal(
      error.userMessage,
      'Сервис не смог обработать запрос. Попробуйте позже.',
    );
  }
  const unknown = await createApiError(
    new Response('', { status: 418 }),
    'Ошибка запроса GET /internal-resource',
  );
  assert.doesNotMatch(unknown.userMessage, /GET|internal-resource/);
  const malformed = await createApiError(
    new Response('{', {
      status: 400,
      headers: { 'Content-Type': 'application/json' },
    }),
    'Failed',
  );
  assert.equal(malformed.userMessage, 'Некорректный запрос.');
  const method = await createApiError(
    Response.json({ detail: 'Method Not Allowed' }, { status: 405 }),
    'Failed',
  );
  assert.equal(method.userMessage, 'Это действие сейчас недоступно.');
});

void test('explicit public messages and readable business errors remain specific', async () => {
  const maintenance = await createApiError(
    Response.json(
      {
        error: {
          public_message:
            'Идёт обслуживание. Попробуйте через несколько минут.',
          message: 'Internal database failure',
        },
      },
      { status: 503 },
    ),
    'Failed',
  );
  assert.equal(
    maintenance.userMessage,
    'Идёт обслуживание. Попробуйте через несколько минут.',
  );
  assert.equal(
    getErrorMessage(maintenance, 'Не удалось загрузить данные.'),
    maintenance.userMessage,
  );
  const duplicate = await createApiError(
    Response.json(
      {
        error: {
          code: 'ALREADY_EXISTS',
          message: 'Пользователь уже состоит в организации.',
        },
      },
      { status: 409 },
    ),
    'Failed',
  );
  assert.equal(
    duplicate.userMessage,
    'Пользователь уже состоит в организации.',
  );
  assert.equal(duplicate.code, 'ALREADY_EXISTS');
  assert.equal(duplicate.isInternalError, false);
});

void test('request validation explains fields without dumping inputs or Python messages', async () => {
  const error = await createApiError(
    Response.json(
      {
        detail: [
          {
            loc: ['body', 'email'],
            msg: 'value is not a valid email address: An email address must have an @-sign.',
            type: 'value_error',
            input: 'synthetic-invalid',
          },
          {
            loc: ['body', 'password'],
            msg: 'String should have at least 8 characters',
            type: 'string_too_short',
            ctx: { min_length: 8 },
            input: 'synthetic-secret',
          },
          {
            loc: ['body', 'full_name'],
            msg: 'Field required',
            type: 'missing',
          },
        ],
      },
      { status: 422 },
    ),
    'Failed',
  );
  assert.deepEqual(error.validationErrors, {
    email: 'Введите корректный email.',
    password: 'Минимальная длина — 8 символов.',
    full_name: 'Обязательное поле.',
  });
  assert.equal(error.isInternalError, false);
  assert.doesNotMatch(
    error.userMessage,
    /synthetic|body\.|String should|Field required/,
  );
  const responseFailure = await createApiError(
    Response.json(
      {
        detail: [
          {
            loc: ['response', 'email'],
            msg: 'Input should be a valid string',
            type: 'string_type',
          },
        ],
      },
      { status: 422 },
    ),
    'Failed',
  );
  assert.equal(responseFailure.isInternalError, true);
  assert.deepEqual(responseFailure.validationErrors, {});
});

void test('network errors explain connection failures while other contextual errors retain their messages', () => {
  assert.equal(
    getErrorMessage(
      new TypeError('Failed to fetch'),
      'Не удалось загрузить данные.',
    ),
    'Не удалось связаться с сервером. Проверьте соединение.',
  );
  assert.equal(
    getErrorMessage(new Error('Файл недоступен.'), 'Failed'),
    'Файл недоступен.',
  );
});

void test('course invitations use resource URLs, role payloads and camelCase list responses', async () => {
  const invitationId = 'invitation-id';
  const createdAt = '2026-11-17T06:00:00Z';
  const expiresAt = '2026-11-24T06:00:00Z';
  setResponder((path, method) => {
    if (path.startsWith('/versions/courses/'))
      return { items: [{ id: 'program' }] };
    if (method === 'GET')
      return {
        items: [
          {
            id: invitationId,
            courseId: C,
            email: 'learner@example.test',
            role: 'student',
            userId: null,
            invitedBy: 'synthetic-user',
            createdAt,
            expiresAt,
          },
        ],
        page: 2,
        size: 1,
        total: 3,
        has_next: true,
      };
    return { id: invitationId };
  });
  for (const role of ['student', 'moderator', 'teacher']) {
    await inviteToCourse({ courseId: C, email: 'learner@example.test', role });
    assert.deepEqual(calls.at(-1), {
      path: `/courses/invitations/${C}`,
      method: 'POST',
      body: { email: 'learner@example.test', role },
    });
  }
  const result = await fetchCourseInvitationsPage(C, { page: 2, size: 1 });
  assert.equal(calls.at(-1)?.path, `/courses/invitations/${C}?page=2&size=1`);
  assert.equal(result.page, 2);
  assert.equal(result.size, 1);
  assert.equal(result.total, 3);
  assert.equal(result.hasNext, true);
  assert.equal(result.items[0].course_id, C);
  assert.equal(result.items[0].user_id, null);
  assert.equal(result.items[0].created_at, createdAt);
  assert.equal(result.items[0].expires_at, expiresAt);
  await revokeCourseInvitation(invitationId);
  assert.equal(
    calls.at(-1)?.path,
    `/courses/invitations/revoke/${invitationId}`,
  );
  assert.equal(calls.at(-1)?.method, 'DELETE');
  await acceptCourseInvitation('synthetic/token');
  assert.equal(
    calls.at(-1)?.path,
    '/courses/invitations/accept/synthetic%2Ftoken',
  );
  assert.equal(calls.at(-1)?.method, 'POST');

  const denied = new Error('Not allowed');
  setResponder(() => {
    throw denied;
  });
  await assert.rejects(
    inviteToCourse({
      courseId: C,
      email: 'learner@example.test',
      role: 'student',
    }),
    (error) => error === denied,
  );
});

void test('generation control confirmation is cancellable and only one cancellation runs at once', async () => {
  let requests = 0;
  const pending: { release?: () => void } = {};
  const view = create(
    createElement(GenerationControl, {
      title: 'Создаём модуль',
      material: 'module',
      state: 'running',
      onCancel: () => {
        requests += 1;
        return new Promise<void>((resolve) => {
          pending.release = resolve;
        });
      },
    }),
  );
  const findButton = (label: string) =>
    view.root
      .findAllByType('button')
      .find((node) =>
        node.children.some(
          (child) => typeof child === 'string' && child.trim() === label,
        ),
      );
  const stop = findButton('Отменить генерацию');
  assert.ok(stop);
  act(stop.props.onClick as () => void);
  assert.ok(
    view.root.findAll((node) =>
      node.children.includes('Генерация модуля будет остановлена.'),
    ).length > 0,
  );
  const continueButton = findButton('Продолжить генерацию');
  assert.ok(continueButton);
  act(continueButton.props.onClick as () => void);
  assert.equal(requests, 0);
  const stopAgain = findButton('Отменить генерацию');
  assert.ok(stopAgain);
  act(stopAgain.props.onClick as () => void);
  const confirm = findButton('Остановить');
  assert.ok(confirm);
  const confirmHandler = confirm.props.onClick as () => Promise<void>;
  const first = confirmHandler();
  const second = confirmHandler();
  assert.equal(requests, 1);
  assert.equal(findButton('Отменить генерацию')?.props.disabled, true);
  pending.release?.();
  await act(async () => {
    await Promise.all([first, second]);
  });
  assert.equal(requests, 1);
  act(() => view.unmount());
});

void test('generation control shows cancellation errors and allows retry', async () => {
  let requests = 0;
  const view = create(
    createElement(GenerationControl, {
      title: 'Создаём урок',
      material: 'lesson',
      state: 'running',
      onCancel: () => {
        requests += 1;
        return requests === 1
          ? Promise.reject(new Error('Ошибка сети'))
          : Promise.resolve();
      },
    }),
  );
  const findButton = (label: string) =>
    view.root
      .findAllByType('button')
      .find((node) =>
        node.children.some(
          (child) => typeof child === 'string' && child.trim() === label,
        ),
      );
  const stop = findButton('Отменить генерацию');
  assert.ok(stop);
  act(stop.props.onClick as () => void);
  const confirm = findButton('Остановить');
  assert.ok(confirm);
  await act(async () => {
    await (confirm.props.onClick as () => Promise<void>)();
  });
  assert.equal(requests, 1);
  assert.ok(
    view.root.findAll((node) => node.children.includes('Ошибка сети')).length >
      0,
  );
  const retry = findButton('Остановить');
  assert.ok(retry);
  await act(async () => {
    await (retry.props.onClick as () => Promise<void>)();
  });
  assert.equal(requests, 2);
  act(() => view.unmount());
});

void test('cancelled generation control starts a new scenario', () => {
  let started = 0;
  const view = create(
    createElement(GenerationControl, {
      title: 'Генерация отменена',
      material: 'course',
      state: 'cancelled',
      onNewScenario: () => {
        started += 1;
      },
    }),
  );
  const next = view.root
    .findAllByType('button')
    .find((node) => node.children.includes('Новый чат'));
  assert.ok(next);
  act(next.props.onClick as () => void);
  assert.equal(started, 1);
  act(() => view.unmount());
});

void test('generation cancellation POST uses the task id, has no body, and parses cancelling/cancelled responses', async () => {
  const taskId = 'task:key-1';
  setResponder((path, method, body) => {
    assert.equal(
      path,
      `/generation-sessions/${encodeURIComponent(taskId)}/cancel`,
    );
    assert.equal(method, 'POST');
    assert.deepEqual(body, {});
    return {
      id: 'session-id',
      createdAt: '2026-12-20T10:00:00Z',
      updatedAt: '2026-12-20T10:01:00Z',
      creatorId: 'creator-id',
      generationKey: taskId,
      status: 'cancelling',
    };
  });
  const cancelling = await cancelGenerationSession(taskId);
  assert.equal(cancelling.generationKey, taskId);
  assert.equal(cancelling.status, 'cancelling');
  assert.deepEqual(calls[0]?.body, {});
  assert.equal(requestBodyProvided[0], false);
  setResponder(() => ({
    id: 'session-id',
    createdAt: '2026-12-20T10:00:00Z',
    updatedAt: '2026-12-20T10:02:00Z',
    creatorId: 'creator-id',
    generationKey: taskId,
    status: 'cancelled',
  }));
  assert.equal((await cancelGenerationSession(taskId)).status, 'cancelled');
});

void test('failed cancellation reconciles the current server state instead of restoring running blindly', async () => {
  const taskId = 'task-cancel-race';
  setResponder((path, method) => {
    if (method === 'POST') throw new ApiError('conflict', { status: 409 });
    assert.equal(path, `/generation-sessions/${encodeURIComponent(taskId)}`);
    return {
      id: 'session-id',
      createdAt: '2026-12-20T10:00:00Z',
      updatedAt: '2026-12-20T10:02:00Z',
      creatorId: 'creator-id',
      generationKey: taskId,
      status: 'cancelled',
    };
  });
  const resolution = await cancelAndResolveGeneration(taskId);
  assert.equal(resolution.session.status, 'cancelled');
  assert.ok(resolution.requestError);
  assert.deepEqual(
    calls.map(({ method }) => method),
    ['POST', 'GET'],
  );
});

void test('completed wins a cancellation race and remains eligible for the normal success flow', async () => {
  const taskId = 'task-completed-race';
  setResponder((path, method) => {
    if (method === 'POST') throw new ApiError('conflict', { status: 409 });
    assert.equal(path, `/generation-sessions/${encodeURIComponent(taskId)}`);
    return {
      id: 'session-id',
      createdAt: '2026-12-20T10:00:00Z',
      updatedAt: '2026-12-20T10:02:00Z',
      creatorId: 'creator-id',
      generationKey: taskId,
      status: 'completed',
    };
  });
  const resolution = await cancelAndResolveGeneration(taskId);
  assert.equal(resolution.session.status, 'completed');
  assert.ok(resolution.requestError);
});

void test('403 cancellation is reported as an access error when status cannot be read', async () => {
  const taskId = 'task-forbidden';
  setResponder((path, method) => {
    assert.equal(
      path,
      method === 'POST'
        ? `/generation-sessions/${encodeURIComponent(taskId)}/cancel`
        : `/generation-sessions/${encodeURIComponent(taskId)}`,
    );
    throw new ApiError('forbidden', { status: 403 });
  });
  await assert.rejects(
    cancelAndResolveGeneration(taskId),
    /У вас нет доступа для отмены этой генерации\./,
  );
  assert.deepEqual(
    calls.map(({ method }) => method),
    ['POST', 'GET'],
  );
});

void test('cancellation errors preserve a confirmed running state for a retry', async () => {
  const taskId = 'task-network-error';
  setResponder((path, method) => {
    if (method === 'POST') throw new Error('network unavailable');
    assert.equal(path, `/generation-sessions/${encodeURIComponent(taskId)}`);
    return {
      id: 'session-id',
      createdAt: '2026-12-20T10:00:00Z',
      updatedAt: '2026-12-20T10:02:00Z',
      creatorId: 'creator-id',
      generationKey: taskId,
      status: 'running',
    };
  });
  const resolution = await cancelAndResolveGeneration(taskId);
  assert.equal(resolution.session.status, 'running');
  assert.equal(resolution.requestError?.message, 'network unavailable');
});

void test('SGK-062 clients use resource routes, relative positions and camelCase responses', async () => {
  setResponder((path, method, body) => {
    if (path === '/versions/courses/' + C)
      return { items: [{ id: 'program' }] };
    if (path.endsWith('/assignment-type/test'))
      return {
        attemptId: 'test-attempt',
        version: {
          content: {
            type: 'test',
            testType: 'multiple_choice',
            questions: [{ text: 'A?', options: ['A', 'B'] }],
          },
        },
      };
    if (path.endsWith('/assignment-type/practice'))
      return { attemptId: L, version: { content: { type: 'practice' } } };
    if (method === 'GET' && path === '/versions/program/basic-info')
      return { id: C, modules: [{ id: M, rank: 'Z', title: 'Module' }] };
    if (method === 'GET' && path === `/modules/${M}`)
      return { id: M, lessons: [{ id: L, rank: 'a', title: 'Lesson' }] };
    if (path.startsWith('/agents/'))
      return {
        chatId: L,
        content: path.includes('editor')
          ? { content_type: 'text', md_content: 'Edited' }
          : 'Answer',
      };
    if (path.startsWith('/generation-sessions/'))
      return { status: 'completed', generationKey: 'course-generation:key' };
    return {
      id: path.startsWith('/modules') ? M : L,
      title: 'Saved',
      learningObjectives: ['Goal'],
      estimatedTimeMinutes: 15,
      contentBlocks: body?.contentBlocks,
    };
  });
  const module = await createModule(C, { title: 'New', order: 1 });
  assert.deepEqual(module.learningObjectives, ['Goal']);
  const creation = calls.find((c) => c.method === 'POST')!;
  assert.equal(creation.path, '/modules/program');
  assert.deepEqual(creation.body.position, { beforeId: M });
  assert.equal('order' in creation.body, false);
  await createLesson({ moduleId: M, title: 'New lesson', order: 1 });
  assert(
    calls.some(
      (c) =>
        c.path === `/lessons/${M}` &&
        c.method === 'POST' &&
        c.body.position?.beforeId === L,
    ),
  );
  await updateLesson(C, L, { title: 'Changed' });
  await updateLessonContentBlocks(L, [
    { content_type: 'text', md_content: 'Theory', ai_generated: false },
  ]);
  assert(
    calls.some(
      (c) =>
        c.path === `/lessons/${L}` &&
        c.method === 'PATCH' &&
        Array.isArray(c.body.contentBlocks),
    ),
  );
  await assignLessonToModule(L, M);
  assert(
    calls.some((c) => c.path === `/lessons/${L}/move` && c.body.moduleId === M),
  );
  const first = await askInterviewerAgent({ versionId: C, content: 'Hello' });
  assert.equal(first.chatId, L);
  assert.equal(calls.at(-1)!.path, `/agents/courses/interviewer/${C}`);
  assert(!('chat_id' in calls.at(-1)!.body));
  await askInterviewerAgent({ versionId: C, chatId: L, content: 'Next' });
  assert.equal(calls.at(-1)!.body.chat_id, L);
  await askModuleInterviewerAgent({ courseId: C, content: 'Module', order: 1 });
  assert.equal(calls.at(-1)!.path, '/agents/modules/interviewer/program');
  assert.deepEqual(calls.at(-1)!.body.position, { beforeId: M });
  await askLessonInterviewerAgent({
    courseId: C,
    moduleId: M,
    content: 'Lesson',
    order: 1,
  });
  assert.equal(calls.at(-1)!.body.position?.beforeId, L);
  const edited = await askEditorAgent({
    courseId: C,
    versionId: M,
    content: 'Edit',
    content_block: { content_type: 'text', md_content: 'Old' },
    images: ['1', '2', '3', '4', '5', '6'],
  });
  assert.equal(calls.at(-1)!.path, `/agents/editor/${M}`);
  assert.equal(typeof calls.at(-1)!.body.content_block, 'string');
  assert.deepEqual(calls.at(-1)!.body.images, ['1', '2', '3', '4', '5']);
  assert.equal(
    (edited.parsedContent as { md_content: string }).md_content,
    'Edited',
  );
  const callsBeforeMissingVersion = calls.length;
  await assert.rejects(askMentorAgent({ courseId: C, content: 'Explain' }));
  await assert.rejects(askEditorAgent({ courseId: C, content: 'Edit' }));
  assert.equal(calls.length, callsBeforeMissingVersion);
  await askMentorAgent({
    courseId: C,
    versionId: M,
    chat_id: '00000000-0000-4000-8000-000000000001',
    role: 'user',
    content: 'Explain',
    content_blocks: [{ content_type: 'mermaid' }],
  });
  assert.equal(calls.at(-1)!.path, `/agents/mentor/${M}`);
  assert.deepEqual(calls.at(-1)!.body, {
    chat_id: '00000000-0000-4000-8000-000000000001',
    role: 'user',
    content: 'Explain',
  });
  const test = await generateLessonTest(L);
  assert.equal(
    calls.at(-1)?.path,
    '/attempts/unit/' + L + '/unit-type/lesson/assignment-type/test',
  );
  await checkLessonTest(test.practiceId, L, test.practice, { 0: 1 });
  assert.deepEqual(calls.at(-1)?.body, {
    type: 'test',
    testType: 'multiple_choice',
    responses: [{ questionIndex: 0, optionIndex: 1 }],
  });
  await generateLessonPractice(L);
  await checkLessonPractice(L, L, new File(['solution'], 'code.py'));
  assert.equal(
    calls.at(-1)?.path,
    '/attempts/' + L + '/unit/' + L + '/unit-type/lesson/submit',
  );
  assert.deepEqual(calls.at(-1)?.body, {
    type: 'practice',
    storedObjectId: 'stored-' + L,
  });
  assert.equal(
    (await getGenerationSession('course-generation:key')).status,
    'completed',
  );
  assert(calls.at(-1)!.path.includes('course-generation%3Akey'));
  const mapped = courseBasicToLearningCourse({
    id: C,
    title: 'Course',
    creatorId: L,
    learningObjectives: ['Goal'],
    modules: [
      { id: M, rank: 'a', title: 'Second' },
      { id: L, rank: 'Z', title: 'First' },
    ],
  });
  assert.equal(mapped.blocks[0].title, 'First');
  assert.equal(mapped.creator_id, L);
  assert.deepEqual(mapped.learningObjectives, ['Goal']);
  assert.equal(
    lessonBasicToLearningLesson({
      id: L,
      estimatedTimeMinutes: 15,
      learningObjectives: ['Goal'],
    }).duration,
    '15 мин.',
  );
  assert(calls.every((c) => !c.path.startsWith('/agent/')));

  setResponder((path) => ({
    attemptId: 'attempt',
    version: {
      id: 'assignment-version',
      content: path.endsWith('/practice')
        ? { type: 'PRACTICE', instructions: 'Submit', tasks: ['Do it'] }
        : {
            type: 'TEST',
            testType: 'MULTIPLE_CHOICE',
            questions: [{ text: 'Question', options: ['A', 'B'] }],
          },
    },
  }));
  const units = [
    { unitType: 'COURSE_VERSION' as const, unitId: 'version' },
    { unitType: 'MODULE' as const, unitId: M },
    { unitType: 'LESSON' as const, unitId: L },
  ];
  for (const unit of units) {
    for (const assignmentType of ['TEST', 'PRACTICE'] as const) {
      await startAssessmentAttempt({
        ...unit,
        courseId: C,
        courseVersionId: 'version',
        assignmentType,
      });
      assert.equal(
        calls.at(-1)?.path,
        `/attempts/unit/${unit.unitId}/unit-type/${unit.unitType === 'COURSE_VERSION' ? 'course_version' : unit.unitType.toLowerCase()}/assignment-type/${assignmentType.toLowerCase()}`,
      );
    }
  }
  const mappedAssignments = courseBasicToLearningCourse({
    id: 'version',
    courseId: C,
    modules: [{ id: M, assignmentTypes: ['TEST', 'PRACTICE'] }],
    assignmentTypes: ['TEST'],
  });
  assert.deepEqual(mappedAssignments.assignmentTypes, ['TEST']);
  assert.deepEqual(mappedAssignments.blocks[0].assignmentTypes, [
    'TEST',
    'PRACTICE',
  ]);
  assert.deepEqual(
    lessonBasicToLearningLesson({ id: L, assignmentTypes: ['PRACTICE'] })
      .assignmentTypes,
    ['PRACTICE'],
  );
});

void test('detailed answers are validated before submission and scoped to the selected unit', async () => {
  setResponder(() => ({}));
  const test = {
    test_type: 'detailed_answer',
    questions: [{ text: 'Explain' }],
  };
  for (const [unitType, route, unitId] of [
    ['COURSE_VERSION', 'course_version', 'version'],
    ['MODULE', 'module', M],
    ['LESSON', 'lesson', L],
  ] as const) {
    const context = {
      courseId: C,
      courseVersionId: 'version',
      unitType,
      unitId,
      assignmentType: 'TEST' as const,
    };
    const before = calls.length;
    for (const answer of ['  ', 'x'.repeat(20001)])
      assert.throws(
        () => submitAssessmentTest('attempt', context, test, { 0: answer }),
        /Ответ должен/,
      );
    assert.equal(calls.length, before);
    const result = await submitAssessmentTest('attempt', context, test, {
      0: '  Answer  ',
    });
    assert.equal(result.status, 'pending');
    assert.deepEqual(calls.at(-1), {
      method: 'POST',
      path: `/attempts/attempt/unit/${unitId}/unit-type/${route}/submit`,
      body: {
        type: 'test',
        testType: 'detailed_answer',
        responses: [{ questionIndex: 0, text: 'Answer' }],
      },
    });
  }
});

void test('teacher manages assignments and versions without creating attempts', async () => {
  setResponder(() => ({}));
  const draft = {
    type: 'practice' as const,
    title: 'Practice',
    description: 'Task',
    content: { type: 'PRACTICE', tasks: ['Solve'] },
    rules: { passingScore: 70 },
  };
  const revision = { ...draft, title: 'Updated practice' };
  await listUnitAssignments('COURSE_VERSION', 'version', 2, 15);
  await createAssignment('MODULE', M, draft);
  await getAssignment(L);
  await createAssignmentVersion(L, revision);
  await getAssignmentVersion(L, 'v2');
  await getAssignmentVersion(L, 'v2', true);
  await updateAssignmentStatus(L, 'publish');
  await updateAssignmentStatus(L, 'archive');
  assert.deepEqual(calls, [
    {
      method: 'GET',
      path: '/assignments/unit/course_version/version?page=2&size=15',
      body: {},
    },
    { method: 'POST', path: `/assignments/unit/module/${M}`, body: draft },
    { method: 'GET', path: `/assignments/${L}`, body: {} },
    { method: 'POST', path: `/assignments/${L}/versions`, body: revision },
    { method: 'GET', path: `/assignments/${L}/versions/v2`, body: {} },
    { method: 'GET', path: `/assignments/${L}/versions/v2/member`, body: {} },
    { method: 'POST', path: `/assignments/${L}/publish`, body: {} },
    { method: 'POST', path: `/assignments/${L}/archive`, body: {} },
  ]);
});

void test('assessment bank deletes only through the draft assignment resource route', async () => {
  setResponder((path, method) => {
    assert.equal(path, '/assignments/' + L);
    assert.equal(method, 'DELETE');
    return {};
  });
  await deleteDraftAssignment(L);
  assert.deepEqual(calls.at(-1), {
    path: '/assignments/' + L,
    method: 'DELETE',
    body: {},
  });
});

void test('parallel numeric UI reorder requests are serialized and persist the intended rank order', async () => {
  let ids = ['a', 'b', 'c'];
  setResponder((path, method, body) => {
    if (path.startsWith('/versions/courses/'))
      return { items: [{ id: 'program' }] };
    if (method === 'GET')
      return {
        id: C,
        modules: ids.map((id, i) => ({
          id,
          rank: String.fromCharCode(65 + i),
        })),
      };
    if (method === 'PATCH' && path.endsWith('/move')) {
      const id = path.split('/')[2];
      ids = ids.filter((value) => value !== id);
      const index = body.position?.beforeId
        ? ids.indexOf(body.position?.beforeId)
        : ids.length;
      ids.splice(index, 0, id);
      return { id, title: id, rank: String.fromCharCode(65 + index) };
    }
    throw new Error(`Unexpected ${method} ${path}`);
  });
  await Promise.all(
    ['c', 'a', 'b'].map((id, i) => updateModule(C, id, { order: i + 1 })),
  );
  assert.deepEqual(ids, ['c', 'a', 'b']);
  assert.equal(calls.filter((c) => c.method === 'PATCH').length, 3);
});

void test('theory sessions use the progress router and PATCH; generation keys retain their prefix', async () => {
  setResponder(() => ({ id: L }));
  await createSession(L);
  await updateSession(L, {
    completed_at: '2026-11-16T00:00:00Z',
    active_time_seconds: 30,
    max_scroll_depth_percent: 90,
  });
  assert.equal(calls[0].path, `/progress/theory-sessions/${L}`);
  assert.equal(calls[1].method, 'PATCH');
  assert.equal(
    extractTaskId({ content: 'task_id=module-generation:1234-abcd' }),
    'module-generation:1234-abcd',
  );
});

void test('a failed move does not block later requests in the course queue', async () => {
  let moves = 0;
  setResponder((path, method) => {
    if (path.startsWith('/versions/courses/'))
      return { items: [{ id: 'program' }] };
    if (method === 'GET')
      return {
        modules: [
          { id: M, rank: 'A' },
          { id: L, rank: 'B' },
        ],
      };
    moves += 1;
    if (moves === 1) throw new Error('Simulated conflict');
    return { id: L, title: 'Saved', rank: 'B' };
  });
  const result = await Promise.allSettled([
    updateModule(C, M, { order: 2 }),
    updateModule(C, L, { order: 1 }),
  ]);
  assert.equal(result[0].status, 'rejected');
  assert.equal(result[1].status, 'fulfilled');
  assert.equal(moves, 2);
});

void test('course, working version and pinned program use independent identifiers and settings', async () => {
  setResponder((path, method) => {
    if (path === '/courses')
      return {
        course: { id: C, creatorId: L },
        version: { id: M, title: 'Draft', status: 'draft' },
      };
    if (path === '/versions/courses/' + C)
      return { items: [{ id: M, status: 'draft' }] };
    if (path === '/courses/' + C + '/learning')
      return {
        id: L,
        courseId: C,
        modules: [{ id: 'pinned', lessons: [{ id: 'unit' }] }],
      };
    if (path === '/versions/' + M + '/basic-info')
      return { id: M, modules: [] };
    if (path === '/versions/' + M + '/publish')
      return { id: M, status: 'published' };
    if (method === 'PATCH') return { id: M };
    return assert.fail(path);
  });
  const course = await createCourse({
    title: 'Draft',
    description: 'Text',
    courseSettings: { visibility: 'unlisted', mentorEnabled: false },
    assignmentSettings: { testsEnabled: false },
  });
  assert.equal(course.id, C);
  assert.equal(course.versionId, M);
  assert.deepEqual(
    calls.map((c) => [c.method, c.path, c.body]),
    [
      [
        'POST',
        '/courses',
        {
          title: 'Draft',
          description: 'Text',
          difficulty: 'beginner',
          tags: [],
        },
      ],
      ['PATCH', '/versions/' + M + '/settings', { mentorEnabled: false }],
      [
        'PATCH',
        '/versions/' + M + '/assignment-settings',
        { testsEnabled: false },
      ],
      ['PATCH', '/courses/' + C + '/settings', { visibility: 'unlisted' }],
    ],
  );
  const pinned = await getStudentProgram(C);
  assert.equal(pinned.id, C);
  assert.equal(pinned.versionId, L);
  assert.equal(pinned.blocks[0].lessons[0].id, 'unit');
  await updateCourse(C, { title: 'Edited' });
  assert.equal(calls.at(-1)?.path, '/versions/' + M);
  assert.equal(calls.at(-1)?.method, 'PATCH');
  await publishCourse(C);
  assert.equal(calls.at(-1)?.path, '/versions/' + M + '/publish');
  assert.equal(calls.at(-1)?.method, 'POST');
  await setCourseInviteOnly(C);
  assert.deepEqual(calls.at(-1)?.body, { enrollmentMode: 'invite_only' });
});
void test('evaluation history follows server pagination and includes teacher reviews beyond page one', async () => {
  const signal = new AbortController().signal;
  setResponder((url) => {
    if (url.endsWith('?page=1&size=50'))
      return {
        items: [
          {
            id: 'ai',
            examinerId: null,
            examinerType: 'ai',
            canEdit: false,
            status: 'completed',
            result: 'passed',
            score: 85,
            feedback: 'ok',
            completedAt: '2026-01-02',
          },
        ],
        meta: { hasNext: true },
      };
    return {
      items: [
        {
          id: 'teacher',
          examinerId: C,
          examinerType: 'teacher',
          canEdit: false,
          status: 'completed',
          result: 'passed',
          score: 90,
          feedback: 'good',
          completedAt: null,
        },
        {
          id: 'my-teacher-review',
          examinerId: M,
          examinerType: 'teacher',
          canEdit: true,
          status: 'completed',
          result: 'needs_revision',
          score: 75,
          feedback: 'revise',
          completedAt: null,
        },
      ],
      meta: { hasNext: false },
    };
  });
  const evaluations = await listAttemptEvaluations(C, L, 'teacher', signal);
  assert.equal(
    calls[0].path,
    '/courses/' + C + '/evaluations/attempt/' + L + '?page=1&size=50',
  );
  assert.deepEqual(
    evaluations.map((evaluation) => evaluation.id),
    ['ai', 'teacher', 'my-teacher-review'],
  );
  assert.equal(calls.length, 2);
  assert.equal(evaluations[0].examinerId, null);
  assert.equal(evaluations[0].canEdit, false);
  assert.equal(evaluations[1].examinerId, C);
  assert.equal(evaluations[1].canEdit, false);
  assert.equal(evaluations[1].completedAt, null);
  assert.equal(evaluations[2].examinerId, M);
  assert.equal(evaluations[2].canEdit, true);
});

void test('teacher evaluation details GET and PUT use evaluation id and preserve response DTO', async () => {
  const evaluation = {
    id: 'eval-id',
    examinerId: M,
    examinerType: 'teacher',
    canEdit: true,
    status: 'completed',
    result: 'passed',
    score: 8,
    feedback: 'Updated',
    completedAt: null,
  };
  setResponder(() => evaluation);
  assert.deepEqual(
    await getEvaluationById(C, 'eval-id', new AbortController().signal),
    evaluation,
  );
  assert.equal(calls[0].path, '/courses/' + C + '/evaluations/eval-id');
  assert.deepEqual(
    await updateEvaluation(C, 'eval-id', { feedback: 'Updated' }),
    evaluation,
  );
  assert.equal(calls[1].path, '/courses/' + C + '/evaluations/eval-id');
  assert.equal(calls[1].method, 'PUT');
  assert.deepEqual(calls[1].body, { feedback: 'Updated' });
});

void test('evaluation GET and PUT surface API errors and allow partial updates only', async () => {
  setResponder(() => {
    throw new ApiError('Denied', { status: 403 });
  });
  await assert.rejects(
    getEvaluationById(C, 'eval-id', new AbortController().signal),
    ApiError,
  );
  await assert.rejects(updateEvaluation(C, 'eval-id', { score: 4 }), ApiError);
  assert.equal(calls[0].path, '/courses/' + C + '/evaluations/eval-id');
  assert.equal(calls[1].method, 'PUT');
  assert.deepEqual(calls[1].body, { score: 4 });
  assert.throws(() => updateEvaluation(C, 'eval-id', {}), /изменённые поля/);
});

void test('teacher evaluation outranks AI even when canEdit is false', async () => {
  const signal = new AbortController().signal;
  setResponder(() => ({
    items: [
      {
        id: 'ai-pass',
        examinerId: null,
        examinerType: 'ai',
        canEdit: false,
        status: 'completed',
        result: 'passed',
        score: 100,
        feedback: 'AI',
        completedAt: '2026-01-02T00:00:00Z',
      },
      {
        id: 'teacher-review',
        examinerId: C,
        examinerType: 'teacher',
        canEdit: false,
        status: 'completed',
        result: 'needs_revision',
        score: 70,
        feedback: 'Teacher',
        completedAt: null,
      },
    ],
  }));
  const result = await getEvaluation(C, L, signal);
  assert.equal(result?.is_passed, false);
  assert.equal(result?.result, 'needs_revision');
});

void test('accepted submission waits for evaluation and uses server outcome rather than a fixed threshold', async () => {
  const signal = new AbortController().signal;
  setResponder(() => ({ items: [] }));
  assert.equal(await getEvaluation(C, L, signal), null);
  assert.equal(
    calls[0].path,
    '/courses/' + C + '/evaluations/my/attempt/' + L + '?page=1&size=50',
  );
  setResponder(() => ({
    items: [
      {
        id: 'processing',
        examinerId: null,
        examinerType: 'ai',
        canEdit: false,
        status: 'processing',
        result: 'failed',
        score: 0,
        feedback: '',
        completedAt: null,
      },
    ],
  }));
  assert.equal(await getEvaluation(C, L, signal), null);
  setResponder(() => ({
    items: [
      {
        id: 'complete',
        examinerId: null,
        examinerType: 'ai',
        canEdit: false,
        status: 'completed',
        score: 4,
        result: 'passed',
        feedback: 'ok',
        completedAt: null,
      },
    ],
  }));
  assert.equal((await getEvaluation(C, L, signal))?.is_passed, true);
  setResponder(() => ({
    items: [
      {
        id: 'ai-review',
        examinerId: null,
        examinerType: 'ai',
        canEdit: false,
        status: 'completed',
        score: 99,
        result: 'passed',
        feedback: 'AI pass',
        completedAt: '2026-01-02T00:00:00Z',
      },
      {
        id: 'teacher-review',
        examinerId: C,
        examinerType: 'teacher',
        canEdit: false,
        status: 'completed',
        score: 95,
        result: 'needs_revision',
        feedback: 'retry',
        completedAt: null,
      },
    ],
  }));
  assert.equal((await getEvaluation(C, L, signal))?.is_passed, false);
});

void test('apiFetch refreshes an expired access token and persists the rotated pair', async () => {
  const previousWindow = Object.getOwnPropertyDescriptor(globalThis, 'window');
  const previousFetch = globalThis.fetch;
  const values = new Map<string, string>();
  const localStorage = {
    get length() {
      return values.size;
    },
    clear: () => values.clear(),
    getItem: (key: string) => values.get(key) ?? null,
    key: (index: number) => [...values.keys()][index] ?? null,
    removeItem: (key: string) => values.delete(key),
    setItem: (key: string, value: string) => values.set(key, value),
  } as Storage;
  Object.defineProperty(globalThis, 'window', {
    configurable: true,
    value: { localStorage },
  });

  const calls: Array<{
    url: string;
    body: string | null;
    authorization: string | null;
  }> = [];
  globalThis.fetch = (input, init) => {
    const url =
      typeof input === 'string'
        ? input
        : input instanceof URL
          ? input.toString()
          : input.url;
    calls.push({
      url,
      body: typeof init?.body === 'string' ? init.body : null,
      authorization: new Headers(init?.headers).get('Authorization'),
    });
    if (url.endsWith('/auth/token/refresh')) {
      return Promise.resolve(
        Response.json({
          access_token: 'fresh-access-token',
          refresh_token: 'rotated-refresh-token',
          expires_at: Math.floor(Date.now() / 1000) + 3600,
        }),
      );
    }
    return Promise.resolve(Response.json({ ok: true }));
  };

  try {
    saveStoredSession({
      accessToken: 'expired-access-token',
      refreshToken: 'refresh-token',
      expiresAt: Math.floor(Date.now() / 1000) - 1,
    });
    const response = await apiFetch('/protected-resource');

    assert.equal(response.status, 200);
    assert.equal(calls.length, 2);
    assert.equal(calls[0].url, '/api/v1/auth/token/refresh');
    assert.equal(JSON.parse(calls[0].body || 'null'), 'refresh-token');
    assert.equal(calls[1].authorization, 'Bearer fresh-access-token');
    const refreshed = readStoredSession();
    assert.equal(refreshed.accessToken, 'fresh-access-token');
    assert.equal(refreshed.refreshToken, 'rotated-refresh-token');
    assert.ok(
      refreshed.expiresAt &&
        refreshed.expiresAt > Math.floor(Date.now() / 1000),
    );
  } finally {
    saveStoredSession(null);
    globalThis.fetch = previousFetch;
    if (previousWindow) {
      Object.defineProperty(globalThis, 'window', previousWindow);
    } else {
      Reflect.deleteProperty(globalThis, 'window');
    }
  }
});
