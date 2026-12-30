import { lessonPolicy } from '../model/lesson-policy';

import { useEffect, useId, useRef, useState } from 'react';
import { useUiLayoutStore, type LessonTab } from '@/shared/lib/ui-layout';
import { themedScrollbarClass } from '@/shared/ui/themed-scrollbar';
import { Chevron } from '@/shared/ui/chevron';
import {
  PROGRESS_STATUS_LABELS,
  getLessonProgressStatus,
  type LessonProgress,
  type ProgressStatus,
} from '@/entities/progress/@x/course';

interface NavItem {
  id: string;
  title?: string;
  assignmentTypes?: string[];
}

interface NavBlock extends NavItem {
  lessons: NavItem[];
  practice: NavItem[];
}

export interface CourseNavigationTreeProps {
  selectedCourse: {
    id?: string;
    courseId?: string;
    versionId?: string;
    assignmentTypes?: string[];
    title?: string;
    blocks: NavBlock[];
    assignmentSettings?: unknown;
    assignment_settings?: unknown;
  };
  selectedBlock: { id?: string | null };
  selectedLessonId?: string | null;
  selectedPracticeId?: string | null;
  completedLessons: Record<string, boolean | undefined>;
  completedPractices: Record<string, boolean | undefined>;
  openCourseEditor?: () => void;
  openBlock: (blockId: string) => void;
  lessonLocks?: ReadonlyMap<string, string>;
  openLesson: (lessonId: string) => void;
  openPractice: (practiceId: string) => void;
  mode?: string;
  onCollapse?: () => void;
  compact?: boolean;
  onOpenModuleOverview?: () => void;
  /** Пространство ключей вкладок для учебных уроков с локальными ID. */
  lessonTabScope?: string;
  /** Прогресс ученика с backend: { [lessonId]: LessonProgress | null }. */
  lessonProgressById?: Record<string, LessonProgress | null> | null;
  progressSummary?: {
    completed?: number;
    total?: number;
    percent?: number;
  } | null;
  /** Пункт над модулями (например, «Сводка по курсу» в метриках). */
  summaryItem?: { label: string; active?: boolean; onOpen: () => void } | null;
  isAssessmentPassed?: (unitId: string, type: 'TEST' | 'PRACTICE') => boolean;
  activeAssessment?: {
    unitType: string;
    unitId: string;
    assignmentType: string;
  } | null;
  onOpenAssessment?: (
    unitType: 'COURSE_VERSION' | 'MODULE' | 'LESSON',
    unitId: string,
    assignmentType: 'TEST' | 'PRACTICE',
  ) => void;
}

const PARTS: { id: LessonTab; field: keyof LessonProgress; label: string }[] = [
  { id: 'theory', field: 'theoryCompletedAt', label: 'Теория' },
  { id: 'questions', field: 'testCompletedAt', label: 'Проверочные вопросы' },
  { id: 'practice', field: 'practiceCompletedAt', label: 'Практика' },
];
const plurals = new Intl.PluralRules('ru');
function countLabel(count: number, practice = false) {
  const forms = practice
    ? { one: 'задание', few: 'задания', other: 'заданий' }
    : { one: 'урок', few: 'урока', other: 'уроков' };
  const form = plurals.select(count);
  return `${count} ${form === 'one' ? forms.one : form === 'few' ? forms.few : forms.other}`;
}
function ProgressDot({ status }: { status: ProgressStatus }) {
  const color =
    status === 'completed'
      ? 'tw:bg-(--progress-done)'
      : status === 'in_progress'
        ? 'tw:bg-(--progress-active)'
        : 'tw:bg-(--progress-idle)';
  return (
    <span
      className={`course-nav-progress-dot tw:inline-block tw:size-[10px] tw:shrink-0 tw:rounded-full ${color}`}
      data-progress-status={status}
      role="img"
      aria-label={PROGRESS_STATUS_LABELS[status]}
    />
  );
}

function TreeIcon({ name }: { name: 'next' | 'theory' | 'practice' }) {
  const paths = {
    next: 'M5 4v16M10 5l10 7-10 7Z',
    theory: 'M6 3h8l4 4v14H6ZM14 3v5h4',
    practice: 'm4 16 12-12 4 4L8 20H4Zm10-10 4 4',
  };
  return (
    <svg
      width="16"
      height="16"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className="tw:block tw:shrink-0"
    >
      <path d={paths[name]} />
    </svg>
  );
}

export function CourseNavigationTree({
  selectedCourse,
  selectedBlock,
  selectedLessonId,
  selectedPracticeId,
  completedLessons,
  completedPractices,
  openCourseEditor,
  openBlock,
  openLesson,
  lessonLocks,
  openPractice,
  mode = 'theory',
  onCollapse,
  compact = false,
  onOpenModuleOverview,
  lessonTabScope,
  lessonProgressById = null,
  progressSummary = null,
  summaryItem = null,
  onOpenAssessment,
  activeAssessment,
  isAssessmentPassed,
}: CourseNavigationTreeProps) {
  const treeRef = useRef<HTMLDivElement>(null);
  const treeId = useId();
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const setLessonTab = useUiLayoutStore((state) => state.setLessonActiveTab);
  const lessonTabKey = (id: string) =>
    lessonTabScope ? `${lessonTabScope}:${id}` : id;
  const currentLesson = lessonTabScope
    ? selectedCourse.blocks
        .flatMap((b) => b.lessons)
        .find((l) => l.id === selectedLessonId)
    : undefined;
  const policy = lessonPolicy(selectedCourse, currentLesson);
  const parts = PARTS.filter((p) => policy.allows(p.id));
  const preferredTab = useUiLayoutStore((state) =>
    state.getLessonActiveTab(lessonTabKey(selectedLessonId || '')),
  );
  const isPractice = mode === 'practice';
  const isMetrics = mode === 'metrics';
  const activeId = (isPractice ? selectedPracticeId : selectedLessonId) || '';
  const navigateToModule = Boolean(openCourseEditor && activeId);
  const activeBlockId =
    selectedCourse.blocks.find((block) =>
      (isPractice ? block.practice : block.lessons).some(
        (item) => item.id === activeId,
      ),
    )?.id || selectedBlock?.id;
  const hasProgress = !isPractice && !isMetrics && Boolean(lessonProgressById);
  const totalItems = selectedCourse.blocks.reduce(
    (sum, block) => sum + (isPractice ? block.practice : block.lessons).length,
    0,
  );
  const activeTab = parts.some((part) => part.id === preferredTab)
    ? preferredTab
    : 'theory';
  const completedItems = selectedCourse.blocks.reduce(
    (sum, block) =>
      sum +
      (isPractice ? block.practice : block.lessons).filter((item) =>
        isPractice
          ? completedPractices[item.id]
          : hasProgress
            ? getLessonProgressStatus(lessonProgressById?.[item.id]) ===
              'completed'
            : completedLessons[item.id],
      ).length,
    0,
  );
  const completed = hasProgress
    ? (progressSummary?.completed ?? completedItems)
    : completedItems;
  const total = hasProgress
    ? (progressSummary?.total ?? totalItems)
    : totalItems;
  const percent = Math.max(
    0,
    Math.min(
      100,
      (hasProgress ? progressSummary?.percent : undefined) ??
        (total ? Math.round((completed / total) * 100) : 0),
    ),
  );

  useEffect(() => {
    if (activeBlockId)
      setExpanded((previous) =>
        previous[activeBlockId]
          ? previous
          : { ...previous, [activeBlockId]: true },
      );
  }, [activeBlockId, activeId]);
  useEffect(() => {
    const tree = treeRef.current;
    const item = tree?.querySelector<HTMLElement>(
      '.course-nav-item-btn.is-active',
    );
    if (!tree || !item) return;
    const frame = window.requestAnimationFrame(() => {
      const bounds = tree.getBoundingClientRect();
      const itemBounds = item.getBoundingClientRect();
      if (
        itemBounds.top < bounds.top + 20 ||
        itemBounds.bottom > bounds.bottom - 20
      )
        tree.scrollTop +=
          itemBounds.top - bounds.top - (bounds.height - itemBounds.height) / 2;
    });
    return () => window.cancelAnimationFrame(frame);
  }, [activeId, activeBlockId]);

  const renderUnitAssessments = (
    unitType: 'COURSE_VERSION' | 'MODULE' | 'LESSON',
    unitId: string,
    assignmentTypes?: string[],
  ) =>
    !isMetrics && onOpenAssessment && Array.isArray(assignmentTypes)
      ? assignmentTypes
          .filter((type) => type === 'TEST' || type === 'PRACTICE')
          .map((type) => {
            const passed = isAssessmentPassed?.(unitId, type);
            return (
              <button
                aria-description={passed ? 'Зачтено' : undefined}
                key={`${unitType}-${unitId}-${type}`}
                type="button"
                aria-current={
                  activeAssessment?.unitType === unitType &&
                  activeAssessment.unitId === unitId &&
                  activeAssessment.assignmentType === type
                    ? 'page'
                    : undefined
                }
                className={`${button} course-nav-assessment-item tw:aria-[current=page]:bg-(--navigation-active)! tw:aria-[current=page]:font-bold! tw:flex tw:items-center tw:gap-[10px] tw:text-[14px]! tw:py-[8px]!`}
                onClick={() => onOpenAssessment(unitType, unitId, type)}
              >
                {passed ? (
                  <ProgressDot status="completed" />
                ) : (
                  <TreeIcon name={type === 'TEST' ? 'theory' : 'practice'} />
                )}
                {type === 'TEST' ? 'Тест' : 'Практика'}
              </button>
            );
          })
      : null;

  const button = `tw:w-full tw:min-w-0 tw:rounded-[12px] tw:border tw:border-solid tw:border-transparent tw:bg-transparent tw:text-left tw:[font-family:inherit] tw:font-semibold tw:leading-[1.5] tw:text-(--text) tw:cursor-pointer tw:hover:bg-(--surface) tw:focus-visible:outline-2 tw:focus-visible:outline-(--contrast) ${compact ? 'tw:p-[10px_12px] tw:text-[14px] tw:font-medium! tw:leading-[1.4]! tw:rounded-[9px]!' : 'tw:p-[12px] tw:text-[16px]'}`;
  const courseTitle = (
    <strong
      data-tip={selectedCourse.title}
      className="tw:line-clamp-4 tw:text-[16px] tw:leading-[1.5] tw:[overflow-wrap:anywhere] tw:[text-wrap:pretty]"
    >
      {selectedCourse.title}
    </strong>
  );
  const active = compact
    ? 'tw:border-[color-mix(in_srgb,var(--line)_65%,var(--contrast))]! tw:bg-[color-mix(in_srgb,var(--panel-bg)_88%,var(--contrast))]!'
    : 'tw:border-(--navigation-active-border)! tw:bg-(--navigation-active)!';
  return (
    <aside
      aria-label="Навигация по курсу"
      className="course-nav-tree tw:sticky tw:top-[82px] tw:min-w-0 tw:overflow-hidden tw:rounded-[22px] tw:border tw:border-solid tw:border-(--glass-border) tw:bg-(--panel-bg) tw:p-[6px] tw:max-1100:static"
    >
      {onCollapse && (
        <div className="tw:px-[4px] tw:pt-[8px] tw:pb-[12px] tw:flex tw:items-center tw:justify-end tw:gap-[12px]">
          {onOpenModuleOverview && (
            <button
              type="button"
              onClick={onOpenModuleOverview}
              className="tw:mr-auto tw:inline-flex tw:min-w-0 tw:cursor-pointer tw:items-center tw:gap-[6px] tw:rounded-[8px] tw:border-0 tw:bg-transparent tw:px-[4px] tw:py-[8px] tw:text-left tw:text-[14px] tw:font-semibold tw:text-(--ink-accent) tw:hover:underline"
            >
              <Chevron />К обзору модуля
            </button>
          )}
          <button
            type="button"
            onClick={onCollapse}
            aria-label="Свернуть содержание"
            aria-expanded="true"
            data-tip="Свернуть содержание курса. Его можно открыть снова стрелкой рядом с уроком."
            className="tw:grid tw:size-[32px] tw:shrink-0 tw:place-items-center tw:rounded-full tw:border tw:border-solid tw:border-(--line) tw:bg-(--surface) tw:p-0 tw:leading-none tw:text-(--muted) tw:cursor-pointer"
          >
            <Chevron />
          </button>
        </div>
      )}
      <div
        ref={treeRef}
        className={`${themedScrollbarClass} course-nav-tree-scroll ${compact ? 'tw:px-[8px]! tw:pt-0! tw:[&_strong]:leading-[1.35] tw:[&_[role=progressbar]]:h-[4px] tw:[&_.course-nav-block]:border-t! tw:[&_.course-nav-block]:border-solid! tw:[&_.course-nav-block]:border-(--line)! tw:[&_.course-nav-block>ul]:ml-0 tw:[&_.course-nav-block>ul]:pl-0 tw:[&_.course-nav-block>ul]:border-0 tw:[&_.course-nav-block>ul]:mt-[4px]' : ''} tw:max-h-[calc(100dvh_-_164px)] tw:overflow-y-auto tw:overflow-x-hidden tw:px-[4px] tw:py-[8px] tw:[overscroll-behavior:contain] tw:[scrollbar-gutter:stable] tw:max-760:max-h-[314px]`}
      >
        {openCourseEditor ? (
          <button
            type="button"
            onClick={() => openCourseEditor()}
            title="Вернуться к редактированию курса"
            className="tw:block tw:w-full tw:cursor-pointer tw:rounded-lg tw:border-0 tw:bg-transparent tw:p-0 tw:text-left tw:[font:inherit] tw:text-inherit tw:hover:underline tw:focus-visible:outline-2 tw:focus-visible:outline-(--contrast)"
          >
            {courseTitle}
          </button>
        ) : (
          courseTitle
        )}
        <div className="tw:my-[14px]">
          <p className="tw:m-0 tw:text-[14px] tw:text-(--muted)">
            {isMetrics
              ? 'Статистика курса'
              : `${completed} из ${total} ${isPractice ? 'заданий' : 'уроков'} пройдено · ${percent}%`}
          </p>
          {!isMetrics && (
            <div
              role="progressbar"
              aria-label="Прогресс курса"
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={percent}
              className="tw:mt-[12px] tw:h-[6px] tw:overflow-hidden tw:rounded-full tw:bg-(--line)"
            >
              <span
                className={`tw:block tw:h-full tw:rounded-full ${percent >= 75 ? 'tw:bg-(--progress-done)' : percent >= 50 ? 'tw:bg-(--progress-active)' : 'tw:bg-(--progress-coral)'}`}
                style={{ width: `${percent}%` }}
              />
            </div>
          )}
        </div>
        {summaryItem && (
          <button
            type="button"
            className={`${button} ${summaryItem.active ? active : ''}`}
            aria-current={summaryItem.active ? 'page' : undefined}
            onClick={summaryItem.onOpen}
          >
            {summaryItem.label}
          </button>
        )}
        {renderUnitAssessments(
          'COURSE_VERSION',
          selectedCourse.versionId ||
            selectedCourse.id ||
            selectedCourse.courseId ||
            '',
          selectedCourse.assignmentTypes,
        )}
        <ul className="tw:m-0 tw:grid tw:grid-cols-[minmax(0,1fr)] tw:list-none tw:gap-[10px] tw:p-0">
          {selectedCourse.blocks.map((block, blockIndex) => {
            const items = isPractice ? block.practice : block.lessons;
            const isOpen = expanded[block.id] ?? block.id === activeBlockId;
            return (
              <li
                key={block.id}
                className={`course-nav-block tw:min-w-0 tw:border-0 tw:p-0 ${block.id === activeBlockId ? 'is-active' : ''}`}
              >
                <button
                  type="button"
                  aria-expanded={navigateToModule ? undefined : isOpen}
                  aria-controls={
                    navigateToModule ? undefined : `${treeId}-${block.id}`
                  }
                  title={navigateToModule ? 'Редактировать модуль' : undefined}
                  onClick={() => {
                    if (navigateToModule) {
                      openBlock(block.id);
                      return;
                    }
                    setExpanded((previous) => ({
                      ...previous,
                      [block.id]: !isOpen,
                    }));
                    if (!isOpen && !activeId) {
                      if (isPractice && block.practice[0])
                        openPractice(block.practice[0].id);
                      else openBlock(block.id);
                    }
                  }}
                  className={`${button} course-nav-block-btn ${compact ? 'tw:px-[5px]! tw:pt-[14px]! tw:font-semibold! tw:[&>span:first-child]:text-(--ink-accent) tw:[&>span:first-child]:tracking-wider' : 'tw:border-(--line)! tw:bg-(--surface)!'}`}
                >
                  <span className="tw:mb-[8px] tw:block tw:text-[11px] tw:uppercase tw:text-(--muted)">
                    Модуль {String(blockIndex + 1).padStart(2, '0')}
                  </span>
                  <span
                    className="tw:line-clamp-3 tw:[overflow-wrap:anywhere] tw:[text-wrap:pretty]"
                    data-tip={block.title}
                  >
                    {block.title}
                  </span>
                  {!isOpen && (
                    <span className="tw:mt-[8px] tw:block tw:text-[12px] tw:text-(--muted)">
                      {countLabel(items.length, isPractice)}
                    </span>
                  )}
                </button>
                {isOpen && (
                  <ul
                    id={`${treeId}-${block.id}`}
                    className="tw:mt-[10px] tw:mb-0 tw:ml-[2px] tw:grid tw:min-w-0 tw:list-none tw:gap-[6px] tw:border-0 tw:border-l tw:border-solid tw:border-(--line) tw:py-0 tw:pr-0 tw:pl-[6px]"
                  >
                    {Array.isArray(block.assignmentTypes) &&
                      !isMetrics &&
                      onOpenAssessment && (
                        <li className="tw:grid tw:list-none tw:gap-[4px]">
                          {renderUnitAssessments(
                            'MODULE',
                            block.id,
                            block.assignmentTypes,
                          )}
                        </li>
                      )}
                    {items.map((item, index) => {
                      const selected = activeId === item.id;
                      const lock = selected
                        ? undefined
                        : lessonLocks?.get(item.id);
                      const progress = lessonProgressById?.[item.id];
                      const done = isPractice
                        ? completedPractices[item.id]
                        : completedLessons[item.id];
                      const recorded = hasProgress
                        ? getLessonProgressStatus(progress)
                        : done
                          ? 'completed'
                          : 'not_started';
                      const status: ProgressStatus =
                        recorded === 'not_started' && selected && !isMetrics
                          ? 'in_progress'
                          : recorded;
                      return (
                        <li key={item.id}>
                          <button
                            type="button"
                            aria-label={`${index + 1}. ${item.title}`}
                            disabled={!!lock}
                            title={lock}
                            aria-current={selected ? 'page' : undefined}
                            data-tip={
                              lock ??
                              `${item.title} — ${PROGRESS_STATUS_LABELS[status]}`
                            }
                            onClick={() =>
                              isPractice
                                ? openPractice(item.id)
                                : openLesson(item.id)
                            }
                            className={`${button} course-nav-item-btn tw:disabled:opacity-60 tw:disabled:cursor-not-allowed ${selected ? `is-active ${active}` : 'tw:py-[8px]! tw:text-[14px]!'}`}
                          >
                            {selected && !compact && (
                              <span className="tw:mb-[8px] tw:block tw:text-[11px] tw:uppercase tw:text-(--muted)">
                                Текущий урок
                              </span>
                            )}
                            <span className="tw:flex tw:min-w-0 tw:items-start tw:gap-[12px]">
                              {compact && status === 'not_started' ? (
                                <span
                                  aria-hidden="true"
                                  className="tw:w-[18px] tw:shrink-0 tw:text-[12px] tw:leading-[20px] tw:tabular-nums tw:text-(--muted)"
                                >
                                  {String(index + 1).padStart(2, '0')}
                                </span>
                              ) : (
                                (!selected || status !== 'not_started') && (
                                  <span className="tw:flex tw:h-[21px] tw:w-[14px] tw:shrink-0 tw:items-center tw:justify-center tw:text-(--muted)">
                                    {status === 'not_started' ? (
                                      <TreeIcon name="next" />
                                    ) : (
                                      <ProgressDot status={status} />
                                    )}
                                  </span>
                                )
                              )}
                              <span
                                className={`tw:min-w-0 tw:[overflow-wrap:anywhere] tw:[text-wrap:pretty] ${compact ? '' : selected ? 'tw:line-clamp-3' : 'tw:line-clamp-2'}`}
                              >
                                {(!compact || status !== 'not_started') &&
                                  `${index + 1}. `}
                                {item.title}
                              </span>
                            </span>
                          </button>
                          {selected && !isPractice && !isMetrics && (
                            <div className="tw:mt-[8px] tw:ml-[4px] tw:grid tw:min-w-0 tw:gap-[6px] tw:border-0 tw:border-l tw:border-solid tw:border-(--line) tw:pl-[6px]">
                              {parts.map((part) => {
                                const passed =
                                  part.id !== 'theory' &&
                                  Boolean(
                                    progress?.[part.field] ||
                                    isAssessmentPassed?.(
                                      item.id,
                                      part.id === 'questions'
                                        ? 'TEST'
                                        : 'PRACTICE',
                                    ),
                                  );
                                const partDone =
                                  passed ||
                                  Boolean(
                                    progress?.[part.field] ||
                                    (!hasProgress && done),
                                  );
                                const partStatus: ProgressStatus = partDone
                                  ? 'completed'
                                  : activeTab === part.id
                                    ? 'in_progress'
                                    : 'not_started';
                                return (
                                  <button
                                    type="button"
                                    key={part.id}
                                    aria-label={part.label}
                                    aria-description={
                                      passed ? 'Зачтено' : undefined
                                    }
                                    aria-pressed={activeTab === part.id}
                                    data-tip={`${part.label}: ${PROGRESS_STATUS_LABELS[partStatus]}`}
                                    onClick={() =>
                                      setLessonTab(
                                        lessonTabKey(item.id),
                                        part.id,
                                      )
                                    }
                                    className={`${button} course-nav-lesson-part tw:flex tw:items-center tw:gap-[10px] tw:text-[14px]! ${compact ? 'tw:min-h-[36px] tw:py-[6px]! tw:border-transparent! tw:relative tw:aria-pressed:before:absolute tw:aria-pressed:before:left-0 tw:aria-pressed:before:h-[18px] tw:aria-pressed:before:w-[3px] tw:aria-pressed:before:rounded-full tw:aria-pressed:before:bg-(--contrast) ' : 'tw:min-h-[54px]'} ${activeTab === part.id ? active : ''}`}
                                  >
                                    <span
                                      className={`tw:flex tw:w-[14px] tw:shrink-0 tw:items-center tw:justify-center ${activeTab === part.id ? 'tw:text-(--eyebrow)' : 'tw:text-(--muted)'}`}
                                    >
                                      {compact && !partDone ? (
                                        <span
                                          className={`tw:size-[6px] tw:rounded-full ${activeTab === part.id ? 'tw:bg-(--contrast)' : 'tw:bg-(--muted)'}`}
                                        />
                                      ) : partDone ||
                                        part.id === 'questions' ? (
                                        <ProgressDot status={partStatus} />
                                      ) : (
                                        <TreeIcon
                                          name={
                                            part.id === 'practice'
                                              ? 'practice'
                                              : 'theory'
                                          }
                                        />
                                      )}
                                    </span>
                                    <span>
                                      {part.id === 'questions'
                                        ? 'Тест'
                                        : part.label}
                                    </span>
                                  </button>
                                );
                              })}
                            </div>
                          )}
                        </li>
                      );
                    })}
                  </ul>
                )}
              </li>
            );
          })}
        </ul>
      </div>
    </aside>
  );
}
