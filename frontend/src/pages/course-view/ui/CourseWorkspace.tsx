import { type ReactNode, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { VersionSettings, type LearningCourse } from '@/entities/course';
import {
  primaryActionClass,
  secondaryActionClass,
} from '@/shared/ui/form-controls';
import { ProgramVersions } from './ProgramVersions';
import { card, row, subtle } from './workspaceStyles';
import { useWorkspaceData } from '../model/useWorkspaceData';

interface Props {
  course: LearningCourse;
  canEdit: boolean;
  canReview: boolean;
  invite: ReactNode;
  editor: () => void;
  metrics: () => void;
  refresh: () => void;
  children?: ReactNode;
}
export function CourseWorkspace({
  course,
  canEdit,
  canReview,
  invite,
  editor,
  metrics,
  refresh,
  children,
}: Props) {
  const [params] = useSearchParams();
  const [revision, retry] = useState(0);
  const { versions, failed, students, pending } = useWorkspaceData(
    course.id,
    canEdit,
    canReview,
    revision,
  );
  const root = '/course/' + course.id;
  const tab = params.get('section');
  const section = children
    ? !canEdit
      ? 'reviews'
      : tab === 'reviews' && canReview
        ? 'reviews'
        : tab === 'settings'
          ? 'settings'
          : 'bank'
    : canEdit
      ? tab
      : '';
  const published = versions?.find((v) => v.status === 'published');
  const draft = versions?.find((v) => v.status === 'draft');
  const lessons = course.blocks.flatMap((b) => b.lessons);
  const reload = () => {
    retry((x) => x + 1);
    refresh();
  };
  const stats: {
    label: string;
    value: string | number | null;
    action?: string | (() => void);
  }[] = [
    ...(canEdit
      ? [{ label: 'Студенты', value: students, action: metrics }]
      : [{ label: 'Модули', value: course.blocks.length }]),
    { label: 'Уроки', value: lessons.length },
    ...(canReview
      ? [
          {
            label: 'На проверку',
            value: pending,
            action: root + '/assignments?section=reviews',
          },
        ]
      : []),
    ...(canEdit
      ? [
          {
            label: 'Опубликовано',
            value: published
              ? 'Версия ' + published.version
              : versions
                ? 'Нет'
                : '—',
            action: root + '?section=versions',
          },
        ]
      : []),
  ];
  const items = [
    ['editor', 'Редактор', root + '/edit', 'M4 16 16 4l4 4L8 20H4z M14 6l4 4'],
    [
      'bank',
      'Банк заданий',
      root + '/assignments',
      'M5 4h14v16H5z M9 9h6M9 14h6',
    ],
    [
      'reviews',
      'На проверку',
      root + '/assignments?section=reviews',
      'M3 12l6 6L21 5',
    ],
    [
      'versions',
      'Версии',
      root + '?section=versions',
      'M4 6v5h5M4 11a8 8 0 1 1 2 7M12 8v5l3 2',
    ],
    ['metrics', 'Статистика', root + '/metrics', 'M4 20V12M12 20V4M20 20V8'],
    [
      'rules',
      'Настройки курса',
      root + '?section=rules',
      'M3 7h6m4 0h8M3 17h11m4 0h3M9 4v6h4V4zM14 14v6h4v-6z',
    ],
    [
      'settings',
      'Правила заданий',
      root + '/assignments?section=settings',
      'M5 4h14v16H5zM8 12l3 3 5-6',
    ],
  ].filter(([key]) => (key === 'reviews' ? canReview : canEdit));
  const failure = failed ? (
    <p role="alert">
      Не удалось загрузить версии.{' '}
      <button
        className={secondaryActionClass}
        onClick={() => retry((x) => x + 1)}
      >
        Повторить
      </button>
    </p>
  ) : null;
  return (
    <div className="tw:grid tw:gap-6 tw:text-(--heading)">
      <header className={row + ' tw:justify-between'}>
        <div className="tw:min-w-0 tw:flex-1 tw:wrap-anywhere">
          {children ? (
            <Link
              className="tw:text-2xl tw:font-bold tw:leading-tight tw:text-(--heading) tw:no-underline tw:hover:underline"
              to={root}
            >
              {course.title}
            </Link>
          ) : (
            <h1 className="tw:text-[clamp(28px,2.4vw,40px)] tw:leading-tight">
              {course.title}
            </h1>
          )}
          {!children && (
            <p className={subtle + ' tw:mt-3 tw:line-clamp-2'}>
              {course.description}
            </p>
          )}
        </div>
        <div className={row}>
          {invite}
          {canEdit && (
            <button className={primaryActionClass} onClick={editor}>
              Редактор →
            </button>
          )}
        </div>
      </header>
      <div className="tw:grid tw:grid-cols-[clamp(250px,20vw,308px)_minmax(0,1fr)] tw:items-start tw:gap-6 tw:max-980:grid-cols-1">
        <aside
          className={
            card +
            ' tw:sticky tw:top-[90px] tw:max-h-[calc(100vh-108px)] tw:overflow-y-auto tw:max-980:static'
          }
        >
          <Link
            className="tw:block tw:mb-5 tw:text-xl tw:font-bold tw:text-(--heading) tw:no-underline tw:hover:underline"
            to={root}
          >
            Управление курсом
          </Link>
          <nav
            aria-label="Управление курсом"
            className="tw:-mx-3 tw:grid tw:gap-1"
          >
            {items.map(([key, label, href, path]) => (
              <Link
                key={key}
                to={href}
                aria-current={section === key ? 'page' : undefined}
                className="tw:flex tw:items-center tw:gap-3 tw:rounded-xl tw:px-3 tw:py-4 tw:text-(--text) tw:no-underline tw:hover:bg-(--surface) tw:aria-[current=page]:bg-(--navigation-active) tw:aria-[current=page]:font-bold"
              >
                <svg
                  width="20"
                  height="20"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.7"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  aria-hidden="true"
                >
                  <path d={path} />
                </svg>
                {label}
                {key === 'reviews' && pending !== null && pending > 0 && (
                  <b className="tw:ml-auto tw:rounded-full tw:bg-(--cta) tw:px-3 tw:py-1 tw:text-sm tw:text-(--text-solid)">
                    {pending}
                  </b>
                )}
              </Link>
            ))}
          </nav>
          <div className="tw:mt-5 tw:grid tw:gap-4 tw:border-0 tw:border-t tw:border-solid tw:border-(--line) tw:pt-5">
            {section && (
              <Link to={root} className="tw:text-(--ink-accent)">
                ← К программе курса
              </Link>
            )}
            {canEdit && (
              <Link className="tw:text-(--ink-accent)" to={root + '?program=1'}>
                Посмотреть курс →
              </Link>
            )}
          </div>
        </aside>
        <div className="tw:grid tw:min-w-0 tw:gap-5">
          {children ??
            (section === 'rules' ? (
              <VersionSettings
                courseId={course.id}
                initiallyOpen
                onSettingsSaved={() => retry((n) => n + 1)}
              />
            ) : section === 'versions' ? (
              (failure ??
              (versions ? (
                <ProgramVersions
                  course={course}
                  versions={versions}
                  reload={reload}
                  edit={editor}
                />
              ) : (
                <p role="status">Загружаем версии…</p>
              )))
            ) : (
              <>
                <div
                  className={
                    card +
                    ' tw:grid tw:grid-cols-[repeat(auto-fit,minmax(150px,1fr))] tw:gap-y-4'
                  }
                >
                  {stats.map(({ label, value, action }) => {
                    const body = (
                      <>
                        <span className={subtle}>{String(label)}</span>
                        <strong className="tw:mt-2 tw:block tw:text-[clamp(22px,1.8vw,30px)]">
                          {String(value ?? '—')}
                        </strong>
                      </>
                    );
                    const style =
                      'tw:block tw:border-0 tw:border-l tw:border-solid tw:border-(--line) tw:bg-transparent tw:px-5 tw:text-left tw:text-(--heading) tw:no-underline tw:first:border-0 tw:first:pl-0';
                    return typeof action === 'string' ? (
                      <Link
                        className={style + ' tw:hover:underline'}
                        key={String(label)}
                        to={action}
                      >
                        {body}
                      </Link>
                    ) : typeof action === 'function' ? (
                      <button
                        className={
                          style + ' tw:cursor-pointer tw:hover:underline'
                        }
                        key={String(label)}
                        onClick={action}
                      >
                        {body}
                      </button>
                    ) : (
                      <div key={String(label)} className={style}>
                        {body}
                      </div>
                    );
                  })}
                </div>
                <section className={card}>
                  <div className={row + ' tw:mb-5 tw:justify-between'}>
                    <h2>Программа курса</h2>
                    <span className={subtle}>
                      Модулей · {course.blocks.length}
                    </span>
                  </div>
                  {course.blocks.length === 0 && (
                    <p>В программе пока нет модулей.</p>
                  )}
                  {course.blocks.map((b, i) => (
                    <Link
                      key={b.id}
                      to={root + '/block/' + b.id}
                      className="tw:relative tw:isolate tw:flex tw:items-center tw:gap-4 tw:border-0 tw:border-t tw:border-solid tw:border-(--line) tw:py-5 tw:text-(--heading) tw:no-underline tw:before:absolute tw:before:-inset-x-3 tw:before:inset-y-1 tw:before:-z-10 tw:before:rounded-[16px] tw:before:transition-colors tw:before:content-[''] tw:hover:before:bg-(--surface) tw:focus-visible:before:bg-(--navigation-active) tw:focus-visible:rounded-[16px] tw:focus-visible:outline-(--ink-accent)"
                    >
                      <span className="tw:rounded-xl tw:bg-(--navigation-active) tw:px-3 tw:py-2 tw:text-sm tw:font-bold">
                        {String(i + 1).padStart(2, '0')}
                      </span>
                      <strong className="tw:flex-1 tw:wrap-anywhere">
                        {b.title}
                      </strong>
                      <span className={subtle}>
                        Уроков · {b.lessons.length}
                      </span>
                      ›
                    </Link>
                  ))}
                </section>
                {failure}
                {draft && (
                  <div
                    className={
                      row +
                      ' tw:justify-between tw:rounded-[22px] tw:bg-(--navigation-active) tw:p-7'
                    }
                  >
                    <div>
                      <h3>Продолжить работу над версией {draft.version}</h3>
                      <p className={subtle + ' tw:mt-2'}>
                        {draft.changelog || 'Черновик программы'}
                      </p>
                    </div>
                    <button className={primaryActionClass} onClick={editor}>
                      Открыть черновик →
                    </button>
                  </div>
                )}
              </>
            ))}
        </div>
      </div>
    </div>
  );
}
