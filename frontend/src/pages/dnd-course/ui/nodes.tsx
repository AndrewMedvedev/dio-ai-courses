import { memo } from 'react';
import { type NodeProps } from '@xyflow/react';
import type { CSSProperties } from 'react';
import { MATERIAL_STATUS, MODULE_LAYOUT, NODE_SIZE } from '../config/constants';
import {
  countLabel,
  formatBytes,
  getFileKind,
  getLessonBlocks,
  WORDS,
} from '../lib/helpers';
import { lessonOffsetInModule } from '../lib/layout';
import { useDndCourseStore } from '../model/store';
import type { FlowNode } from '../lib/graph';
import { ActionMenu } from './common';
import { openLessonAssembly } from './assembly-actions';
import { useDndActions } from './dnd-actions';
import { Icon, Spinner } from './icons';

const standaloneCard =
  'dnd-node tw:flex tw:h-full tw:w-full tw:cursor-grab tw:items-center tw:rounded-[14px] tw:border tw:border-solid tw:border-(--dnd-border) tw:select-none tw:active:cursor-grabbing';
const cardBadge =
  'tw:grid tw:shrink-0 tw:place-items-center tw:rounded-[10px] tw:bg-(--dnd-node) tw:text-(--dnd-heading)';

export const CourseNode = memo(function CourseNode() {
  const course = useDndCourseStore((state) => state.course);
  const moduleCount = useDndCourseStore((state) => state.modules.length);
  const lessonCount = useDndCourseStore((state) => state.lessons.length);
  const materialCount = useDndCourseStore((state) => state.materials.length);
  const open = useDndCourseStore((state) => state.openInspector);
  if (!course) return null;
  return (
    <section
      aria-label="Карточка курса"
      className={`${standaloneCard} dnd-node--course tw:gap-[16px] tw:bg-(--dnd-course-card) tw:px-[20px] tw:[box-shadow:var(--dnd-shadow)]`}
    >
      <span className={`${cardBadge} tw:size-[52px]`}>
        <Icon name="course" size={26} />
      </span>
      <div className="tw:grid tw:min-w-0 tw:flex-1 tw:gap-[5px]">
        <span className="tw:text-[13px] tw:font-semibold tw:text-(--dnd-muted)">
          Курс
        </span>
        <h2
          className="tw:m-0 tw:line-clamp-2 tw:wrap-anywhere tw:text-[25px]! tw:leading-[1.2]! tw:font-extrabold tw:text-(--dnd-heading)"
          title={course.title}
        >
          {course.title}
        </h2>
        <small className="tw:truncate tw:text-[14px]! tw:text-(--dnd-muted)">
          {[
            countLabel(moduleCount, WORDS.module),
            countLabel(lessonCount, WORDS.lesson),
            countLabel(materialCount, WORDS.material),
          ].join(' · ')}
        </small>
      </div>
      <button
        type="button"
        className="nodrag dnd-icon-btn"
        aria-label="Открыть настройки с карточки курса"
        data-tip="Настройки курса"
        onClick={() => open('course', 'main')}
      >
        <Icon name="settings" size={18} />
      </button>
    </section>
  );
});

export const MaterialNode = memo(function MaterialNode({
  id,
  data,
  selected,
}: NodeProps<FlowNode>) {
  const material = useDndCourseStore((state) =>
    state.materials.find((item) => item.id === data.entityId),
  );
  const hint = useDndCourseStore((state) =>
    state.dropHint?.targetId === id ? state.dropHint : null,
  );
  const editing = useDndCourseStore(
    (state) => state.inspector.open && state.activeNodeId === id,
  );
  const pending = useDndCourseStore((state) => Boolean(state.pending[id]));
  const open = useDndCourseStore((state) => state.openInspector);
  const { requestDelete } = useDndActions();
  if (!material || material.lessonId) return null;
  const available = material.status === 'ready';
  const status = MATERIAL_STATUS[material.status];
  return (
    <article
      aria-label={'Материал «' + material.fileName + '»'}
      className={`${standaloneCard} dnd-node--material tw:gap-[12px] tw:bg-(--dnd-material-card) tw:px-[14px] ${hint && !hint.valid ? 'tw:border-(--dnd-error)!' : hint || selected || editing ? 'tw:border-(--dnd-accent-ink)!' : ''}`}
    >
      <span className={`${cardBadge} tw:size-[38px]`}>
        {material.status === 'uploading' ? (
          <Spinner size={18} label="Обрабатываем материал" />
        ) : (
          <Icon name="file" size={19} />
        )}
      </span>
      <div
        className="tw:grid tw:min-w-0 tw:flex-1 tw:gap-[3px]"
        data-tip={available ? undefined : status?.label}
      >
        <span className="tw:truncate tw:text-[12px] tw:text-(--dnd-muted)">
          Материал · {status?.short}
        </span>
        <strong
          className="tw:truncate tw:text-[15px]!"
          title={material.fileName}
        >
          {material.fileName}
        </strong>
        <small className="tw:truncate tw:text-[12px]! tw:text-(--dnd-muted)">
          {[
            material.fileKind || getFileKind(material.fileName),
            formatBytes(material.size),
          ]
            .filter(Boolean)
            .join(' · ')}
        </small>
      </div>
      <ActionMenu
        label={'Действия с материалом «' + material.fileName + '»'}
        items={[
          {
            key: 'material',
            icon: 'file',
            label: 'Открыть материал',
            onSelect: () => open(id, 'main'),
          },
          ...(available
            ? [
                {
                  key: 'lesson',
                  icon: 'plus',
                  label: 'Создать урок',
                  onSelect: () => openLessonAssembly([material.id]),
                },
              ]
            : []),
          {
            key: 'delete',
            icon: 'trash',
            label: 'Удалить материал',
            danger: true,
            disabled: pending,
            onSelect: () => requestDelete(id),
          },
        ]}
        buttonClassName="dnd-icon-btn tw:size-[42px]! tw:[&_svg]:[stroke-width:2.8]"
        iconSize={26}
        align="end"
      />
    </article>
  );
});

export const LessonNode = memo(function LessonNode({
  id,
  data,
  selected,
}: NodeProps<FlowNode>) {
  const lesson = useDndCourseStore((state) =>
    state.lessons.find((item) => item.id === data.entityId),
  );
  const owner = useDndCourseStore((state) =>
    state.modules.find((item) => item.lessonIds.includes(data.entityId)),
  );
  const hint = useDndCourseStore((state) =>
    state.dropHint?.targetId === id ? state.dropHint : null,
  );
  const pending = useDndCourseStore(
    (state) =>
      state.pending[id] || state.saveStatus[id + ':content'] === 'saving',
  );
  const editing = useDndCourseStore(
    (state) => state.inspector.open && state.activeNodeId === id,
  );
  const open = useDndCourseStore((state) => state.openInspector);
  const openModule = useDndCourseStore((state) => state.openModuleDialog);
  const { requestDelete, previewLesson, pickFiles } = useDndActions();
  if (!lesson) return null;
  const index = owner?.lessonIds.indexOf(lesson.id) ?? -1;

  return (
    <div
      className={
        'dnd-node dnd-node--lesson tw:animate-dnd-fade tw:cursor-grab tw:active:cursor-grabbing tw:select-none tw:flex tw:h-full tw:w-full tw:items-center tw:gap-[12px] tw:rounded-[12px] tw:border tw:border-solid tw:bg-(--dnd-lesson-card) tw:px-[12px] ' +
        (hint?.valid || selected || editing
          ? 'tw:border-(--dnd-accent-ink) tw:bg-(--dnd-accent-soft)'
          : hint
            ? 'tw:border-(--dnd-error)'
            : 'tw:border-(--dnd-border)')
      }
    >
      {owner ? (
        <span className="dnd-order-num">
          {String(index + 1).padStart(2, '0')}
        </span>
      ) : (
        <span className={`${cardBadge} tw:size-[38px]`}>
          <Icon name="lesson" size={19} />
        </span>
      )}
      <div
        className="tw:grid tw:min-w-0 tw:flex-1 tw:gap-[3px]"
        data-tip={`«${lesson.title}». Перетащите урок, чтобы изменить его место в курсе.`}
      >
        <strong className="tw:truncate tw:text-[16px]!">{lesson.title}</strong>
        <small className="tw:truncate tw:text-[13px]! tw:text-(--dnd-muted)">
          {owner ? '' : 'Урок без модуля · '}
          {countLabel(getLessonBlocks(lesson).length, WORDS.block)}
          {lesson.estimatedTimeMinutes
            ? ' · ' + lesson.estimatedTimeMinutes + ' мин'
            : ''}
        </small>
      </div>
      {pending ? <Spinner size={13} label="Сохраняем урок" /> : null}
      <ActionMenu
        label={'Действия с уроком «' + lesson.title + '»'}
        items={[
          {
            key: 'content',
            icon: 'edit',
            label: 'Редактировать контент',
            onSelect: () => open(id, 'content'),
          },
          {
            key: 'preview',
            icon: 'eye',
            label: 'Посмотреть урок',
            onSelect: () => previewLesson(lesson.id),
          },
          {
            key: 'upload-material',
            icon: 'upload',
            label: 'Загрузить материал',
            disabled: pending,
            onSelect: () => pickFiles({ attachToLessonId: lesson.id }),
          },
          ...(!owner
            ? [
                {
                  key: 'module',
                  icon: 'module',
                  label: 'Создать модуль из урока',
                  disabled: pending,
                  onSelect: () => openModule([lesson.id]),
                },
              ]
            : []),
          {
            key: 'delete',
            icon: 'trash',
            label: 'Удалить урок',
            danger: true,
            disabled: pending,
            onSelect: () => requestDelete(id),
          },
        ]}
        icon="settings"
        buttonClassName="nodrag dnd-icon-btn dnd-icon-btn--sm"
        align="end"
      />
    </div>
  );
});

export const ModuleNode = memo(function ModuleNode({
  id,
  data,
  selected,
}: NodeProps<FlowNode>) {
  const module = useDndCourseStore((state) =>
    state.modules.find((item) => item.id === data.entityId),
  );
  const index = useDndCourseStore((state) =>
    [...state.modules]
      .sort((a, b) => a.order - b.order)
      .findIndex((item) => item.id === data.entityId),
  );
  const hint = useDndCourseStore((state) =>
    state.dropHint?.targetId === id ? state.dropHint : null,
  );
  const pending = useDndCourseStore(
    (state) => state.pending[id] || state.pending['order:' + data.entityId],
  );
  const editing = useDndCourseStore(
    (state) => state.inspector.open && state.activeNodeId === id,
  );
  const dragOrigin = useDndCourseStore((state) => {
    if (state.dragCard?.kind !== 'lesson' || !module) return -1;
    return module.lessonIds.indexOf(state.dragCard.id);
  });
  const open = useDndCourseStore((state) => state.openInspector);
  const { requestDelete } = useDndActions();
  if (!module) return null;
  const count = module.lessonIds.length;
  const placeholder = dragOrigin >= 0 ? lessonOffsetInModule(dragOrigin) : null;
  const border =
    hint && !hint.valid
      ? 'tw:border-(--dnd-error)'
      : hint || selected || editing
        ? 'tw:border-(--dnd-accent-ink)'
        : 'tw:border-(--dnd-border)';
  const label =
    hint?.valid && hint.index !== undefined
      ? 'Вставить на позицию ' + (hint.index + 1)
      : count
        ? 'Перетащите сюда урок'
        : 'Перетащите первый урок';

  return (
    <section
      aria-label={'Модуль «' + module.title + '»'}
      className={
        'dnd-node dnd-node--module tw:relative tw:h-full tw:w-full tw:rounded-[16px] tw:border tw:border-solid tw:bg-(--dnd-module-card) tw:[box-shadow:var(--dnd-shadow)] ' +
        border
      }
    >
      <header
        className="dnd-module-head tw:flex tw:items-center tw:gap-[11px] tw:p-[16px] tw:cursor-grab tw:active:cursor-grabbing"
        style={{ height: MODULE_LAYOUT.header }}
        data-tip={`«${module.title}». Потяните за шапку, чтобы переместить модуль по полотну.`}
      >
        <span className="dnd-order-num">
          {String(index + 1).padStart(2, '0')}
        </span>
        <div className="tw:grid tw:min-w-0 tw:flex-1 tw:gap-[3px]">
          <h3 className="tw:m-0 tw:truncate tw:text-[20px]! tw:font-extrabold tw:text-(--dnd-heading)">
            {module.title}
          </h3>
          <span className="tw:text-[14px] tw:text-(--dnd-muted)">
            Модуль · {countLabel(count, WORDS.lesson)}
          </span>
        </div>
        {pending ? <Spinner size={13} label="Сохраняем модуль" /> : null}
        <ActionMenu
          label={'Действия с модулем «' + module.title + '»'}
          icon="settings"
          items={[
            {
              key: 'settings',
              icon: 'settings',
              label: 'Настройки модуля',
              onSelect: () => open(id, 'main'),
            },
            {
              key: 'delete',
              icon: 'trash',
              label: 'Удалить модуль',
              danger: true,
              disabled: pending,
              onSelect: () => requestDelete(id),
            },
          ]}
          buttonClassName="dnd-icon-btn dnd-icon-btn--sm"
          align="end"
        />
      </header>
      {placeholder ? (
        <div
          aria-hidden="true"
          className="tw:pointer-events-none tw:absolute tw:grid tw:animate-dnd-fade tw:place-items-center tw:rounded-[12px] tw:border tw:border-dashed tw:border-(--dnd-border-strong) tw:bg-(--dnd-glass) tw:text-[13px] tw:text-(--dnd-muted)"
          style={{
            left: placeholder.x - 1,
            top: placeholder.y - 1,
            ...NODE_SIZE.lesson,
          }}
        >
          Место урока
        </div>
      ) : null}
      {hint && !hint.valid && hint.reason ? (
        <div
          role="status"
          className="tw:pointer-events-none tw:absolute tw:inset-x-0 tw:bottom-full tw:z-5 tw:mb-[6px] tw:rounded-[8px] tw:border tw:border-solid tw:border-(--dnd-error) tw:bg-(--dnd-panel) tw:p-[7px_9px] tw:text-[12px] tw:text-(--dnd-error)"
        >
          {hint.reason}
        </div>
      ) : null}
      {hint?.valid && hint.boundary !== undefined && hint.boundary < count ? (
        <span
          aria-hidden="true"
          className="tw:pointer-events-none tw:absolute tw:inset-x-[16px] tw:z-5 tw:h-[2px] tw:rounded-full tw:bg-(--dnd-accent-ink) tw:[top:var(--dnd-insertion-y)]"
          style={
            {
              '--dnd-insertion-y':
                MODULE_LAYOUT.header +
                hint.boundary *
                  (NODE_SIZE.lesson.height + MODULE_LAYOUT.lessonGap) -
                3 +
                'px',
            } as CSSProperties
          }
        />
      ) : null}

      <div
        className={
          'tw:absolute tw:inset-x-[16px] tw:bottom-[12px] tw:flex tw:h-[35px] tw:items-center tw:justify-center tw:gap-[6px] tw:rounded-[9px] tw:border tw:border-dashed tw:text-[13px] ' +
          (hint?.valid
            ? 'tw:border-(--dnd-accent-ink) tw:bg-(--dnd-accent-soft) tw:text-(--dnd-accent-ink)'
            : 'tw:border-(--dnd-border) tw:text-(--dnd-muted)')
        }
      >
        <Icon name="plus" size={15} />
        {label}
      </div>
    </section>
  );
});
