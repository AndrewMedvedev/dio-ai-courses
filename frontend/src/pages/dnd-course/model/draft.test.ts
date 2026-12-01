/// <reference types="node" />
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createElement, Fragment } from 'react';
import { act, create } from 'react-test-renderer';
import { indexedDB } from 'fake-indexeddb';
import { getPersistenceScope, useSessionStore } from '@/entities/session';
import {
  readStoredSession,
  saveStoredSession,
  tokenStorage,
} from '@/shared/api';
import { writeStoredFiles } from '@/shared/lib/storage';
import {
  loadDraft,
  saveDraft,
  clearDraft,
  pickDraft,
  EMPTY_DRAFT,
} from './draft';
import { beginDndTutorial, useDndCourseStore, hasFile } from './store';
import { DRAFT_KEY } from '../config/constants';
import {
  normalizeCourse,
  normalizeLesson,
  normalizeModule,
} from '../lib/helpers';
import { CourseReadyNotice } from '../ui/Extras';
import {
  lessonInsertion,
  moveInList,
  pairCards,
  serverLessonIds,
} from '../lib/assembly';
import { openAssembly, requestLessonTransfer } from '../ui/assembly-actions';
import type { DndMaterial } from './types';

const values = new Map<string, string>();
Object.assign(globalThis, {
  indexedDB,
  window: Object.assign(new EventTarget(), {
    localStorage: {
      getItem: (key: string) => values.get(key) ?? null,
      setItem: (key: string, value: string) => values.set(key, value),
      removeItem: (key: string) => values.delete(key),
    },
    setTimeout,
    clearTimeout,
    location: new URL('http://localhost/'),
  }),
});
globalThis.fetch = () =>
  Promise.reject(new Error('Real network is blocked in state tests'));
const tick = () => new Promise<void>((resolve) => setTimeout(resolve, 20));

void test('D&D draft keeps forms and viewport, and does not cross account boundaries', () => {
  const draft = {
    ...EMPTY_DRAFT,
    courseForm: { ...EMPTY_DRAFT.courseForm, title: 'Local course' },
    viewport: { x: 10, y: 20, zoom: 1.5 },
  };
  assert.equal(saveDraft(draft, 'owner-a'), true);
  assert.equal(loadDraft('owner-a').draft.courseForm.title, 'Local course');
  assert.deepEqual(loadDraft('owner-a').draft.viewport, draft.viewport);
  assert.equal(loadDraft('owner-b').draft.courseForm.title, '');
  clearDraft({ scope: 'owner-b' });
  assert.equal(loadDraft('owner-a').draft.courseForm.title, 'Local course');
});

void test('D&D recovers an interrupted upload as an explicit error, retaining its content', () => {
  values.set(
    `${DRAFT_KEY}:interrupted`,
    JSON.stringify({
      ...EMPTY_DRAFT,
      materials: [
        {
          id: 'upload-1',
          fileName: 'notes.txt',
          status: 'uploading',
          markdown: '',
        },
        {
          id: 'upload-2',
          fileName: 'ready.txt',
          status: 'uploading',
          markdown: 'Saved text',
        },
      ],
    }),
  );
  const { materials } = loadDraft('interrupted').draft;
  assert.equal(materials[0].status, 'error');
  assert.equal(materials[0].interrupted, true);
  assert.equal(materials[1].status, 'ready');
  assert.equal(materials[1].markdown, 'Saved text');
});

void test('D&D ignores malformed JSON without clearing another draft', () => {
  values.set(`${DRAFT_KEY}:broken`, '{');
  assert.equal(loadDraft('broken').draft.materials.length, 0);
  assert.equal(loadDraft('owner-a').draft.courseForm.title, 'Local course');
});

void test('D&D file registry restores from IndexedDB when switching back to an account', async () => {
  useSessionStore.setState({ user: { id: 'dnd-a' }, organizationId: 'org' });
  const scope = getPersistenceScope();
  values.set(
    `${DRAFT_KEY}:${scope}`,
    JSON.stringify({
      ...EMPTY_DRAFT,
      materials: [
        {
          id: 'material-a',
          fileName: 'saved.txt',
          status: 'error',
          markdown: '',
        },
      ],
    }),
  );
  await writeStoredFiles(`dnd-files:${scope}`, [
    {
      id: 'material-a',
      data: new Blob(['saved content']),
      name: 'saved.txt',
      lastModified: 1,
    },
  ]);
  useDndCourseStore.getState().hydrate();
  await tick();
  assert.equal(useDndCourseStore.getState().hydrated, true);
  assert.equal(hasFile('material-a'), true);
  useSessionStore.setState({ user: { id: 'dnd-b' } });
  useDndCourseStore.getState().hydrate();
  await tick();
  assert.equal(useDndCourseStore.getState().materials.length, 0);
  assert.equal(hasFile('material-a'), false);
  useSessionStore.setState({ user: { id: 'dnd-a' } });
  useDndCourseStore.getState().hydrate();
  await tick();
  assert.equal(hasFile('material-a'), true);
});

void test('D&D tutorial restores the draft and never persists its example course', async () => {
  useSessionStore.setState({
    user: { id: 'tutorial-owner' },
    organizationId: 'org',
  });
  const scope = getPersistenceScope();
  saveDraft(
    {
      ...EMPTY_DRAFT,
      courseForm: { ...EMPTY_DRAFT.courseForm, title: 'Keep my draft' },
    },
    scope,
  );
  useDndCourseStore.getState().hydrate();
  await tick();
  const snapshot = useDndCourseStore.getState();
  snapshot.persistNow();
  const saved = values.get(`${DRAFT_KEY}:${scope}`);
  const finish = beginDndTutorial();
  try {
    assert.equal(useDndCourseStore.getState().course?.id, 'tutorial-course');
    useDndCourseStore.getState().openInspector('course', 'main');
    useDndCourseStore.getState().persistNow();
    assert.equal(values.get(`${DRAFT_KEY}:${scope}`), saved);
  } finally {
    finish();
  }
  assert.deepEqual(
    pickDraft(useDndCourseStore.getState()),
    pickDraft(snapshot),
  );
  assert.equal(values.get(`${DRAFT_KEY}:${scope}`), saved);
});

void test('D&D tutorial cannot restore another account draft after a scope change', async () => {
  useSessionStore.setState({ user: { id: 'tutorial-account-a' } });
  useDndCourseStore.getState().hydrate();
  await tick();
  const finish = beginDndTutorial();
  useSessionStore.setState({ user: { id: 'tutorial-account-b' } });
  useDndCourseStore.getState().hydrate();
  await tick();
  finish();
  assert.equal(useDndCourseStore.getState().course, null);
  assert.equal(useDndCourseStore.getState().courseForm.title, '');
});

void test('D&D reaching 100% shows one text notice and renders no celebration', () => {
  const previous = useDndCourseStore.getState();
  const lesson = normalizeLesson({ id: 'lesson' });
  const module = normalizeModule({ id: 'module' });
  const messages: string[] = [];
  useDndCourseStore.setState({
    course: normalizeCourse({ id: 'course' }),
    modules: [module],
    lessons: [lesson],
    celebrated: false,
    toast: (_, message) => messages.push(message),
  });
  const view = create(createElement(Fragment));
  try {
    act(() => view.update(createElement(CourseReadyNotice)));
    assert.deepEqual(messages, []);
    act(() => {
      useDndCourseStore.setState({
        modules: [{ ...module, lessonIds: [lesson.id] }],
      });
    });
    assert.deepEqual(messages, [
      'Структура курса собрана — можно проверить и завершить.',
    ]);
    assert.equal(view.toJSON(), null);
  } finally {
    act(() => view.unmount());
    useDndCourseStore.setState(previous, true);
  }
});

void test('pairing preserves target-first order and rejects dropping a card on itself', () => {
  assert.deepEqual(pairCards('target', 'source'), ['target', 'source']);
  assert.deepEqual(pairCards('same', 'same'), []);
  assert.deepEqual(moveInList(['target', 'source', 'extra'], 0, 2), [
    'source',
    'extra',
    'target',
  ]);
});

void test('drop insertion accounts for the source position within the same module', () => {
  const ids = ['a', 'b', 'c'];
  assert.deepEqual(lessonInsertion(ids, 'a', 2), { index: 1, changed: true });
  assert.deepEqual(lessonInsertion(ids, 'b', 2), { index: 1, changed: false });
  assert.deepEqual(lessonInsertion(ids, 'b', 3), { index: 2, changed: true });
  assert.deepEqual(lessonInsertion(ids, 'draft', 3), {
    index: 3,
    changed: true,
  });
  assert.deepEqual(lessonInsertion(ids, 'draft', 0), {
    index: 0,
    changed: true,
  });
});

void test('lesson and module assembly stage the two cards without consuming them on cancel', async () => {
  const previous = useDndCourseStore.getState();
  const materials: DndMaterial[] = ['a', 'b'].map((id, idx) => ({
    id,
    fileName: id + '.txt',
    size: 12,
    number: idx + 1,
    status: 'ready',
    markdown: 'Document ' + id,
    proposal: null,
    error: '',
    lessonId: null,
  }));
  const lessons = [
    normalizeLesson({ id: 'existing-draft', title: 'Черновик', isLocal: true }),
    normalizeLesson({
      id: 'assigned',
      title: 'Уже в модуле',
      moduleId: 'target-module',
    }),
  ];
  try {
    useDndCourseStore.setState({
      ...EMPTY_DRAFT,
      course: {
        id: 'assembly-test-course',
        title: 'Тестовый курс',
        description: '',
        tags: [],
        difficulty: 'beginner',
      },
      materials,
      lessons,
      modules: [
        normalizeModule({
          id: 'target-module',
          title: 'Целевой модуль',
          lessonIds: ['assigned'],
        }),
      ],
      pending: {},
      materialPicker: null,
      moduleDialog: null,
      hydrated: false,
    });
    const state = useDndCourseStore.getState;
    openAssembly({ kind: 'material', id: 'a' }, { kind: 'material', id: 'b' });
    assert.deepEqual(state().materialPicker?.selected, ['b', 'a']);
    state().closeMaterialPicker();
    assert.deepEqual(
      state().materials.map((item) => item.lessonId),
      [null, null],
    );

    const id = await state().createLessonFromMaterials(['b', 'a'], {
      title: 'Собранный урок',
      description: 'Порядок состава',
    });
    assert.ok(id);
    const lesson = state().lessons.find((item) => item.id === id);
    assert.equal(lesson?.title, 'Собранный урок');
    assert.equal(lesson?.description, 'Порядок состава');
    assert.deepEqual(lesson?.materialIds, ['b', 'a']);
    assert.deepEqual(
      lesson?.contentBlocks.map((item) => item.md_content),
      ['Document b', 'Document a'],
    );

    openAssembly({ kind: 'lesson', id }, { kind: 'lesson', id: 'assigned' });
    assert.equal(state().moduleDialog, null);
    openAssembly(
      { kind: 'lesson', id },
      { kind: 'lesson', id: 'existing-draft' },
    );
    assert.deepEqual(state().moduleDialog?.lessonIds, ['existing-draft', id]);
    state().closeModuleDialog();
    assert.deepEqual(state().modules[0].lessonIds, ['assigned']);
    assert.equal(
      state().lessons.find((item) => item.id === id)?.moduleId,
      null,
    );

    requestLessonTransfer(id, 'target-module', 1);
    assert.deepEqual(state().confirm?.details, [
      { label: 'Откуда', value: 'Уроки без модуля' },
      { label: 'Куда', value: 'Целевой модуль · позиция 2' },
    ]);
    state().confirm?.onCancel?.();
    state().closeConfirm();
    assert.deepEqual(state().modules[0].lessonIds, ['assigned']);
  } finally {
    useDndCourseStore.setState(previous, true);
  }
});

void test('a parked saved lesson round-trips through the draft with its server parent and data intact', () => {
  const before = useDndCourseStore.getState();
  const scope = 'parking-test';
  const module = normalizeModule({
    id: 'm',
    title: 'Source',
    lessonIds: ['saved'],
  });
  const lesson = normalizeLesson({
    id: 'saved',
    title: 'Saved',
    moduleId: 'm',
    contentBlocks: [{ content_type: 'text', md_content: 'Keep me' }],
  });
  try {
    useDndCourseStore.setState({
      ...EMPTY_DRAFT,
      hydrated: false,
      course: {
        id: 'c',
        title: 'Course',
        description: '',
        tags: [],
        difficulty: 'beginner',
      },
      modules: [module],
      lessons: [lesson],
      pending: {},
    });
    assert.equal(useDndCourseStore.getState().parkLesson('saved'), true);
    assert.equal(saveDraft(useDndCourseStore.getState(), scope), true);
    const { draft } = loadDraft(scope);
    assert.deepEqual(draft.modules[0].lessonIds, []);
    assert.deepEqual(draft.lessons, [lesson]);
    assert.deepEqual(serverLessonIds(draft.modules[0], draft.lessons), [
      'saved',
    ]);
    assert.equal(useDndCourseStore.getState().parkLesson('saved'), false);
  } finally {
    clearDraft({ scope, includeLegacy: false });
    useDndCourseStore.setState(before, true);
  }
});

void test('reassigning a parked lesson keeps its ID and uses the existing move API even to the same module', async () => {
  const before = useDndCourseStore.getState();
  const fetchBefore = globalThis.fetch;
  const sessionBefore = readStoredSession();
  tokenStorage.setTokens('synthetic-test-token', null, Date.now() + 3600000);
  const calls: string[] = [];
  let shouldFail = true;
  globalThis.fetch = (input, init) => {
    const path =
      typeof input === 'string'
        ? input
        : input instanceof URL
          ? input.href
          : input.url;
    calls.push((init?.method ?? 'GET') + ' ' + path);
    if (shouldFail && init?.method === 'PATCH')
      return Promise.resolve(
        Response.json({ detail: 'Move failed' }, { status: 500 }),
      );
    return Promise.resolve(
      Response.json(
        path.endsWith('/move')
          ? { id: 'saved' }
          : { id: 'm', lessons: [{ id: 'saved' }] },
      ),
    );
  };
  try {
    useDndCourseStore.setState({
      ...EMPTY_DRAFT,
      hydrated: false,
      course: {
        id: 'c',
        title: 'Course',
        description: '',
        tags: [],
        difficulty: 'beginner',
      },
      modules: [normalizeModule({ id: 'm', title: 'Source', lessonIds: [] })],
      lessons: [
        normalizeLesson({ id: 'saved', title: 'Saved', moduleId: 'm' }),
      ],
      pending: {},
    });
    const state = useDndCourseStore.getState;
    assert.equal(await state().moveLessonToModule('saved', 'm'), false);
    assert.deepEqual(state().modules[0].lessonIds, []);
    assert.equal(state().lessons[0].moduleId, 'm');
    shouldFail = false;
    assert.equal(await state().moveLessonToModule('saved', 'm'), true);
    assert.deepEqual(state().modules[0].lessonIds, ['saved']);
    assert.ok(
      calls.some(
        (call) =>
          call.startsWith('PATCH ') && call.endsWith('/lessons/saved/move'),
      ),
    );
    assert.ok(
      calls.every(
        (call) => !call.startsWith('POST ') && !call.startsWith('DELETE '),
      ),
    );
  } finally {
    globalThis.fetch = fetchBefore;
    saveStoredSession(sessionBefore);
    useDndCourseStore.setState(before, true);
  }
});
