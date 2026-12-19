import { useId, useMemo, type ReactNode } from 'react';
import { useShallow } from 'zustand/react/shallow';
import { freeLessons } from '../lib/assembly';
import {
  countLabel,
  formatBytes,
  getLessonBlocks,
  isFreeMaterial,
  MAX_CONTENT_BLOCKS,
  WORDS,
} from '../lib/helpers';
import { Icon, Spinner } from './icons';
import { canFinish, getProblems, getStats } from '../model/selectors';
import { useDndCourseStore } from '../model/store';
import { Modal, PanelField } from './common';
import { CompositionList, CompositionPicker } from './CompositionList';

function CreationPanel({
  kind,
  manual = false,
  title,
  description,
  onTitle,
  onDescription,
  onClose,
  onSubmit,
  busy,
  ready,
  error,
  children,
}: {
  kind: 'lesson' | 'module';
  manual?: boolean;
  title: string;
  description: string;
  onTitle: (value: string) => void;
  onDescription: (value: string) => void;
  onClose: () => void;
  onSubmit: () => void;
  busy?: boolean;
  ready: boolean;
  error?: string;
  children?: ReactNode;
}) {
  const id = useId();
  const module = kind === 'module';
  return (
    <Modal
      title={
        module ? 'Создать модуль' : manual ? 'Урок с нуля' : 'Создать урок'
      }
      className={module ? 'dnd-create-module' : 'dnd-create-lesson'}
      dimBackdrop={false}
      description={
        module
          ? 'Выберите один или несколько уроков без модуля'
          : manual
            ? undefined
            : 'Выберите один или несколько неиспользованных материалов'
      }
      placement="workspace"
      icon={kind}
      initialFocusSelector="input"
      onClose={onClose}
      closeDisabled={busy}
      footer={
        <>
          <button
            type="button"
            className="dnd-btn dnd-btn--ghost"
            disabled={busy}
            onClick={onClose}
          >
            Отмена
          </button>
          <button
            type="submit"
            form={id}
            className="dnd-btn dnd-btn--accent"
            disabled={busy || !ready}
          >
            {busy ? <Spinner size={15} /> : <Icon name="plus" size={16} />}
            {module ? 'Создать модуль' : 'Создать урок'}
          </button>
        </>
      }
    >
      <form
        id={id}
        className="tw:grid tw:min-w-0 tw:gap-[11px]"
        onSubmit={(event) => {
          event.preventDefault();
          if (ready && !busy) onSubmit();
        }}
      >
        <PanelField
          label={module ? 'Название модуля' : 'Название урока'}
          required
        >
          <input
            value={title}
            onChange={(event) => onTitle(event.target.value)}
            required
            disabled={busy}
            maxLength={200}
          />
        </PanelField>
        <PanelField label="Описание">
          <textarea
            className="tw:resize-y"
            rows={2}
            value={description}
            onChange={(event) => onDescription(event.target.value)}
            disabled={busy}
          />
        </PanelField>
        {children}
        <p className="tw:m-0 tw:flex tw:items-center tw:gap-[7px] tw:rounded-[8px] tw:bg-(--dnd-panel-2) tw:p-[8px] tw:text-[12px]! tw:text-(--dnd-muted)">
          <Icon name={kind} size={16} />
          {module
            ? 'Модуль появится на полотне с выбранными уроками.'
            : manual
              ? 'После создания откроется редактор урока.'
              : 'Урок появится на полотне отдельной карточкой.'}
        </p>
        {error ? (
          <p role="alert" className="dnd-inline-error">
            <Icon name="alert" size={16} />
            {error}
          </p>
        ) : null}
      </form>
    </Modal>
  );
}

export function ModuleDialog() {
  const dialog = useDndCourseStore((state) => state.moduleDialog);
  const lessons = useDndCourseStore(
    useShallow((state) => freeLessons(state.lessons, state.modules)),
  );
  const busy = useDndCourseStore((state) =>
    Boolean(state.pending['create-module']),
  );
  const update = useDndCourseStore((state) => state.updateModuleDialog);
  const close = useDndCourseStore((state) => state.closeModuleDialog);
  const submit = useDndCourseStore((state) => state.submitModuleDialog);
  if (!dialog) return null;
  const items = lessons.map((lesson) => ({
    id: lesson.id,
    title: lesson.title,
    detail: countLabel(getLessonBlocks(lesson).length, WORDS.block),
  }));
  return (
    <CreationPanel
      kind="module"
      title={dialog.title}
      description={dialog.description}
      onTitle={(title) => update({ title })}
      onDescription={(description) => update({ description })}
      onClose={close}
      onSubmit={() => void submit()}
      busy={busy}
      ready={Boolean(dialog.title.trim() && dialog.lessonIds.length)}
      error={dialog.error}
    >
      <h3 className="tw:m-0 tw:text-[14px]! tw:font-extrabold">
        Уроки <span className="dnd-order-num">{dialog.lessonIds.length}</span>
      </h3>
      <CompositionPicker
        items={items}
        selected={dialog.lessonIds}
        icon="lesson"
        dragWholeRow
        busy={busy}
        onChange={(lessonIds) => update({ lessonIds })}
      />
    </CreationPanel>
  );
}

export function MaterialPickerDialog() {
  const picker = useDndCourseStore((state) => state.materialPicker);
  const materials = useDndCourseStore(
    useShallow((state) =>
      state.materials.filter(
        (item) => item.status === 'ready' && isFreeMaterial(item),
      ),
    ),
  );
  const update = useDndCourseStore((state) => state.updateMaterialPicker);
  const close = useDndCourseStore((state) => state.closeMaterialPicker);
  const create = useDndCourseStore((state) => state.createLesson);
  if (!picker) return null;
  const { selected } = picker;
  const items = materials.map((item) => ({
    id: item.id,
    title: item.fileName,
    detail: [item.fileKind, formatBytes(item.size)].filter(Boolean).join(' · '),
  }));
  const ready = Boolean(
    picker.title.trim() &&
    (selected === null ||
      (selected.length > 0 && selected.length <= MAX_CONTENT_BLOCKS)),
  );
  return (
    <CreationPanel
      kind="lesson"
      manual={selected === null}
      title={picker.title}
      description={picker.description}
      onTitle={(title) => update({ title })}
      onDescription={(description) => update({ description })}
      onClose={() => {
        close();
        if (selected !== null)
          useDndCourseStore
            .getState()
            .toast(
              'info',
              'Создание отменено. Материалы остались на прежних местах.',
            );
      }}
      onSubmit={() => {
        create({
          materialIds: selected ?? undefined,
          title: picker.title,
          description: picker.description,
        });
      }}
      ready={ready}
    >
      {selected !== null && (
        <>
          <h3 className="tw:m-0 tw:text-[14px]! tw:font-extrabold">
            Материалы <span className="dnd-order-num">{selected.length}</span>
          </h3>
          <CompositionPicker
            items={items}
            selected={selected}
            icon="file"
            dragWholeRow
            max={MAX_CONTENT_BLOCKS}
            onChange={(selected) => update({ selected })}
          />
        </>
      )}
    </CreationPanel>
  );
}

export function CourseOrderDialog({ onClose }: { onClose: () => void }) {
  const modules = useDndCourseStore((state) => state.modules);
  const busy = useDndCourseStore((state) =>
    Boolean(state.pending['order:modules']),
  );
  const reorder = useDndCourseStore((state) => state.reorderModule);
  const ordered = [...modules].sort((a, b) => a.order - b.order);
  return (
    <Modal
      title="Порядок модулей"
      className="dnd-course-order"
      dimBackdrop={false}
      description="Этот порядок увидят учащиеся."
      onClose={onClose}
      placement="workspace"
      icon="list"
      footer={
        <button
          type="button"
          className="dnd-btn dnd-btn--accent"
          onClick={onClose}
        >
          <Icon name="check" size={16} /> Готово
        </button>
      }
    >
      <CompositionList
        items={ordered.map((item) => ({
          id: item.id,
          title: item.title,
          detail: countLabel(item.lessonIds.length, WORDS.lesson),
        }))}
        icon="module"
        dragWholeRow
        disabled={busy}
        onMove={(id, index) => void reorder(id, index)}
      />
      <p className="tw:mt-[10px] tw:mb-0 tw:rounded-[8px] tw:bg-(--dnd-panel-2) tw:p-[8px_10px] tw:text-[13px]! tw:text-(--dnd-muted)">
        Перетащите модули, чтобы изменить их порядок в курсе.
      </p>
    </Modal>
  );
}

export function FinishDialog({
  onCreateCourse,
}: {
  onCreateCourse: (params: { courseId: string }) => unknown;
}) {
  const open = useDndCourseStore((state) => state.finishOpen);
  const snapshot = useDndCourseStore(
    useShallow((state) => ({
      course: state.course,
      materials: state.materials,
      lessons: state.lessons,
      modules: state.modules,
      forms: state.forms,
      pending: state.pending,
      saveStatus: state.saveStatus,
    })),
  );
  const stats = useMemo(() => getStats(snapshot), [snapshot]);
  const problems = useMemo(() => getProblems(snapshot), [snapshot]);
  const finishable = useMemo(() => canFinish(snapshot), [snapshot]);
  const busy = useDndCourseStore((state) => Boolean(state.pending.finish));
  const error = useDndCourseStore((state) => state.finishError);
  const close = useDndCourseStore((state) => state.closeFinish);
  const finish = useDndCourseStore((state) => state.finish);
  const openInspector = useDndCourseStore((state) => state.openInspector);
  const requestFocus = useDndCourseStore((state) => state.requestFocus);
  const lessonsWithoutContent = useDndCourseStore(
    (state) =>
      state.lessons.filter((lesson) => getLessonBlocks(lesson).length === 0)
        .length,
  );
  if (!open) return null;

  const attention = problems.filter((item) => item.severity !== 'info').length;
  const blocking = !finishable;

  return (
    <Modal
      title={blocking ? 'Что нужно исправить' : 'Можно открыть предпросмотр'}
      onClose={close}
      closeDisabled={busy}
      size="md"
      footer={
        <>
          <button
            type="button"
            className="dnd-btn dnd-btn--ghost"
            onClick={close}
            disabled={busy}
          >
            Вернуться к редактированию
          </button>
          <button
            type="button"
            className="dnd-btn dnd-btn--accent tw:[.page_.dnd-builder_&:hover:not(:disabled)]:[&&]:border-(--dnd-accent-ink) tw:[.page_.dnd-builder_&:hover:not(:disabled)]:[&&&]:border-(--dnd-accent-ink) tw:[.page_.dnd-builder_&:hover:not(:disabled)]:[&&&&]:border-(--dnd-accent-ink)"
            onClick={() => finish(onCreateCourse)}
            disabled={busy || blocking}
            aria-busy={busy}
          >
            {busy ? <Spinner size={14} /> : <Icon name="flag" size={16} />}
            {busy
              ? 'Открываем курс…'
              : error
                ? 'Повторить'
                : 'Открыть предпросмотр'}
          </button>
        </>
      }
    >
      <dl className="dnd-stats dnd-stats--summary tw:[.page_.dnd-builder_&]:grid-cols-[repeat(4,_minmax(0,_1fr))] tw:[.page_.dnd-builder_&]:mb-[14px] tw:max-767:[.page_.dnd-builder_&]:grid-cols-[repeat(2,_minmax(0,_1fr))] tw:[.page_.dnd-builder_&_.is-ok]:border-(--dnd-ok) tw:[.page_.dnd-builder_&_.is-ok]:[background:var(--dnd-ok-bg)] tw:[.page_.dnd-builder_&_dd]:text-[0.95rem]">
        <div>
          <dt>Модули</dt>
          <dd>{countLabel(stats.modules, WORDS.module)}</dd>
        </div>
        <div>
          <dt>Уроки</dt>
          <dd>{countLabel(stats.lessons, WORDS.lesson)}</dd>
        </div>
        <div>
          <dt>Материалы</dt>
          <dd>{countLabel(stats.materials, WORDS.material)}</dd>
        </div>
        <div className={attention ? 'is-warn' : 'is-ok'}>
          <dt>Требуют внимания</dt>
          <dd>{attention ? countLabel(attention, WORDS.item) : 'нет'}</dd>
        </div>
      </dl>
      {blocking ? (
        <p
          className="dnd-inline-error tw:[.page_.dnd-builder_&_>_span]:flex-[1_1_180px] tw:[.page_.dnd-builder_&_>_span]:min-w-[0] tw:[.page_.dnd-builder_&_>_span]:wrap-anywhere"
          role="alert"
        >
          <Icon name="alert" size={16} />
          <span>
            {stats.nonEmptyModules === 0
              ? 'Чтобы завершить, нужен хотя бы один модуль с уроком.'
              : 'Дождитесь окончания сохранения и обработки документов.'}
          </span>
        </p>
      ) : null}
      {problems.length || lessonsWithoutContent ? (
        <ul className="dnd-problems nowheel tw:[.page_.dnd-builder_&]:m-[0_0_12px] tw:[.page_.dnd-builder_&]:p-[0] tw:[.page_.dnd-builder_&]:grid tw:[.page_.dnd-builder_&]:gap-[6px] tw:[.page_.dnd-builder_&]:max-h-[260px] tw:[.page_.dnd-builder_&]:overflow-y-auto tw:[.page_.dnd-builder_&]:[list-style:none] tw:[.page_.dnd-builder_&_li]:flex tw:[.page_.dnd-builder_&_li]:items-center tw:[.page_.dnd-builder_&_li]:gap-[8px] tw:[.page_.dnd-builder_&_li]:p-[8px_10px] tw:[.page_.dnd-builder_&_li]:rounded-[10px] tw:[.page_.dnd-builder_&_li]:[background:var(--dnd-warn-bg)] tw:[.page_.dnd-builder_&_li]:text-(--dnd-text) tw:[.page_.dnd-builder_&_li]:text-[0.84rem] tw:[.page_.dnd-builder_&_li.is-info]:[background:var(--dnd-info-bg)] tw:[.page_.dnd-builder_&_li.is-blocking]:[background:var(--dnd-error-bg)] tw:[.page_.dnd-builder_&_li.is-blocking]:text-(--dnd-error) tw:[.page_.dnd-builder_&_li_span]:flex-[1] tw:[.page_.dnd-builder_&_li_span]:min-w-[0]">
          {problems.map((problem) => (
            <li key={problem.id} className={`is-${problem.severity}`}>
              <Icon
                name={problem.severity === 'info' ? 'info' : 'alert'}
                size={15}
              />
              <span>{problem.text}</span>
              {problem.nodeId ? (
                <button
                  type="button"
                  className="dnd-link dnd-link--sm tw:[.page_.dnd-builder_&]:text-[0.8rem]"
                  onClick={() => {
                    close();
                    openInspector(problem.nodeId ?? '');
                    requestFocus([problem.nodeId ?? '']);
                  }}
                >
                  Показать
                </button>
              ) : null}
            </li>
          ))}
        </ul>
      ) : (
        <p className="dnd-muted">
          <Icon name="check" size={15} /> Проблем не найдено.
        </p>
      )}
      <p className="dnd-muted dnd-finish-note tw:[.page_.dnd-builder_&]:text-[0.78rem]">
        Некритичные замечания не мешают завершению. Уроки без модуля не попадут
        в курс. Из просмотра курса можно в любой момент вернуться на холст и
        доделать.
      </p>
      {error ? (
        <p
          className="dnd-inline-error tw:[.page_.dnd-builder_&_>_span]:flex-[1_1_180px] tw:[.page_.dnd-builder_&_>_span]:min-w-[0] tw:[.page_.dnd-builder_&_>_span]:wrap-anywhere"
          role="alert"
        >
          <Icon name="alert" size={16} />
          <span>{error}</span>
        </p>
      ) : null}
    </Modal>
  );
}
