import { Chevron } from '@/shared/ui/chevron';
import {
  PROGRESS_STATUS_LABELS,
  getLessonProgressStatus,
  type LessonProgress,
} from '@/entities/progress/@x/course';

export interface LessonListItem {
  id: string;
  order?: number;
  title?: string;
}

export interface LessonListProps {
  lessons: LessonListItem[] | null | undefined;
  selectedLessonId?: string | null;
  lessonLocks?: ReadonlyMap<string, string>;
  onSelectLesson: (lessonId: string) => void;
  /** Прогресс уроков ученика; без него статусы не показываются. */
  presentation?: 'default' | 'overview';
  progressById?: Record<string, LessonProgress | null> | null;
}

export function LessonList({
  lessons,
  selectedLessonId,
  lessonLocks,
  onSelectLesson,
  progressById = null,
  presentation = 'default',
}: LessonListProps) {
  const isOverview = presentation === 'overview';
  if (!Array.isArray(lessons) || lessons.length === 0) {
    return (
      <article
        className={`course-viewer-document lesson-list tw:min-w-0 tw:w-full tw:text-(--text) tw:[&_h1]:m-0 ${presentation === 'default' ? 'tw:mt-[28px] tw:border-0 tw:border-t tw:border-solid tw:border-(--line) tw:pt-[24px]' : ''}`}
      >
        <h2>Уроки</h2>
        <p className="course-viewer-muted tw:text-(--muted) tw:leading-[1.6] tw:m-[10px_0_0]">
          В выбранном модуле пока нет уроков.
        </p>
      </article>
    );
  }

  return (
    <article
      className={`course-viewer-document lesson-list tw:min-w-0 tw:w-full tw:text-(--text) tw:[&_h1]:m-0 ${presentation === 'default' ? 'tw:mt-[28px] tw:border-0 tw:border-t tw:border-solid tw:border-(--line) tw:pt-[24px]' : ''}`}
    >
      <h2
        className={`tw:mb-[14px] tw:text-[clamp(1.42rem,_2.4vw,_2rem)] tw:leading-[1.28] tw:tracking-[-0.016em] ${isOverview ? 'tw:mt-0 tw:[font-family:Inter,sans-serif]' : ''}`}
      >
        Уроки модуля
      </h2>
      <ul
        className={`course-pick-list tw:m-0 tw:grid tw:list-none tw:p-0 ${isOverview ? 'tw:gap-[8px]' : 'tw:gap-0'}`}
      >
        {lessons.map((lesson, index) => {
          const isSelected = lesson.id === selectedLessonId;
          const status = progressById
            ? getLessonProgressStatus(progressById[lesson.id])
            : null;

          return (
            <li
              className="tw:text-[1rem] tw:leading-[1.72] tw:tracking-[0.012em]"
              key={lesson.id}
            >
              <button
                type="button"
                className={String.raw`course-pick-item tw:grid tw:grid-cols-[auto_minmax(0,1fr)_auto] tw:items-center tw:gap-[12px] tw:w-full tw:text-left tw:text-[16px] tw:leading-[1.5] tw:text-(--text) tw:[font-family:inherit] tw:cursor-pointer tw:hover:text-(--contrast) tw:focus-visible:outline-2 tw:focus-visible:outline-(--contrast) tw:disabled:cursor-not-allowed tw:disabled:opacity-60 ${isOverview ? 'tw:rounded-[12px] tw:border tw:border-solid tw:border-(--line) tw:bg-(--panel-bg) tw:px-[12px] tw:py-[10px] tw:font-bold tw:hover:border-(--ink-accent) tw:[&.is-selected]:border-(--ink-accent)' : 'tw:border-0 tw:border-b tw:border-solid tw:border-(--line) tw:bg-transparent tw:px-[4px] tw:py-[16px]'} ${isSelected ? 'is-selected' : ''} ${status ? `has-progress is-${status}` : ''}`}
                disabled={lessonLocks?.has(lesson.id)}
                title={lessonLocks?.get(lesson.id)}
                onClick={() => onSelectLesson(lesson.id)}
              >
                {/* Номер по месту в списке: order с бэкенда начинается с 1. */}
                <span
                  className={`course-pick-order tw:text-(--ink-accent) tw:font-extrabold ${isOverview ? 'tw:grid tw:min-h-[36px] tw:min-w-[36px] tw:place-items-center tw:rounded-[8px] tw:bg-(--surface) tw:text-[13px]' : ''}`}
                >
                  {String(index + 1).padStart(2, '0')}
                </span>
                <span className="tw:min-w-0 tw:wrap-anywhere">
                  {lesson.title}
                  {lessonLocks?.has(lesson.id) && (
                    <small className="tw:block tw:text-(--muted)">
                      {lessonLocks.get(lesson.id)}
                    </small>
                  )}
                </span>
                {status && (
                  <span
                    className={String.raw`course-pick-progress tw:self-center tw:p-[2px_9px] tw:rounded-[999px] tw:text-(--muted) tw:text-[0.78rem] tw:font-[800] tw:whitespace-nowrap tw:[background:var(--progress-idle-bg)] tw:[&.is-completed]:text-(--progress-done) tw:[&.is-in\_progress]:text-(--progress-active) tw:[&.is-completed]:[background:var(--progress-done-bg)] tw:[&.is-in\_progress]:[background:var(--progress-active-bg)] is-${status}`}
                  >
                    {PROGRESS_STATUS_LABELS[status]}
                  </span>
                )}
                {isOverview && !status && <Chevron direction="right" />}
              </button>
            </li>
          );
        })}
      </ul>
    </article>
  );
}
