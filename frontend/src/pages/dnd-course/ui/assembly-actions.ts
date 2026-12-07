import { lessonInsertion, pairCards } from '../lib/assembly';
import { nodeId } from '../lib/helpers';
import { useDndCourseStore } from '../model/store';
import type { AssemblyCard, XY } from '../model/types';

export function openAssembly(source: AssemblyCard, target: AssemblyCard) {
  if (source.kind !== target.kind) return;
  const ids = pairCards(target.id, source.id);
  if (!ids.length) return;
  const state = useDndCourseStore.getState();
  if (state.confirm || state.moduleDialog || state.materialPicker) return;
  if (source.kind === 'material') openLessonAssembly(ids);
  else state.openModuleDialog(ids);
}

export function requestLessonTransfer(
  lessonId: string,
  moduleId: string,
  boundary?: number,
): boolean {
  const state = useDndCourseStore.getState();
  const lesson = state.lessons.find((item) => item.id === lessonId);
  const target = state.modules.find((item) => item.id === moduleId);
  const source = state.modules.find((item) =>
    item.lessonIds.includes(lessonId),
  );
  if (
    !lesson ||
    !target ||
    state.confirm ||
    state.moduleDialog ||
    state.materialPicker
  )
    return false;
  const { index, changed } = lessonInsertion(
    target.lessonIds,
    lessonId,
    boundary ?? target.lessonIds.length,
  );
  if (!changed) return false;
  if (
    state.pending[nodeId.lesson(lessonId)] ||
    state.pending[`order:${moduleId}`] ||
    (source && state.pending[`order:${source.id}`])
  ) {
    state.toast('warning', 'Предыдущее перемещение ещё сохраняется.');
    return false;
  }
  const courseId = state.course?.id;
  state.openConfirm({
    title: 'Перенести урок?',
    message: `«${lesson.title}» займёт позицию ${index + 1}.`,
    details: [
      {
        label: 'Откуда',
        value: source
          ? `${source.title} · позиция ${source.lessonIds.indexOf(lessonId) + 1}`
          : 'Полотно · урок без модуля',
      },
      { label: 'Куда', value: `${target.title} · позиция ${index + 1}` },
    ],
    tone: 'accent',
    confirmLabel: 'Да, перенести',
    pendingLabel: 'Переносим…',
    onCancel: () => {
      state.setDropHint(null);
      state.toast('info', 'Перенос отменён.');
    },
    onConfirm: async () => {
      const current = useDndCourseStore.getState();
      current.setDropHint(null);
      if (current.course?.id !== courseId) return;
      const currentTarget = current.modules.find(
        (item) => item.id === moduleId,
      );
      const currentSource = current.modules.find((item) =>
        item.lessonIds.includes(lessonId),
      );
      if (
        !currentTarget ||
        currentSource?.id !== source?.id ||
        currentTarget.lessonIds.join() !== target.lessonIds.join() ||
        !current.lessons.some((item) => item.id === lessonId)
      ) {
        current.toast(
          'warning',
          'Состав курса изменился. Перетащите урок ещё раз.',
        );
        return;
      }
      await current.moveLessonToModule(lessonId, moduleId, index);
    },
  });
  return true;
}

export function openLessonAssembly(materialIds?: string[]) {
  const state = useDndCourseStore.getState();
  if (state.confirm || state.moduleDialog || state.materialPicker) return;
  if (materialIds?.length) {
    const check = state.validateMaterialsForLesson(materialIds);
    if (!check.ok) {
      state.toast('warning', check.reason);
      return;
    }
  }
  state.openMaterialPicker(materialIds);
}

export function requestLessonParking(lessonId: string, position?: XY) {
  const state = useDndCourseStore.getState();
  const lesson = state.lessons.find((item) => item.id === lessonId);
  const source = state.modules.find((item) =>
    item.lessonIds.includes(lessonId),
  );
  if (
    !lesson ||
    !source ||
    state.confirm ||
    state.moduleDialog ||
    state.materialPicker ||
    state.pending[nodeId.lesson(lessonId)] ||
    state.pending['order:' + source.id]
  )
    return;
  const courseId = state.course?.id;
  state.openConfirm({
    title: 'Вынести урок из модуля?',
    message:
      'Урок «' + lesson.title + '» останется на полотне отдельной карточкой.',
    details: [
      { label: 'Откуда', value: source.title },
      { label: 'Куда', value: 'Полотно · урок без модуля' },
    ],
    consequences: lesson.isLocal
      ? undefined
      : [
          'До нового назначения в сохранённом курсе урок останется в модуле «' +
            source.title +
            '».',
        ],
    tone: 'accent',
    confirmLabel: 'Да, вынести',
    onCancel: () => {
      state.setDropHint(null);
      state.toast('info', 'Перенос отменён.');
    },
    onConfirm: () => {
      const current = useDndCourseStore.getState();
      current.setDropHint(null);
      if (
        current.course?.id === courseId &&
        current.modules.some(
          (item) => item.id === source.id && item.lessonIds.includes(lessonId),
        )
      )
        current.parkLesson(lessonId, position);
    },
  });
}

export function requestMaterialAttach(materialId: string, lessonId: string) {
  const state = useDndCourseStore.getState();
  const lesson = state.lessons.find((item) => item.id === lessonId);
  if (!lesson || state.confirm || state.moduleDialog || state.materialPicker)
    return;
  const courseId = state.course?.id;
  const check = state.validateMaterialsForLesson([materialId], lessonId);
  if (!check.ok) {
    state.toast('warning', check.reason);
    return;
  }
  state.openConfirm({
    title: 'Добавить материал в урок?',
    message: `«${check.materials[0].fileName}» появится в конце урока «${lesson.title}».`,
    tone: 'accent',
    confirmLabel: 'Да, добавить',
    pendingLabel: 'Добавляем…',
    onCancel: () => useDndCourseStore.getState().setDropHint(null),
    onConfirm: async () => {
      const current = useDndCourseStore.getState();
      current.setDropHint(null);
      if (current.course?.id === courseId)
        await current.addMaterialsToLesson(lessonId, [materialId]);
    },
  });
}
