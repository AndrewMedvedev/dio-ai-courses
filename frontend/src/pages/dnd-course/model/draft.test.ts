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
import {
  openAssembly,
  openLessonAssembly,
  requestLessonParking,
  requestLessonTransfer,
  requestMaterialAttach,
} from '../ui/assembly-actions';
import type { DndMaterial } from './types';
import { buildGraph, structureSignature } from '../lib/graph';
import { lessonOffsetInModule, moduleHeight } from '../lib/layout';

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
    inspector: { open: true, tab: 'main' },
    viewport: { x: 10, y: 20, zoom: 1.5 },
  };
  assert.equal(saveDraft(draft, 'owner-a'), true);
  assert.equal(loadDraft('owner-a').draft.courseForm.title, 'Local course');
  assert.deepEqual(loadDraft('owner-a').draft.viewport, draft.viewport);
  assert.equal(loadDraft('owner-a').draft.inspector.open, false);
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

void test('D&D opens drafts saved in list mode on the canvas', () => {
  const scope = 'former-list-mode';
  values.set(
    `${DRAFT_KEY}:${scope}`,
    JSON.stringify({
      course: { id: 'list-course', title: 'Курс из черновика' },
      viewMode: 'list',
      positions: { 'module:m': { x: 25, y: 30 } },
    }),
  );
  const { draft } = loadDraft(scope);
  assert.equal(draft.course?.title, 'Курс из черновика');
  assert.deepEqual(draft.positions, { 'module:m': { x: 25, y: 30 } });
  assert.equal(Object.hasOwn(draft, 'viewMode'), false);
});

void test('D&D lays out every lesson inside its module on the canvas', () => {
  const lessonIds = ['first', 'second', 'third', 'fourth'];
  const graph = buildGraph({
    ...EMPTY_DRAFT,
    modules: [normalizeModule({ id: 'm', title: 'Модуль', lessonIds })],
    positions: { 'module:m': { x: 25, y: 30 } },
  });

  assert.equal(graph[0].height, moduleHeight(lessonIds.length));
  assert.deepEqual(graph[0].position, { x: 25, y: 30 });
  assert.deepEqual(
    graph
      .slice(1)
      .map(({ id, parentId, position }) => ({ id, parentId, position })),
    lessonIds.map((id, index) => ({
      id: 'lesson:' + id,
      parentId: 'module:m',
      position: lessonOffsetInModule(index),
    })),
  );
});

void test('D&D shows free lessons and unused materials as standalone cards', () => {
  const state = {
    ...EMPTY_DRAFT,
    course: normalizeCourse({ id: 'course-id', title: 'Курс' }),
    modules: [normalizeModule({ id: 'm', lessonIds: ['inside'] })],
    lessons: ['inside', 'loose'].map((id) =>
      normalizeLesson({ id, moduleId: 'm' }),
    ),
    materials: [
      { id: 'used', lessonId: 'inside' } as DndMaterial,
      { id: 'uploading', status: 'uploading' } as DndMaterial,
    ],
    positions: { 'lesson:loose': { x: 800, y: 230 } },
  };
  const graph = buildGraph(state);
  assert.deepEqual(
    graph.map(({ id, type, parentId }) => [id, type, parentId]),
    [
      ['course', 'course', undefined],
      ['module:m', 'module', undefined],
      ['lesson:inside', 'lesson', 'module:m'],
      ['lesson:loose', 'lesson', undefined],
      ['material:uploading', 'material', undefined],
    ],
  );
  assert.deepEqual(graph.find(({ id }) => id === 'lesson:loose')?.position, {
    x: 800,
    y: 230,
  });
  const released = {
    ...state,
    materials: state.materials.map((material) => ({
      ...material,
      lessonId: null,
    })),
  };
  assert.notEqual(structureSignature(state), structureSignature(released));
  assert.ok(buildGraph(released).some(({ id }) => id === 'material:used'));
});

void test('D&D switches between settings and composition panels without removing form drafts', () => {
  const before = useDndCourseStore.getState();
  const course = normalizeCourse({ id: 'panel-course', title: 'Курс' });
  const lesson = normalizeLesson({
    id: 'panel-lesson',
    title: 'Урок',
    isLocal: true,
  });
  try {
    useDndCourseStore.setState({
      ...EMPTY_DRAFT,
      course,
      lessons: [lesson],
      paletteOpen: true,
      materialPicker: null,
      confirm: null,
      pending: {},
    });
    const state = useDndCourseStore.getState;
    state().openInspector('lesson:panel-lesson', 'main');
    assert.equal(state().paletteOpen, false);
    state().updateForm('lesson:panel-lesson', 'lesson', lesson, {
      title: 'Правка',
    });
    state().openMaterialPicker([]);
    assert.equal(state().inspector.open, false);
    assert.equal(state().forms['lesson:panel-lesson']?.title, 'Правка');
    state().closeMaterialPicker();
    state().openInspector('lesson:panel-lesson', 'content');
    state().openModuleDialog([lesson.id]);
    assert.equal(state().inspector.open, false);
    assert.deepEqual(state().moduleDialog?.lessonIds, [lesson.id]);
    assert.equal(state().forms['lesson:panel-lesson']?.title, 'Правка');
  } finally {
    useDndCourseStore.setState(before, true);
  }
});

void test('D&D adapts saved module spacing once for larger canvas cards', () => {
  const scope = 'larger-card-layout';
  const key = `${DRAFT_KEY}:${scope}`;
  values.set(
    key,
    JSON.stringify({
      ...EMPTY_DRAFT,
      version: 2,
      positions: {
        'module:first': { x: 0, y: 0 },
        'module:second': { x: 400, y: 140 },
        'lesson:free': { x: 16, y: 24 },
      },
    }),
  );
  try {
    const { draft } = loadDraft(scope);
    assert.deepEqual(draft.positions, {
      'module:first': { x: 0, y: 0 },
      'module:second': { x: 470, y: 168 },
      'lesson:free': { x: 16, y: 24 },
    });
    assert.equal(saveDraft(draft, scope), true);
    assert.deepEqual(loadDraft(scope).draft.positions, draft.positions);
  } finally {
    clearDraft({ scope, includeLegacy: false });
  }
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
    const example = useDndCourseStore.getState();
    assert.equal(example.course?.id, 'tutorial-course');
    assert.equal(example.modules.length, 2);
    const materialIds = example.materials.map(({ id }) => id);
    openLessonAssembly(materialIds);
    assert.equal(
      useDndCourseStore.getState().materialPicker?.selected?.length,
      2,
    );
    example.closeMaterialPicker();
    const freeIds = example.lessons
      .filter((lesson) => !lesson.moduleId)
      .map(({ id }) => id);
    example.openModuleDialog(freeIds);
    assert.equal(
      useDndCourseStore.getState().moduleDialog?.lessonIds.length,
      2,
    );
    example.closeModuleDialog();
    const lesson = example.lessons.find((item) => item.moduleId);
    assert.ok(lesson?.contentBlocks.length && lesson.id);
    requestLessonParking(lesson.id);
    assert.equal(useDndCourseStore.getState().confirm?.tone, 'accent');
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

void test('D&D confirms appending a free material to a saved lesson and retains it on failure', async () => {
  const before = useDndCourseStore.getState();
  const fetchBefore = globalThis.fetch;
  const sessionBefore = readStoredSession();
  const state = useDndCourseStore.getState;
  const original = { content_type: 'text', md_content: 'Original' };
  const requests: { contentBlocks: { md_content: string }[] }[] = [];
  let shouldFail = true;
  tokenStorage.setTokens('synthetic-test-token', null, Date.now() + 3600000);
  globalThis.fetch = (input, init) => {
    assert.ok(typeof input === 'string');
    assert.match(input, /\/lessons\/saved$/);
    assert.equal(init?.method, 'PATCH');
    assert.ok(typeof init?.body === 'string');
    requests.push(JSON.parse(init.body) as (typeof requests)[number]);
    return Promise.resolve(
      shouldFail
        ? Response.json({ detail: 'Save failed' }, { status: 500 })
        : Response.json({ id: 'saved' }),
    );
  };
  try {
    useDndCourseStore.setState({
      ...EMPTY_DRAFT,
      hydrated: false,
      confirm: null,
      pending: {},
      course: normalizeCourse({ id: 'c', title: 'Course' }),
      modules: [
        normalizeModule({ id: 'm', title: 'Module', lessonIds: ['saved'] }),
      ],
      lessons: [
        normalizeLesson({
          id: 'saved',
          title: 'Saved',
          moduleId: 'm',
          contentBlocks: [original],
        }),
      ],
      materials: [
        {
          id: 'notes',
          fileName: 'notes.md',
          size: 15,
          number: 1,
          status: 'ready',
          markdown: 'Appended content',
          proposal: null,
          error: '',
          lessonId: null,
        },
      ],
    });
    requestMaterialAttach('notes', 'saved');
    const confirmation = state().confirm;
    assert.ok(confirmation?.onConfirm);
    assert.equal(requests.length, 0);
    await confirmation.onConfirm();
    assert.equal(state().materials[0].lessonId, null);
    assert.deepEqual(state().lessons[0].contentBlocks, [original]);

    shouldFail = false;
    await confirmation.onConfirm();
    assert.deepEqual(
      requests[1].contentBlocks.map((block) => block.md_content),
      ['Original', 'Appended content'],
    );
    assert.deepEqual(state().lessons[0].materialIds, ['notes']);
    assert.equal(state().materials[0].lessonId, 'saved');
    assert.ok(
      !buildGraph(state()).some((node) => node.id === 'material:notes'),
    );
    assert.equal(await state().addMaterialsToLesson('saved', ['notes']), false);
    assert.equal(requests.length, 2);
  } finally {
    globalThis.fetch = fetchBefore;
    saveStoredSession(sessionBefore);
    useDndCourseStore.setState(before, true);
  }
});

void test('files uploaded to a lesson stay off the canvas and append in selection order', async () => {
  const before = useDndCourseStore.getState();
  const fetchBefore = globalThis.fetch;
  const sessionBefore = readStoredSession();
  const state = useDndCourseStore.getState;
  const scope = 'direct-lesson-upload';
  const original = { content_type: 'text', md_content: 'Исходный текст' };
  const savedContent: unknown[] = [];
  let failSecond = true;
  tokenStorage.setTokens('synthetic-test-token', null, Date.now() + 3600000);
  globalThis.fetch = (input, init) => {
    assert.ok(typeof input === 'string');
    if (input.endsWith('/documents/to/markdown')) {
      assert.ok(init?.body instanceof FormData);
      const file = init.body.get('file');
      assert.ok(file instanceof File);
      if (file.name === 'second.txt' && failSecond)
        return Promise.resolve(
          Response.json({ detail: 'Ошибка загрузки' }, { status: 500 }),
        );
      return Promise.resolve(new Response(file.name));
    }
    assert.match(input, /\/lessons\/target$/);
    assert.ok(typeof init?.body === 'string');
    savedContent.push(JSON.parse(init.body));
    return Promise.resolve(Response.json({ id: 'target' }));
  };
  try {
    useDndCourseStore.setState({
      ...EMPTY_DRAFT,
      hydrated: false,
      pending: {},
      course: normalizeCourse({ id: 'course', title: 'Курс' }),
      modules: [normalizeModule({ id: 'm', lessonIds: ['target'] })],
      lessons: [
        normalizeLesson({
          id: 'target',
          moduleId: 'm',
          contentBlocks: [original],
        }),
      ],
    });
    const [first, second] = state().addFiles(
      [new File(['a'], 'first.txt'), new File(['b'], 'second.txt')],
      { attachToLessonId: 'target' },
    );
    assert.ok(first && second);
    assert.ok(buildGraph(state()).every((node) => node.type !== 'material'));
    for (let i = 0; i < 15 && state().materials[1]?.status !== 'error'; i++)
      await tick();
    assert.equal(state().materials[0]?.lessonId, 'target');
    assert.equal(state().materials[1]?.status, 'error');
    assert.equal(state().materials[1]?.attachToLessonId, 'target');
    assert.equal(saveDraft(state(), scope), true);
    assert.equal(
      loadDraft(scope).draft.materials[1]?.attachToLessonId,
      'target',
    );

    failSecond = false;
    assert.equal(state().retryMaterial(second), true);
    for (let i = 0; i < 15 && state().materials[1]?.lessonId !== 'target'; i++)
      await tick();
    assert.equal(state().materials[1]?.lessonId, 'target');
    assert.deepEqual(state().lessons[0]?.materialIds, [first, second]);
    assert.deepEqual(
      state().lessons[0]?.contentBlocks.map((block) => block.md_content),
      ['Исходный текст', 'first.txt', 'second.txt'],
    );
    assert.equal(savedContent.length, 2);
  } finally {
    globalThis.fetch = fetchBefore;
    saveStoredSession(sessionBefore);
    clearDraft({ scope, includeLegacy: false });
    useDndCourseStore.setState(before, true);
  }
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

void test('lesson and module assembly stage the two cards without consuming them on cancel', () => {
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

    const id = state().createLesson({
      materialIds: ['b', 'a'],
      title: 'Собранный урок',
      description: 'Порядок состава',
    });
    assert.ok(id);
    assert.equal(state().inspector.open, false);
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
      { label: 'Откуда', value: 'Полотно · урок без модуля' },
      { label: 'Куда', value: 'Целевой модуль · позиция 2' },
    ]);
    state().confirm?.onCancel?.();
    state().closeConfirm();
    assert.deepEqual(state().modules[0].lessonIds, ['assigned']);
  } finally {
    useDndCourseStore.setState(previous, true);
  }
});

void test('D&D opens a lesson without materials for editing and keeps its written content in the draft', () => {
  const before = useDndCourseStore.getState();
  const state = useDndCourseStore.getState;
  const scope = 'manual-lesson';
  try {
    useDndCourseStore.setState({
      ...EMPTY_DRAFT,
      course: normalizeCourse({ id: 'manual-course', title: 'Курс' }),
      materialPicker: null,
      confirm: null,
      hydrated: false,
    });
    openLessonAssembly();
    assert.equal(state().materialPicker?.selected, null);
    const id = state().createLesson({ title: 'Урок с нуля' });
    assert.ok(id);
    assert.equal(state().materialPicker, null);
    assert.equal(state().activeNodeId, `lesson:${id}`);
    assert.deepEqual(state().inspector, { open: true, tab: 'content' });
    assert.deepEqual(state().lessons[0]?.materialIds, []);
    assert.deepEqual(state().lessons[0]?.contentBlocks, []);
    assert.equal(state().lessons[0]?.moduleId, null);
    assert.ok(buildGraph(state()).some((node) => node.id === `lesson:${id}`));

    const blocks = [{ content_type: 'text', md_content: 'Текст автора' }];
    state().setLessonContent(id, blocks);
    assert.equal(saveDraft(state(), scope), true);
    assert.deepEqual(loadDraft(scope).draft.lessons[0]?.contentBlocks, blocks);
    assert.equal(state().createLesson({ materialIds: [] }), null);
  } finally {
    clearDraft({ scope, includeLegacy: false });
    useDndCourseStore.setState(before, true);
  }
});

void test('D&D saves a module without a description and retains its lesson material', async () => {
  const before = useDndCourseStore.getState();
  const fetchBefore = globalThis.fetch;
  const sessionBefore = readStoredSession();
  const calls: string[] = [];
  let moduleDescription: unknown;
  tokenStorage.setTokens('synthetic-test-token', null, Date.now() + 3600000);
  globalThis.fetch = (input, init) => {
    const url = input instanceof Request ? input.url : String(input);
    const path = new URL(url, 'http://localhost').pathname;
    const method = init?.method ?? 'GET';
    calls.push(method + ' ' + path);
    if (path.endsWith('/versions/courses/single-module-course'))
      return Promise.resolve(
        Response.json({ items: [{ id: 'single-module-version' }] }),
      );
    if (method === 'POST' && path.endsWith('/modules/single-module-version')) {
      assert.ok(typeof init?.body === 'string');
      const payload: unknown = JSON.parse(init.body);
      assert.ok(
        payload && typeof payload === 'object' && 'description' in payload,
      );
      moduleDescription = payload.description;
      return Promise.resolve(Response.json({ id: 'new-module' }));
    }
    if (method === 'POST' && path.endsWith('/lessons/new-module'))
      return Promise.resolve(Response.json({ id: 'new-lesson' }));
    if (method === 'PATCH' && path.includes('/lessons/new-lesson'))
      return Promise.resolve(Response.json({ id: 'new-lesson' }));
    return Promise.resolve(Response.json({ modules: [], lessons: [] }));
  };
  try {
    useDndCourseStore.setState({
      ...EMPTY_DRAFT,
      hydrated: false,
      course: normalizeCourse({ id: 'single-module-course', title: 'Курс' }),
      lessons: [
        normalizeLesson({
          id: 'solo-lesson',
          title: 'Единственный урок',
          isLocal: true,
          materialIds: ['source-file'],
          contentBlocks: [{ content_type: 'text', md_content: 'Теория' }],
        }),
      ],
      materials: [
        {
          id: 'source-file',
          fileName: 'theory.txt',
          markdown: 'Теория',
          status: 'ready',
          lessonId: 'solo-lesson',
        } as DndMaterial,
      ],
      moduleDialog: null,
      materialPicker: null,
      confirm: null,
      pending: {},
    });
    const state = useDndCourseStore.getState;
    state().openModuleDialog(['missing', 'solo-lesson']);
    assert.equal(state().moduleDialog, null);
    state().openModuleDialog(['solo-lesson']);
    assert.deepEqual(state().moduleDialog?.lessonIds, ['solo-lesson']);
    state().updateModuleDialog({ title: 'Один урок', description: '   ' });
    await state().submitModuleDialog();
    assert.equal(moduleDescription, '');
    assert.equal(state().moduleDialog, null);
    assert.deepEqual(state().modules[0]?.lessonIds, ['new-lesson']);
    assert.equal(state().lessons[0]?.moduleId, 'new-module');
    assert.equal(state().materials[0]?.lessonId, 'new-lesson');
    assert.equal(state().inspector.open, false);
    assert.equal(calls.filter((call) => call.startsWith('POST ')).length, 2);
  } finally {
    globalThis.fetch = fetchBefore;
    saveStoredSession(sessionBefore);
    useDndCourseStore.setState(before, true);
  }
});

void test('D&D keeps module lessons and their materials as local drafts after deleting the module', async () => {
  const before = useDndCourseStore.getState();
  const fetchBefore = globalThis.fetch;
  const sessionBefore = readStoredSession();
  const scope = 'delete-module-keeps-lessons';
  const module = normalizeModule({ id: 'to-delete', lessonIds: ['inside'] });
  const lessons = ['inside', 'parked'].map((id) =>
    normalizeLesson({
      id,
      moduleId: module.id,
      materialIds: [`material-${id}`],
      contentBlocks: [{ content_type: 'text', md_content: id }],
    }),
  );
  tokenStorage.setTokens('synthetic-test-token', null, Date.now() + 3600000);
  globalThis.fetch = (input, init) => {
    const url = input instanceof Request ? input.url : String(input);
    assert.ok(
      new URL(url, 'http://localhost').pathname.endsWith('/modules/to-delete'),
    );
    assert.equal(init?.method, 'DELETE');
    return Promise.resolve(new Response(null, { status: 204 }));
  };
  try {
    useDndCourseStore.setState({
      ...EMPTY_DRAFT,
      hydrated: false,
      course: normalizeCourse({ id: 'delete-module-course' }),
      modules: [module],
      lessons,
      materials: lessons.map(
        ({ id }) =>
          ({
            id: `material-${id}`,
            fileName: `${id}.txt`,
            status: 'ready',
            lessonId: id,
          }) as DndMaterial,
      ),
      positions: {
        'module:to-delete': { x: 760, y: 120 },
        'lesson:parked': { x: 1200, y: 420 },
      },
      pending: {},
    });
    assert.equal(
      await useDndCourseStore.getState().deleteModule(module.id),
      true,
    );
    assert.equal(saveDraft(useDndCourseStore.getState(), scope), true);
    const { draft } = loadDraft(scope);
    assert.deepEqual(draft.modules, []);
    assert.deepEqual(
      draft.lessons,
      lessons.map((lesson) => ({ ...lesson, moduleId: null, isLocal: true })),
    );
    assert.deepEqual(
      draft.materials.map(({ lessonId }) => lessonId),
      ['inside', 'parked'],
    );
    assert.deepEqual(draft.positions['lesson:parked'], { x: 1200, y: 420 });
    const offset = lessonOffsetInModule(0);
    assert.deepEqual(draft.positions['lesson:inside'], {
      x: 760 + offset.x,
      y: 120 + offset.y,
    });
    assert.deepEqual(
      buildGraph(draft).map(({ id, parentId }) => [id, parentId]),
      [
        ['course', undefined],
        ['lesson:inside', undefined],
        ['lesson:parked', undefined],
      ],
    );
  } finally {
    globalThis.fetch = fetchBefore;
    saveStoredSession(sessionBefore);
    clearDraft({ scope, includeLegacy: false });
    useDndCourseStore.setState(before, true);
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
    assert.equal(
      useDndCourseStore.getState().parkLesson('saved', { x: 900, y: 400 }),
      true,
    );
    assert.equal(saveDraft(useDndCourseStore.getState(), scope), true);
    const { draft } = loadDraft(scope);
    assert.deepEqual(draft.modules[0].lessonIds, []);
    assert.deepEqual(draft.lessons, [lesson]);
    assert.deepEqual(draft.positions['lesson:saved'], { x: 900, y: 400 });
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
