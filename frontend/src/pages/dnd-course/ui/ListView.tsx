import { useState, type DragEvent } from 'react';
import { DRAG_MIME } from '../config/constants';
import { countLabel, getLessonBlocks, nodeId, WORDS } from '../lib/helpers';
import { useDndCourseStore } from '../model/store';
import type { AssemblyCard, DndLesson } from '../model/types';
import {
  requestLessonTransfer,
  requestMaterialAttach,
} from './assembly-actions';
import { ActionMenu } from './common';
import { useDndActions } from './dnd-actions';
import { Icon } from './icons';
import { FirstMaterial, WorkspaceTrays } from './WorkspaceTrays';

export function ListView({ onOpenOrder }: { onOpenOrder: () => void }) {
  const modules = useDndCourseStore((state) => state.modules);
  const lessons = useDndCourseStore((state) => state.lessons);
  const hasMaterials = useDndCourseStore((state) =>
    Boolean(state.materials.length),
  );
  const open = useDndCourseStore((state) => state.openInspector);
  const [picked, setPicked] = useState<AssemblyCard | null>(null);
  const [hover, setHover] = useState<string | null>(null);
  const { requestDelete, previewLesson } = useDndActions();
  const ordered = [...modules].sort((a, b) => a.order - b.order);

  const activePicked =
    picked && lessons.some((item) => item.id === picked.id) ? picked : null;

  function accept(event: DragEvent) {
    return event.dataTransfer.types.includes(DRAG_MIME)
      ? useDndCourseStore.getState().dragCard
      : null;
  }

  function highlight(event: DragEvent, id: string, lessonOnly = false) {
    const source = accept(event);
    if (!source || (lessonOnly && source.kind !== 'lesson')) return;
    event.preventDefault();
    event.stopPropagation();
    event.dataTransfer.dropEffect = 'move';
    setHover(id);
  }

  function drop(
    event: DragEvent,
    moduleId: string,
    index: number,
    lessonId?: string,
  ) {
    const source = accept(event);
    if (!source) return;
    event.preventDefault();
    event.stopPropagation();
    setHover(null);
    const state = useDndCourseStore.getState();
    state.setDragCard(null);
    if (source.kind === 'lesson')
      requestLessonTransfer(source.id, moduleId, index);
    else if (lessonId) requestMaterialAttach(source.id, lessonId);
  }

  function lessonRow(lesson: DndLesson, moduleId: string, index: number) {
    const id = nodeId.lesson(lesson.id);
    return (
      <li
        key={id}
        draggable
        onDragStart={(event) => {
          event.dataTransfer.setData(DRAG_MIME, id);
          event.dataTransfer.effectAllowed = 'move';
          useDndCourseStore
            .getState()
            .setDragCard({ kind: 'lesson', id: lesson.id });
          setPicked(null);
        }}
        onDragEnd={() => {
          useDndCourseStore.getState().setDragCard(null);
          useDndCourseStore.getState().setDropHint(null);
          setHover(null);
        }}
        className={
          'tw:flex tw:min-w-0 tw:items-center tw:gap-[7px] tw:cursor-grab tw:active:cursor-grabbing tw:select-none tw:rounded-[9px] tw:border tw:border-solid tw:bg-(--dnd-node) tw:p-[6px] ' +
          (hover === id || activePicked?.id === lesson.id
            ? 'tw:border-(--dnd-accent-ink)'
            : 'tw:border-(--dnd-border)')
        }
        onDragEnter={(event) => highlight(event, id)}
        onDragOver={(event) => highlight(event, id)}
        onDragLeave={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget as Node | null))
            setHover(null);
        }}
        onDrop={(event) => {
          const rect = event.currentTarget.getBoundingClientRect();
          drop(
            event,
            moduleId,
            event.clientY > rect.top + rect.height / 2 ? index + 1 : index,
            lesson.id,
          );
        }}
      >
        <span className="dnd-order-num">{index + 1}</span>
        <button
          type="button"
          className="tw:grid tw:min-w-0 tw:flex-1 tw:gap-[2px] tw:border-0 tw:bg-transparent tw:p-[4px] tw:text-left tw:text-inherit tw:cursor-pointer"
          onClick={() => {
            if (activePicked && activePicked.id !== lesson.id) {
              requestLessonTransfer(activePicked.id, moduleId, index);
              setPicked(null);
            } else {
              setPicked(
                activePicked ? null : { kind: 'lesson', id: lesson.id },
              );
            }
          }}
          aria-pressed={activePicked?.id === lesson.id}
          data-tip={`«${lesson.title}». Перетащите урок, чтобы изменить его место в курсе.`}
        >
          <strong className="tw:truncate tw:text-[14px]!">
            {lesson.title}
          </strong>
          <small className="tw:text-[12px]! tw:text-(--dnd-muted)">
            {countLabel(getLessonBlocks(lesson).length, WORDS.block)}
          </small>
        </button>
        <ActionMenu
          label={'Действия с уроком «' + lesson.title + '»'}
          buttonClassName="dnd-icon-btn dnd-icon-btn--sm"
          align="end"
          items={[
            {
              key: 'content',
              label: 'Редактировать контент',
              icon: 'edit',
              onSelect: () => open(id, 'content'),
            },
            {
              key: 'preview',
              label: 'Посмотреть урок',
              icon: 'eye',
              disabled: lesson.isLocal,
              onSelect: () => previewLesson?.(lesson.id),
            },
            {
              key: 'delete',
              label: 'Удалить урок',
              icon: 'trash',
              danger: true,
              onSelect: () => requestDelete(id),
            },
          ]}
        />
        <button
          type="button"
          className="dnd-icon-btn dnd-icon-btn--sm"
          aria-label={'Выбрать урок «' + lesson.title + '»'}
          data-tip="Выбрать урок для переноса"
          aria-pressed={activePicked?.id === lesson.id}
          onClick={() => {
            setPicked(
              activePicked?.id === lesson.id
                ? null
                : { kind: 'lesson', id: lesson.id },
            );
          }}
          onKeyDown={(event) => {
            if (event.key !== 'ArrowUp' && event.key !== 'ArrowDown') return;
            event.preventDefault();
            requestLessonTransfer(
              lesson.id,
              moduleId,
              index + (event.key === 'ArrowUp' ? -1 : 2),
            );
          }}
        >
          <Icon name="link" size={16} />
        </button>
      </li>
    );
  }

  if (!hasMaterials && !lessons.length && !modules.length)
    return (
      <div
        className="tw:grid tw:h-full tw:place-items-center tw:overflow-auto tw:p-[12px]"
        onDragOver={(event) => {
          if (event.dataTransfer.types.includes('Files'))
            event.preventDefault();
        }}
        onDrop={(event) => {
          if (!event.dataTransfer.files.length) return;
          event.preventDefault();
          useDndCourseStore.getState().addFiles(event.dataTransfer.files);
        }}
      >
        <FirstMaterial />
      </div>
    );

  return (
    <div
      className="dnd-list tw:absolute tw:inset-0 tw:grid tw:content-start tw:gap-[10px] tw:overflow-y-auto tw:p-[10px]"
      onDragOver={(event) => {
        if (event.dataTransfer.types.includes('Files')) event.preventDefault();
      }}
      onDrop={(event) => {
        if (event.dataTransfer.files.length) {
          event.preventDefault();
          useDndCourseStore.getState().addFiles(event.dataTransfer.files);
        }
      }}
      onKeyDown={(event) => {
        if (event.key === 'Escape' && activePicked) {
          event.stopPropagation();
          setPicked(null);
        }
      }}
    >
      {activePicked ? (
        <p
          className="tw:m-0 tw:rounded-[8px] tw:bg-(--dnd-accent-soft) tw:p-[8px] tw:text-[13px] tw:text-(--dnd-accent-ink)"
          role="status"
        >
          Выберите модуль, позицию перед уроком или верните урок в нижнюю
          панель.
        </p>
      ) : null}
      {ordered.length ? (
        <button
          type="button"
          className="dnd-btn dnd-btn--ghost dnd-btn--sm tw:justify-self-end"
          onClick={onOpenOrder}
        >
          <Icon name="list" size={16} />
          Порядок курса
        </button>
      ) : null}
      {ordered.map((module, index) => {
        const key = nodeId.module(module.id);
        return (
          <section
            key={key}
            className={
              'tw:grid tw:gap-[7px] tw:rounded-[12px] tw:border tw:border-solid tw:bg-(--dnd-panel) tw:p-[8px_10px] ' +
              (hover === key
                ? 'tw:border-(--dnd-accent-ink)'
                : 'tw:border-(--dnd-border)')
            }
            onDragEnter={(event) => highlight(event, key, true)}
            onDragOver={(event) => highlight(event, key, true)}
            onDragLeave={(event) => {
              if (
                !event.currentTarget.contains(
                  event.relatedTarget as Node | null,
                )
              )
                setHover(null);
            }}
            onDrop={(event) => drop(event, module.id, module.lessonIds.length)}
          >
            <header className="tw:flex tw:items-center tw:gap-[7px]">
              <span className="dnd-order-num">{index + 1}</span>
              <button
                type="button"
                className="tw:flex-1 tw:truncate tw:border-0 tw:bg-transparent tw:p-[4px] tw:text-left tw:text-[15px]! tw:font-bold tw:text-inherit tw:cursor-pointer"
                data-tip={
                  activePicked
                    ? 'Перенести выбранный урок в этот модуль'
                    : undefined
                }
                onClick={() => {
                  if (activePicked) {
                    requestLessonTransfer(activePicked.id, module.id);
                    setPicked(null);
                  } else open(key, 'main');
                }}
              >
                {module.title}
              </button>
              <ActionMenu
                label={'Действия с модулем «' + module.title + '»'}
                icon="settings"
                buttonClassName="dnd-icon-btn dnd-icon-btn--sm"
                align="end"
                items={[
                  {
                    key: 'settings',
                    label: 'Настройки модуля',
                    icon: 'settings',
                    onSelect: () => open(key, 'main'),
                  },
                  {
                    key: 'delete',
                    label: 'Удалить модуль',
                    icon: 'trash',
                    danger: true,
                    onSelect: () => requestDelete(key),
                  },
                ]}
              />
            </header>
            <ol className="tw:m-0 tw:grid tw:list-none tw:gap-[6px] tw:p-0">
              {module.lessonIds.map((id, i) => {
                const lesson = lessons.find((item) => item.id === id);
                return lesson ? lessonRow(lesson, module.id, i) : null;
              })}
            </ol>
          </section>
        );
      })}
      <WorkspaceTrays picked={picked} onPick={setPicked} />
    </div>
  );
}
