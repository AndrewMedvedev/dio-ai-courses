import { Chevron } from '@/shared/ui/chevron';
import {
  PROGRESS_STATUS_LABELS,
  type ModuleProgressSummary,
} from '@/entities/progress/@x/course';

export interface ModuleListItem {
  id: string;
  order?: number;
  title?: string;
}

export interface ModuleListProps {
  modules: ModuleListItem[] | null | undefined;
  selectedModuleId?: string | null;
  disabled?: boolean;
  onSelectModule: (moduleId: string) => void;
  presentation?: 'default' | 'overview' | 'navigation';
  progressById?: Record<string, ModuleProgressSummary> | null;
}

export function ModuleList({
  modules,
  selectedModuleId,
  disabled,
  onSelectModule,
  progressById = null,
  presentation = 'default',
}: ModuleListProps) {
  const isOverview = presentation === 'overview';
  const isNavigation = presentation === 'navigation';
  if (!Array.isArray(modules) || modules.length === 0) {
    return (
      <article
        className={`course-viewer-document module-list tw:min-w-0 tw:w-full tw:text-(--text) tw:[&_h1]:m-0 ${presentation === 'default' ? 'tw:mt-[28px] tw:border-0 tw:border-t tw:border-solid tw:border-(--line) tw:pt-[24px]' : ''}`}
      >
        <h2>Модули</h2>
        <p className="course-viewer-muted tw:text-(--muted) tw:leading-[1.6] tw:m-[10px_0_0]">
          В курсе пока нет модулей.
        </p>
      </article>
    );
  }

  return (
    <article
      className={`course-viewer-document module-list tw:min-w-0 tw:w-full tw:text-(--text) tw:[&_h1]:m-0 ${presentation === 'default' ? 'tw:mt-[28px] tw:border-0 tw:border-t tw:border-solid tw:border-(--line) tw:pt-[24px]' : ''}`}
    >
      <h2
        className={`tw:mb-[14px] tw:text-[clamp(1.42rem,_2.4vw,_2rem)] tw:leading-[1.28] tw:tracking-[-0.016em] ${isOverview ? 'tw:mt-0 tw:[font-family:Unbounded,sans-serif]' : ''} ${isNavigation ? 'tw:border-0 tw:border-t tw:border-solid tw:border-(--line) tw:pt-[14px] tw:text-[16px]!' : ''}`}
      >
        {isOverview
          ? 'Программа курса'
          : isNavigation
            ? 'Модули курса'
            : 'Модули'}
      </h2>
      {isOverview && (
        <p className="tw:mt-[-5px] tw:mb-[16px] tw:text-[14px] tw:text-(--muted)">
          Модулей: {modules.length}
        </p>
      )}
      {disabled && (
        <p className="course-viewer-muted tw:text-(--muted) tw:leading-[1.6] tw:m-[10px_0_0]">
          Содержимое модулей станет доступно после записи на курс.
        </p>
      )}
      <ul
        className={`course-pick-list tw:m-0 tw:grid tw:list-none tw:p-0 ${isOverview ? 'tw:gap-[8px]' : 'tw:gap-0'}`}
      >
        {modules.map((module, index) => {
          const isSelected = module.id === selectedModuleId;
          const progress = progressById?.[module.id];

          return (
            <li
              className="tw:text-[1rem] tw:leading-[1.72] tw:tracking-[0.012em]"
              key={module.id}
            >
              <button
                type="button"
                className={String.raw`course-pick-item tw:grid tw:grid-cols-[auto_minmax(0,1fr)_auto] tw:items-center tw:gap-[12px] tw:w-full tw:text-left tw:text-[16px] tw:leading-[1.5] tw:text-(--text) tw:[font-family:inherit] tw:cursor-pointer tw:hover:text-(--contrast) tw:focus-visible:outline-2 tw:focus-visible:outline-(--contrast) tw:disabled:cursor-not-allowed tw:disabled:opacity-60 ${isOverview ? 'tw:rounded-[12px] tw:border tw:border-solid tw:border-(--line) tw:bg-(--panel-bg) tw:px-[12px] tw:py-[10px] tw:font-bold tw:hover:border-(--ink-accent) tw:[&.is-selected]:border-(--ink-accent)' : isNavigation ? 'tw:rounded-[10px] tw:border-0 tw:bg-transparent tw:px-[7px] tw:py-[10px] tw:text-[16px]! tw:[&.is-selected]:bg-(--surface) tw:[&.is-selected]:opacity-100' : 'tw:border-0 tw:border-b tw:border-solid tw:border-(--line) tw:bg-transparent tw:px-[4px] tw:py-[16px]'} ${isSelected ? 'is-selected' : ''} ${progress ? `has-progress is-${progress.status}` : ''}`}
                onClick={() => onSelectModule(module.id)}
                aria-current={isNavigation && isSelected ? 'page' : undefined}
                disabled={disabled || (isNavigation && isSelected)}
              >
                {/* Номер по месту в списке: order с бэкенда начинается с 1. */}
                <span
                  className={`course-pick-order tw:text-(--ink-accent) tw:font-extrabold ${isOverview ? 'tw:grid tw:min-h-[36px] tw:min-w-[36px] tw:place-items-center tw:rounded-[8px] tw:bg-(--surface) tw:text-[13px]' : ''}`}
                >
                  {String(index + 1).padStart(2, '0')}
                </span>
                <span className="tw:min-w-0 tw:wrap-anywhere">
                  {module.title}
                </span>
                {progress && (
                  <span
                    className={String.raw`course-pick-progress tw:self-center tw:p-[2px_9px] tw:rounded-[999px] tw:text-(--muted) tw:text-[0.78rem] tw:font-[800] tw:whitespace-nowrap tw:[background:var(--progress-idle-bg)] tw:[&.is-in\_progress]:text-(--progress-active) tw:[&.is-completed]:text-(--progress-done) tw:[&.is-in\_progress]:[background:var(--progress-active-bg)] tw:[&.is-completed]:[background:var(--progress-done-bg)] is-${progress.status}`}
                  >
                    {progress.total > 0
                      ? `${progress.completed}/${progress.total}`
                      : PROGRESS_STATUS_LABELS[progress.status]}
                  </span>
                )}
                {isOverview && !progress && <Chevron direction="right" />}
              </button>
            </li>
          );
        })}
      </ul>
    </article>
  );
}
