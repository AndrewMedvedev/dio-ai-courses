import { getLessonBlocks, isFreeMaterial, nodeId } from '../lib/helpers';
import type {
  DndCourse,
  DndDraft,
  DndLesson,
  DndMaterial,
  DndModule,
  DndTransient,
} from './types';

/** Часть состояния, нужная для подсчётов и проверок. */
export type SelectorState = Pick<
  DndDraft,
  'course' | 'materials' | 'lessons' | 'modules' | 'forms'
> &
  Partial<Pick<DndTransient, 'pending' | 'saveStatus'>>;

export interface Problem {
  id: string;
  nodeId: string | null;
  severity: 'warning' | 'info' | 'blocking';
  text: string;
}

export function getStats(state: SelectorState) {
  const assigned = new Set(state.modules.flatMap((module) => module.lessonIds));
  const unassignedLessons = state.lessons.filter(
    (lesson) => !assigned.has(lesson.id),
  );
  const nonEmptyModules = state.modules.filter(
    (module) => module.lessonIds.length > 0,
  );
  return {
    materials: state.materials.length,
    readyMaterials: state.materials.filter((item) => item.status === 'ready')
      .length,
    errorMaterials: state.materials.filter((item) => item.status === 'error')
      .length,
    uploadingMaterials: state.materials.filter(
      (item) => item.status === 'uploading',
    ).length,
    unusedMaterials: state.materials.filter(
      (item) => item.status === 'ready' && isFreeMaterial(item),
    ).length,
    lessons: state.lessons.length,
    modules: state.modules.length,
    unassignedLessons: unassignedLessons.length,
    emptyModules: state.modules.length - nonEmptyModules.length,
    nonEmptyModules: nonEmptyModules.length,
  };
}

export function getProgress(state: SelectorState) {
  const stats = getStats(state);
  const steps = [
    { id: 'course', label: 'Карточка курса', done: Boolean(state.course?.id) },
    {
      id: 'materials',
      label: 'Материалы',
      done: stats.readyMaterials > 0 || stats.lessons > 0,
    },
    { id: 'lessons', label: 'Уроки', done: stats.lessons > 0 },
    { id: 'modules', label: 'Модули', done: stats.nonEmptyModules > 0 },
  ];
  let doneCount = 0;
  for (const step of steps) {
    if (!step.done) break;
    doneCount += 1;
  }
  return {
    steps,
    doneCount,
    percent: doneCount * 25,
    currentStep: Math.min(doneCount + 1, steps.length),
  };
}

export function getProblems(state: SelectorState): Problem[] {
  const stats = getStats(state);
  const problems: Problem[] = [];
  const assigned = new Set(state.modules.flatMap((module) => module.lessonIds));
  state.lessons
    .filter((lesson) => !assigned.has(lesson.id))
    .forEach((lesson) =>
      problems.push({
        id: `unassigned:${lesson.id}`,
        nodeId: nodeId.lesson(lesson.id),
        severity: 'warning',
        text:
          lesson.moduleId && !lesson.isLocal
            ? `«${lesson.title}» отложен в конструкторе. В опубликованной структуре он остаётся в исходном модуле до нового назначения.`
            : `«${lesson.title}» без модуля — попадёт в курс после добавления в модуль.`,
      }),
    );
  state.modules
    .filter((module) => module.lessonIds.length === 0)
    .forEach((module) =>
      problems.push({
        id: `empty:${module.id}`,
        nodeId: nodeId.module(module.id),
        severity: 'warning',
        text: `Модуль «${module.title}» пустой`,
      }),
    );
  state.materials
    .filter((item) => item.status === 'error')
    .forEach((item) =>
      problems.push({
        id: `error:${item.id}`,
        nodeId: item.attachToLessonId
          ? nodeId.lesson(item.attachToLessonId)
          : nodeId.material(item.id),
        severity: 'warning',
        text: `Материал «${item.fileName}» не обработан`,
      }),
    );
  state.materials
    .filter((item) => item.status === 'ready' && isFreeMaterial(item))
    .forEach((item) =>
      problems.push({
        id: `unused:${item.id}`,
        nodeId: nodeId.material(item.id),
        severity: 'info',
        text: `Материал «${item.fileName}» не добавлен в урок`,
      }),
    );
  state.lessons
    .filter((lesson) => !lesson.title?.trim() || !lesson.description?.trim())
    .forEach((lesson) =>
      problems.push({
        id: `fields:${lesson.id}`,
        nodeId: nodeId.lesson(lesson.id),
        severity: 'warning',
        text: `У урока «${lesson.title || 'без названия'}» не заполнены обязательные поля`,
      }),
    );
  Object.entries(state.forms || {}).forEach(([key]) =>
    problems.push({
      id: `form:${key}`,
      nodeId: key,
      severity: 'warning',
      text: 'Есть несохранённые изменения в инспекторе',
    }),
  );
  if (stats.uploadingMaterials > 0 || hasBlockingPending(state)) {
    problems.push({
      id: 'pending',
      nodeId: null,
      severity: 'blocking',
      text: 'Дождитесь завершения текущих операций',
    });
  }
  return problems;
}

export function hasBlockingPending(state: SelectorState): boolean {
  return (
    Object.keys(state.pending || {}).some((key) => key !== 'finish') ||
    Object.entries(state.saveStatus || {}).some(
      ([key, status]) =>
        key.endsWith(':content') && (status === 'saving' || status === 'dirty'),
    )
  );
}

export function getNextTask(state: SelectorState): string {
  const stats = getStats(state);
  if (!state.course?.id) return 'Создайте карточку курса';
  if (stats.readyMaterials === 0 && stats.lessons === 0)
    return 'Загрузите первый материал';
  if (stats.lessons === 0) return 'Создайте урок из материала';
  if (state.modules.length === 0) return 'Наложите урок на урок';
  if (stats.unassignedLessons > 0) return 'Добавьте урок в модуль';
  if (stats.emptyModules > 0 || stats.errorMaterials > 0)
    return 'Проверьте структуру курса';
  return 'Курс готов к завершению';
}

export function canFinish(state: SelectorState): boolean {
  const stats = getStats(state);
  return (
    Boolean(state.course?.id) &&
    stats.nonEmptyModules > 0 &&
    !hasBlockingPending(state)
  );
}

export function getGlobalSaveState(
  state: SelectorState,
): 'saving' | 'error' | 'dirty' | 'saved' {
  const statuses = Object.values(state.saveStatus || {});
  if (hasBlockingPending(state) || statuses.includes('saving')) return 'saving';
  if (statuses.includes('error')) return 'error';
  if (statuses.includes('dirty')) return 'dirty';
  return 'saved';
}

/** Какие узлы подходят под фильтр палитры. */
export function matchFilter(
  filter: string | null,
  type: string,
  rawEntity: DndCourse | DndMaterial | DndLesson | DndModule | null | undefined,
  state: Pick<DndDraft, 'modules'>,
): boolean {
  // Тип сущности определяется по type, поэтому поля читаем через общий вид.
  const entity = rawEntity as DndMaterial & DndLesson & DndModule;
  if (!filter) return true;
  switch (filter) {
    case 'all':
      return type === 'material';
    case 'ready':
      return (
        type === 'material' && entity.status === 'ready' && !entity.lessonId
      );
    case 'errors':
      return type === 'material' && entity.status === 'error';
    case 'unassigned':
      return (
        type === 'lesson' &&
        !state.modules.some((module) => module.lessonIds.includes(entity.id))
      );
    case 'modules':
      return type === 'module';
    case 'incomplete':
      if (type === 'material')
        return entity.status !== 'ready' || !entity.lessonId;
      if (type === 'lesson')
        return (
          getLessonBlocks(entity).length === 0 ||
          !state.modules.some((module) => module.lessonIds.includes(entity.id))
        );
      if (type === 'module')
        return entity.lessonIds.length === 0 || !entity.description;
      return false;
    default:
      return true;
  }
}
