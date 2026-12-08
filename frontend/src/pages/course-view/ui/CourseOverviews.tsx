import type { ReactNode, Ref } from 'react';
import {
  formatCourseLevel,
  LessonList,
  ModuleList,
  type LearningCourse,
} from '@/entities/course';
import { Chevron } from '@/shared/ui/chevron';
import { themedScrollbarClass } from '@/shared/ui/themed-scrollbar';
import type { toModuleBasicInfoFromLearningBlock } from '../lib/course-view';

const panelClass =
  'tw:min-w-0 tw:rounded-[19px] tw:border tw:border-solid tw:border-(--line) tw:bg-(--panel-bg) tw:p-[24px] tw:max-760:p-[18px]';
const heroClass =
  'tw:grid tw:min-w-0 tw:grid-cols-[minmax(0,1.8fr)_minmax(0,1fr)] tw:items-center tw:gap-[24px] tw:rounded-[24px] tw:border tw:border-solid tw:border-(--line) tw:p-[clamp(20px,3vw,36px)] tw:[background:linear-gradient(115deg,var(--panel-bg)_48%,color-mix(in_srgb,var(--panel-bg)_78%,var(--contrast)))] tw:dark:[background:linear-gradient(115deg,var(--panel-bg)_48%,color-mix(in_srgb,var(--panel-bg)_92%,var(--contrast)))] tw:max-1100:grid-cols-1';
const headingClass =
  'tw:m-0 tw:wrap-anywhere tw:text-(--heading) tw:[font-family:Unbounded,sans-serif]';
const eyebrowClass =
  'tw:m-0 tw:mb-[14px] tw:text-[12px] tw:font-bold tw:tracking-[0.12em] tw:uppercase tw:text-(--ink-accent)';
const primaryActionClass =
  'btn btn-solid tw:inline-flex tw:min-h-[46px] tw:max-w-full tw:cursor-pointer tw:items-center tw:justify-center tw:rounded-full tw:border tw:border-solid tw:border-(--cta) tw:bg-(--cta) tw:px-[20px] tw:py-[12px] tw:text-[0.96rem] tw:leading-[1.45] tw:font-bold tw:tracking-[0.01em] tw:text-(--text-solid) tw:no-underline tw:hover:opacity-85 tw:focus-visible:outline-2 tw:focus-visible:outline-offset-2 tw:focus-visible:outline-(--ink-accent) tw:disabled:cursor-wait tw:disabled:opacity-55';

function Outcomes({
  title,
  objectives,
  columns = false,
}: {
  title: string;
  objectives: string[];
  columns?: boolean;
}) {
  if (!objectives.length) return null;

  return (
    <section className={panelClass}>
      <h2
        className={`${headingClass} tw:text-[clamp(1.2rem,1.75vw,1.5rem)] tw:leading-[1.4]`}
      >
        {title}
      </h2>
      <ul
        className={`tw:mt-[18px] tw:mb-0 tw:grid tw:list-none tw:gap-x-[22px] tw:gap-y-[14px] tw:p-0 ${columns ? 'tw:grid-cols-2 tw:max-760:grid-cols-1' : ''}`}
      >
        {objectives.map((objective, index) => (
          <li
            key={`${index}-${objective}`}
            className="tw:flex tw:min-w-0 tw:items-start tw:gap-[10px] tw:text-[16px] tw:leading-[1.6] tw:text-(--text)"
          >
            <svg
              aria-hidden="true"
              width="16"
              height="16"
              viewBox="0 0 16 16"
              className="tw:mt-[3px] tw:shrink-0 tw:text-(--ink-accent)"
            >
              <path
                d="m3 8 3.2 3.2L13 4.5"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.5"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
            <span className="tw:wrap-anywhere">{objective}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}

const courseDiagramNodes = [
  { x: 8, y: 62, width: 82, label: 'Клиент' },
  { x: 112, y: 62, width: 82, label: 'API' },
  { x: 216, y: 62, width: 90, label: 'Gateway' },
  { x: 130, y: 145, width: 82, label: 'RAG' },
  { x: 295, y: 145, width: 92, label: 'Workers' },
];

function OverviewArtwork({ module }: { module?: boolean }) {
  return (
    <div
      aria-hidden="true"
      className="tw:grid tw:min-w-0 tw:place-items-center tw:rounded-[18px] tw:select-none tw:text-(--ink-accent) tw:[background-image:linear-gradient(color-mix(in_srgb,var(--line)_38%,transparent)_1px,transparent_1px),linear-gradient(90deg,color-mix(in_srgb,var(--line)_38%,transparent)_1px,transparent_1px)] tw:[background-size:24px_24px]"
    >
      {module ? (
        <svg
          width="224"
          height="202"
          viewBox="0 0 224 202"
          fill="none"
          className="tw:h-auto tw:max-w-full"
        >
          <path d="M37 39v124" stroke="currentColor" opacity=".55" />
          {['Запрос', 'Обработка', 'Ответ'].map((label, index) => {
            const y = 39 + index * 62;

            return (
              <g key={label}>
                <circle
                  cx="37"
                  cy={y}
                  r="9"
                  stroke="currentColor"
                  fill="var(--panel-bg)"
                />
                <circle cx="37" cy={y} r="3" fill="currentColor" />
                <text
                  x="60"
                  y={y - 4}
                  fill="currentColor"
                  fontSize="10"
                  fontWeight="700"
                >
                  {String(index + 1).padStart(2, '0')}
                </text>
                <text
                  x="60"
                  y={y + 14}
                  fill="var(--heading)"
                  fontSize="14"
                  fontWeight="800"
                >
                  {label}
                </text>
              </g>
            );
          })}
        </svg>
      ) : (
        <svg
          width="400"
          height="218"
          viewBox="0 0 400 218"
          fill="none"
          className="tw:h-auto tw:max-w-full"
        >
          <text
            x="19"
            y="34"
            fill="currentColor"
            fontSize="11"
            fontWeight="700"
            letterSpacing="1.2"
          >
            ПУТЬ AI-ЗАПРОСА
          </text>
          <path
            d="M90 83h22m82 0h22m45 21v19m-90 22v-22h170v22"
            stroke="currentColor"
            opacity=".65"
          />
          {courseDiagramNodes.map(({ x, y, width, label }) => (
            <g key={label}>
              <rect
                x={x}
                y={y}
                width={width}
                height="42"
                rx="9"
                stroke="currentColor"
                fill={
                  label === 'Gateway' ? 'var(--surface)' : 'var(--panel-bg)'
                }
              />
              <circle cx={x + 13} cy={y + 21} r="2.5" fill="currentColor" />
              <text
                x={x + 23}
                y={y + 26}
                fill="var(--heading)"
                fontSize="13"
                fontWeight="800"
              >
                {label}
              </text>
            </g>
          ))}
          <circle cx="261" cy="123" r="2.5" fill="currentColor" />
        </svg>
      )}
    </div>
  );
}

type ModuleProgress = NonNullable<
  Parameters<typeof ModuleList>[0]['progressById']
>;
type LessonProgress = NonNullable<
  Parameters<typeof LessonList>[0]['progressById']
>;

export function CourseOverview({
  course,
  actions,
  programRef,
  onSelectModule,
  progress,
}: {
  course: LearningCourse;
  actions: ReactNode;
  programRef: Ref<HTMLDivElement>;
  onSelectModule: (id: string) => void;
  progress: ModuleProgress | null;
}) {
  return (
    <div className="tw:grid tw:min-w-0 tw:gap-[22px]">
      <header className={heroClass}>
        <div className="tw:min-w-0">
          <div className="tw:mb-[14px] tw:flex tw:flex-wrap tw:items-center tw:gap-x-[12px] tw:gap-y-[6px]">
            <p className="tw:m-0 tw:text-[12px] tw:font-bold tw:tracking-[0.12em] tw:uppercase tw:text-(--ink-accent)">
              Курс
            </p>
            <span className="tw:max-w-full tw:rounded-full tw:bg-(--surface) tw:px-[12px] tw:py-[4px] tw:wrap-anywhere tw:text-[16px] tw:font-bold tw:text-(--heading)">
              {formatCourseLevel(course.difficulty || course.level)}
            </span>
          </div>
          <h1
            className={`${headingClass} tw:text-[clamp(1.7rem,3vw,2.7rem)] tw:leading-[1.24] tw:tracking-[-0.025em]`}
          >
            {course.title}
          </h1>
          {course.description && (
            <p className="tw:mt-[16px] tw:mb-0 tw:max-w-[76ch] tw:wrap-anywhere tw:text-[15px] tw:leading-[1.7] tw:text-(--muted)">
              {course.description}
            </p>
          )}
          <div className="tw:mt-[22px] tw:flex tw:flex-wrap tw:items-center tw:gap-[14px]">
            {actions}
          </div>
        </div>
        <OverviewArtwork />
      </header>

      {Boolean(course.tags?.length) && (
        <section className={panelClass}>
          <h2 className="tw:m-0 tw:text-[18px] tw:font-extrabold tw:text-(--heading)">
            Темы курса
          </h2>
          <ul className="course-tags tw:mt-[12px] tw:mb-0 tw:flex tw:list-none tw:flex-wrap tw:gap-[7px] tw:p-0">
            {course.tags.map((tag, index) => (
              <li
                key={`${index}-${tag}`}
                className="tw:max-w-full tw:rounded-[8px] tw:bg-(--surface) tw:px-[10px] tw:py-[5px] tw:wrap-anywhere tw:text-[12px] tw:font-bold tw:text-(--muted)"
              >
                {tag}
              </li>
            ))}
          </ul>
        </section>
      )}

      <div className="tw:grid tw:grid-cols-[minmax(0,2fr)_minmax(260px,1fr)] tw:items-start tw:gap-[24px] tw:max-980:grid-cols-1">
        <div
          ref={programRef}
          id="course-program"
          className="tw:min-w-0 tw:scroll-mt-[92px]"
        >
          <ModuleList
            presentation="overview"
            modules={course.blocks}
            onSelectModule={onSelectModule}
            progressById={progress}
          />
        </div>
        <Outcomes
          title="После курса вы сможете"
          objectives={
            course.learningObjectives ?? course.learning_objectives ?? []
          }
        />
      </div>
    </div>
  );
}

type ModuleInfo = NonNullable<
  ReturnType<typeof toModuleBasicInfoFromLearningBlock>
>;

export function ModuleOverview({
  course,
  module,
  progress,
  onBack,
  onSelectModule,
  onSelectLesson,
}: {
  course: LearningCourse;
  module: ModuleInfo;
  progress: LessonProgress | null;
  onBack: () => void;
  onSelectModule: (id: string) => void;
  onSelectLesson: (id: string) => void;
}) {
  const moduleIndex = course.blocks.findIndex((item) => item.id === module.id);
  const firstLesson = module.lessons[0];
  const nextModule = course.blocks[moduleIndex + 1];

  return (
    <div className="tw:grid tw:min-w-0 tw:grid-cols-[minmax(220px,286px)_minmax(0,1fr)] tw:items-start tw:gap-[24px] tw:max-980:grid-cols-1">
      <nav
        aria-label="Модули курса"
        className={`${panelClass} tw:sticky tw:top-[82px] tw:flex tw:max-h-[calc(100dvh-100px)] tw:flex-col tw:overflow-hidden tw:max-980:static tw:max-980:order-2 tw:max-980:max-h-none`}
      >
        <div
          className={`${themedScrollbarClass} tw:min-h-0 tw:overflow-y-auto tw:overscroll-contain tw:pr-[8px] tw:max-980:overflow-visible tw:max-980:pr-0`}
        >
          <button
            type="button"
            onClick={onBack}
            className="tw:inline-flex tw:min-h-[36px] tw:cursor-pointer tw:items-center tw:gap-[6px] tw:border-0 tw:bg-transparent tw:p-0 tw:text-[16px] tw:font-bold tw:text-(--ink-accent)"
          >
            <Chevron />К обзору курса
          </button>
          <p className="tw:mt-[12px] tw:mb-[14px] tw:wrap-anywhere tw:text-[17px] tw:leading-[1.45] tw:font-extrabold tw:text-(--heading)">
            {course.title}
          </p>
          <ModuleList
            presentation="navigation"
            modules={course.blocks}
            selectedModuleId={module.id}
            onSelectModule={onSelectModule}
          />
        </div>
      </nav>
      <div className="tw:grid tw:min-w-0 tw:gap-[22px]">
        <header className={heroClass}>
          <div className="tw:min-w-0">
            <p className={eyebrowClass}>
              Модуль {String(moduleIndex + 1).padStart(2, '0')} /{' '}
              {course.blocks.length}
            </p>
            <h1
              className={`${headingClass} tw:text-[clamp(1.45rem,2.5vw,2.25rem)] tw:leading-[1.25]`}
            >
              {module.title}
            </h1>
            {module.description && (
              <p className="tw:mt-[16px] tw:mb-0 tw:wrap-anywhere tw:text-[15px] tw:leading-[1.65] tw:text-(--muted)">
                {module.description}
              </p>
            )}
            {firstLesson && (
              <button
                type="button"
                onClick={() => onSelectLesson(firstLesson.id)}
                className={`${primaryActionClass} tw:mt-[20px]`}
              >
                Начать модуль
              </button>
            )}
          </div>
          <OverviewArtwork module />
        </header>
        <Outcomes
          title="К концу модуля вы сможете"
          objectives={module.learningObjectives}
          columns
        />
        <LessonList
          presentation="overview"
          lessons={module.lessons}
          onSelectLesson={onSelectLesson}
          progressById={progress}
        />
        {nextModule && (
          <button
            type="button"
            onClick={() => onSelectModule(nextModule.id)}
            className="tw:flex tw:w-full tw:cursor-pointer tw:items-center tw:justify-between tw:gap-[14px] tw:border-0 tw:border-t tw:border-solid tw:border-(--line) tw:bg-transparent tw:px-0 tw:py-[16px] tw:text-left tw:text-(--heading)"
          >
            <span className="tw:min-w-0 tw:wrap-anywhere">
              <span className="tw:mb-[4px] tw:block tw:text-[13px] tw:text-(--muted)">
                Следующий модуль
              </span>
              <strong className="tw:text-[15px]">{nextModule.title}</strong>
            </span>
            <Chevron direction="right" />
          </button>
        )}
      </div>
    </div>
  );
}

export { primaryActionClass };
