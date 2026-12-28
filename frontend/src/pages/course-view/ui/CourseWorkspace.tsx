import { type ReactNode, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { ConfirmDialog } from '@/shared/ui/confirm-dialog';
import { toText } from '@/shared/lib/text';
import {
  COURSE_SETTINGS_FIELDS,
  VersionSettings,
  type LearningCourse,
} from '@/entities/course';
import { secondaryActionClass } from '@/shared/ui/form-controls';
import { ProgramVersions, VersionDialog } from './ProgramVersions';
import { card, row, subtle } from './workspaceStyles';
import { useWorkspaceData } from '../model/useWorkspaceData';

interface Props {
  course: LearningCourse;
  canEdit: boolean;
  canReview: boolean;
  invite: ReactNode;
  metrics: () => void;
  refresh: () => void;
  children?: ReactNode;
}
export function CourseWorkspace({
  course,
  canEdit,
  canReview,
  invite,
  metrics,
  refresh,
  children,
}: Props) {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const [editing, setEditing] = useState(false);
  const closeEditorPrompt = () => setEditing(false);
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
  const draft = versions?.find((v) => v.status === 'draft');
  const published = versions?.find((v) => v.status === 'published');
  const selected = canEdit ? params.get('version') : null;
  const version = versions?.find((v) => v.id === selected);
  const suffix = selected ? '?version=' + encodeURIComponent(selected) : '';
  const scoped = (url: string) =>
    suffix ? url + (url.includes('?') ? '&' + suffix.slice(1) : suffix) : url;
  const home = root + suffix;
  const settings = { ...course.courseSettings, ...course.assignmentSettings };
  const display = (key: keyof typeof COURSE_SETTINGS_FIELDS) => {
    const value = toText(settings[key]);
    return (
      Object.entries(COURSE_SETTINGS_FIELDS[key][1]).find(
        ([id]) => id === value,
      )?.[1] ??
      (value || '—')
    );
  };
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
            action: scoped(root + '/assignments?section=reviews'),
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
            action: root,
          },
        ]
      : []),
  ];
  const items = [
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
    ['versions', 'Версии', root, 'M4 6v5h5M4 11a8 8 0 1 1 2 7M12 8v5l3 2'],
    ['metrics', 'Статистика', root + '/metrics', 'M4 20V12M12 20V4M20 20V8'],
    [
      'rules',
      'Настройки курса',
      root + '?section=rules',
      'M3 7h6m4 0h8M3 17h11m4 0h3M9 4v6h4V4zM14 14v6h4v-6z',
    ],
    [
      'versionRules',
      'Настройки версии',
      root + '?section=versionRules',
      'M4 7l8-4 8 4-8 4z M4 12l8 4 8-4 M4 17l8 4 8-4',
    ],
    [
      'settings',
      'Настройки заданий',
      root + '/assignments?section=settings',
      'M5 4h14v16H5zM8 12l3 3 5-6',
    ],
  ].filter(([key]) => (key === 'reviews' ? canReview : canEdit));
  const editorLabel = (
    <>
      <svg
        width="20"
        height="20"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.7"
        aria-hidden="true"
      >
        <path d="M4 16 16 4l4 4L8 20H4z M14 6l4 4" />
      </svg>
      Редактор
    </>
  );
  const editorStyle =
    'tw:flex tw:items-center tw:gap-3 tw:rounded-full tw:border-0 tw:px-3 tw:py-2.5 tw:cursor-pointer tw:no-underline tw:[font:inherit] ' +
    (section
      ? 'tw:bg-transparent tw:text-(--text) tw:hover:bg-(--surface)'
      : 'tw:bg-(--cta) tw:text-(--text-solid)');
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
  if (canEdit && !selected && !children)
    return (
      <div className="tw:grid tw:gap-5 tw:text-(--heading)">
        <h1 className="tw:text-[clamp(28px,2.4vw,40px)] tw:wrap-anywhere">
          {course.title}
        </h1>
        {failure ??
          (versions ? (
            <ProgramVersions
              course={course}
              versions={versions}
              reload={reload}
            />
          ) : (
            <p role="status">Загружаем версии…</p>
          ))}
      </div>
    );
  return (
    <div className="tw:grid tw:gap-5 tw:text-(--heading)">
      {editing &&
        version &&
        (draft ? (
          <ConfirmDialog
            open
            title="Открыть черновик?"
            description={
              'Эту версию нельзя менять напрямую. Для редактирования доступен черновик версии ' +
              draft.version +
              '.'
            }
            confirmLabel="Открыть черновик"
            onCancel={closeEditorPrompt}
            onConfirm={() => {
              closeEditorPrompt();
              void navigate(root + '?version=' + encodeURIComponent(draft.id));
            }}
          />
        ) : (
          <VersionDialog
            course={course}
            source={version}
            published={published}
            close={closeEditorPrompt}
            reload={() => {
              void navigate(root);
            }}
          />
        ))}
      <header className={row + ' tw:justify-between'}>
        <div className="tw:min-w-0 tw:flex-1 tw:wrap-anywhere">
          {children ? (
            <Link
              className="tw:text-2xl tw:font-bold tw:leading-tight tw:text-(--heading) tw:no-underline tw:hover:underline"
              to={home}
            >
              {course.title}
            </Link>
          ) : (
            <h1 className="tw:text-[clamp(28px,2.4vw,40px)] tw:leading-tight">
              {course.title}
            </h1>
          )}
        </div>
        {version && (
          <Link className={secondaryActionClass} to={root}>
            ← К версиям
          </Link>
        )}
      </header>
      <div className="tw:grid tw:grid-cols-[clamp(250px,20vw,308px)_minmax(0,1fr)] tw:items-start tw:gap-6 tw:max-980:grid-cols-1">
        <aside
          className={
            card +
            ' tw:self-start tw:[@media(min-height:945px)]:sticky tw:top-[90px] tw:max-980:static'
          }
        >
          <Link
            className="tw:block tw:mb-4 tw:text-xs tw:uppercase tw:tracking-wide tw:font-bold tw:text-(--heading) tw:no-underline tw:hover:underline"
            to={home}
          >
            Управление курсом
          </Link>
          <nav
            aria-label="Управление курсом"
            className="tw:-mx-3 tw:grid tw:gap-1"
          >
            {version &&
              version.status !== 'in_generation' &&
              (version.status === 'draft' ? (
                <Link className={editorStyle} to={scoped(root + '/edit')}>
                  {editorLabel}
                </Link>
              ) : (
                <button
                  type="button"
                  className={editorStyle}
                  onClick={() => setEditing(true)}
                >
                  {editorLabel}
                </button>
              ))}
            {items.map(([key, label, href, path]) => (
              <Link
                key={key}
                to={key === 'versions' ? root : scoped(href)}
                aria-current={section === key ? 'page' : undefined}
                className="tw:flex tw:items-center tw:gap-3 tw:rounded-xl tw:px-3 tw:py-2.5 tw:text-(--text) tw:no-underline tw:hover:bg-(--surface) tw:aria-[current=page]:bg-(--navigation-active) tw:aria-[current=page]:font-bold"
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
          {invite && (
            <div className="tw:mt-1 tw:[&>button]:w-full">{invite}</div>
          )}
          {version && (
            <div className="tw:grid tw:gap-2 tw:mt-5 tw:border-0 tw:border-t tw:border-solid tw:border-(--line) tw:pt-4 tw:text-sm tw:leading-normal tw:text-(--text)">
              <strong className="tw:text-xs tw:uppercase tw:text-(--muted)">
                Настройки версии
              </strong>
              <span>Навигация · {display('navigationPolicy')}</span>
              <span>Завершение · {display('completionPolicy')}</span>
              <span>Ментор · {display('mentorEnabled')}</span>
              <strong className="tw:mt-2 tw:text-xs tw:uppercase tw:text-(--muted)">
                Настройки заданий
              </strong>
              <span>Создание · {display('creationPolicy')}</span>
              <span>Проверка · {display('evaluationPolicy')}</span>
              <span>Автогенерация · {display('autoGenerateMissing')}</span>
              <span>Практика · {display('practiceEnabled')}</span>
              <span>Тесты · {display('testsEnabled')}</span>
              <span>Размер пула · {toText(settings.poolSize) || '—'}</span>
            </div>
          )}
          <div className="tw:mt-5 tw:grid tw:gap-4 tw:border-0 tw:border-t tw:border-solid tw:border-(--line) tw:pt-5">
            {section && (
              <Link to={home} className="tw:text-(--ink-accent)">
                ← К программе курса
              </Link>
            )}
            {canEdit && (
              <Link
                className="tw:text-(--ink-accent)"
                to={scoped(root + '?program=1')}
              >
                Посмотреть курс →
              </Link>
            )}
          </div>
        </aside>
        <div className="tw:grid tw:min-w-0 tw:gap-5">
          {version && (
            <div className="tw:grid tw:gap-2">
              <h2 className="tw:text-2xl">
                Версия {version.version} ·{' '}
                {version.status === 'published'
                  ? 'Опубликована'
                  : version.status === 'draft'
                    ? 'Черновик'
                    : version.status === 'archived'
                      ? 'В архиве'
                      : 'Создаётся'}
              </h2>
              {!children && !section && course.description && (
                <p
                  className={
                    subtle +
                    ' tw:line-clamp-2 tw:border-0 tw:border-t tw:border-solid tw:border-(--line) tw:pt-3'
                  }
                >
                  {course.description}
                </p>
              )}
              {version.changelog && (
                <p className={subtle}>{version.changelog}</p>
              )}
            </div>
          )}
          {children ??
            (section === 'rules' || section === 'versionRules' ? (
              <VersionSettings
                courseId={course.id}
                key={section + selected}
                section={section === 'rules' ? 'course' : 'version'}
                selectedVersionId={selected ?? undefined}
                initiallyOpen
                onSettingsSaved={reload}
              />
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
                      to={scoped(root + '/block/' + b.id)}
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
              </>
            ))}
        </div>
      </div>
    </div>
  );
}
