import { Link } from 'react-router-dom';
import { VersionComparison } from './VersionComparison';
import { useState } from 'react';
import {
  type CourseVersionResponse,
  createCourseDraft,
  publishCourse,
  forgetCourseCache,
  type LearningCourse,
} from '@/entities/course';
import {
  primaryActionClass,
  secondaryActionClass,
  formControl,
} from '@/shared/ui/form-controls';
import { ConfirmDialog } from '@/shared/ui/confirm-dialog';
import { card, row, subtle } from './workspaceStyles';

interface Props {
  course: LearningCourse;
  versions: CourseVersionResponse[];
  reload: () => void;
}
const labels: Record<string, string> = {
  published: 'Опубликована',
  draft: 'Черновик',
  archived: 'В архиве',
  in_generation: 'Создаётся',
};
export function ProgramVersions({ course, versions, reload }: Props) {
  const href = (v: CourseVersionResponse) =>
    '/course/' + course.id + '?version=' + encodeURIComponent(v.id);
  const [compare, setCompare] = useState(false);
  const [source, setSource] = useState<CourseVersionResponse | null>(null);

  const draft = versions.find((v) => v.status === 'draft');
  const published = versions.find((v) => v.status === 'published');
  const working = draft ?? versions.find((v) => v.status === 'in_generation');
  const choose = (v: CourseVersionResponse) => {
    setSource(v);
  };
  const base = published ?? versions.find((v) => v.status === 'archived');

  const columns =
    'tw:grid tw:grid-cols-[minmax(0,1fr)_160px_190px] tw:items-center tw:gap-4 tw:max-980:grid-cols-[minmax(0,1fr)_130px]';
  const badge = (v: CourseVersionResponse) => (
    <span
      className={
        'tw:w-fit tw:rounded-full tw:px-3 tw:py-1.5 tw:text-sm tw:font-semibold ' +
        (v.status === 'published'
          ? 'tw:bg-emerald-500/15 tw:text-emerald-800 tw:dark:text-emerald-200'
          : v.status === 'draft'
            ? 'tw:bg-(--cta) tw:text-(--text-solid)'
            : 'tw:bg-(--surface)')
      }
    >
      {labels[v.status] ?? v.status}
    </span>
  );
  return (
    <section className="tw:grid tw:min-w-0 tw:gap-5">
      <div className={row + ' tw:justify-between'}>
        <div>
          <h2 className="tw:text-[30px]">Версии курса</h2>
          <p className={subtle + ' tw:mt-2'}>
            История программы и управление публикациями курса.
          </p>
        </div>
        {!working && base && (
          <button className={primaryActionClass} onClick={() => choose(base)}>
            ＋ Создать черновик
          </button>
        )}
      </div>
      {published && (
        <Link
          to={href(published)}
          className={
            card +
            ' tw:flex tw:items-center tw:gap-5 tw:text-(--heading) tw:no-underline tw:hover:border-(--ink-accent)'
          }
        >
          <span
            aria-hidden
            className="tw:grid tw:size-11 tw:place-items-center tw:rounded-2xl tw:bg-emerald-500/15 tw:text-xl"
          >
            ✓
          </span>
          <div className="tw:grid tw:flex-1 tw:gap-1">
            <span className="tw:text-xs tw:font-bold tw:uppercase tw:tracking-wide tw:text-(--muted)">
              Сейчас опубликовано
            </span>
            <strong className="tw:text-xl">Версия {published.version}</strong>
            <span className={subtle}>Эта программа доступна для записи.</span>
          </div>
          {badge(published)}
        </Link>
      )}
      <div className={row + ' tw:mt-3 tw:justify-between'}>
        <div>
          <h3 className="tw:text-2xl">Все версии</h3>
          <p className={subtle + ' tw:mt-1'}>
            Выберите версию, чтобы открыть программу и инструменты курса.
          </p>
        </div>
        {versions.length > 1 && (
          <button
            className={secondaryActionClass}
            aria-expanded={compare}
            onClick={() => setCompare(!compare)}
          >
            {compare ? 'Скрыть сравнение' : 'Сравнить версии'}
          </button>
        )}
      </div>
      {compare && versions.length > 1 && (
        <VersionComparison versions={versions} />
      )}
      <div className="tw:grid tw:gap-3">
        <div
          className={
            columns +
            ' tw:rounded-xl tw:bg-(--surface) tw:px-5 tw:py-3 tw:text-xs tw:font-bold tw:uppercase tw:tracking-wide tw:text-(--muted)'
          }
        >
          <span>Версия / изменения</span>
          <span>Статус</span>
          <span className="tw:max-980:hidden">Действия</span>
        </div>
        {versions.map((v) => (
          <div
            key={v.id}
            className={
              columns +
              ' tw:relative tw:rounded-2xl tw:border tw:border-solid tw:border-(--line) tw:bg-(--panel-bg) tw:p-5 tw:hover:border-(--ink-accent) tw:focus-within:border-(--ink-accent)'
            }
          >
            <div className="tw:flex tw:items-start tw:gap-4">
              <span
                aria-hidden
                className="tw:grid tw:size-10 tw:shrink-0 tw:place-items-center tw:rounded-xl tw:bg-(--navigation-active) tw:text-xl"
              >
                {v.status === 'published'
                  ? '✓'
                  : v.status === 'draft'
                    ? '✎'
                    : '↶'}
              </span>
              <div className="tw:grid tw:min-w-0 tw:gap-1.5 tw:wrap-anywhere">
                <Link
                  to={href(v)}
                  className="tw:text-xl tw:font-bold tw:text-(--heading) tw:no-underline tw:after:absolute tw:after:inset-0 tw:after:rounded-2xl tw:after:content-['']"
                >
                  Версия {v.version}
                </Link>
                {v.changelog && <span>{v.changelog}</span>}
                <span className={subtle}>
                  {v.status === 'draft'
                    ? 'Черновик видят только авторы.'
                    : v.status === 'published'
                      ? 'Текущая публикация'
                      : v.status === 'archived'
                        ? 'Предыдущая публикация'
                        : v.title}
                </span>
              </div>
            </div>
            {badge(v)}
            {v.status === 'draft' ? (
              <button
                className={
                  secondaryActionClass + ' tw:relative tw:max-980:col-span-full'
                }
                onClick={() => choose(v)}
              >
                Опубликовать
              </button>
            ) : !working && v.status === 'archived' ? (
              <button
                className={
                  secondaryActionClass + ' tw:relative tw:max-980:col-span-full'
                }
                onClick={() => choose(v)}
              >
                Создать копию
              </button>
            ) : (
              <span
                aria-hidden
                className="tw:text-right tw:text-xl tw:max-980:hidden"
              >
                →
              </span>
            )}
          </div>
        ))}
        {!versions.length && <p>В этом курсе пока нет версий.</p>}
      </div>
      <aside className="tw:grid tw:gap-2 tw:rounded-2xl tw:bg-blue-400/10 tw:p-5">
        <strong>Как работает версионирование</strong>
        <p className={subtle}>
          Создайте черновик на основе опубликованной или архивной версии.
          Внесите изменения, проверьте программу и опубликуйте её.
        </p>
      </aside>
      {source && (
        <VersionDialog
          course={course}
          published={published}
          source={source}
          reload={reload}
          close={() => setSource(null)}
        />
      )}
    </section>
  );
}

export function VersionDialog({
  course,
  source,
  published,
  reload,
  close,
}: Omit<Props, 'versions'> & {
  source: CourseVersionResponse;
  published?: CourseVersionResponse;
  close: () => void;
}) {
  const publishing = source.status === 'draft';
  const [note, setNote] = useState('');
  const [copy, setCopy] = useState(true);
  async function apply(v: CourseVersionResponse) {
    if (v.status === 'draft')
      await publishCourse(course.id, { cache: 'no-store' }, v.id);
    else await createCourseDraft(course.id, v.id, copy, note.trim());
    forgetCourseCache(
      course.id,
      course.blocks.map((b) => b.id),
      course.blocks.flatMap((b) => b.lessons.map((l) => l.id)),
    );
    close();
    reload();
  }
  return (
    <ConfirmDialog
      open
      size="md"
      eyebrow=""
      title={publishing ? 'Подтвердить публикацию' : 'Создать черновик'}
      description={
        publishing
          ? 'Версия ' +
            source.version +
            ' станет текущей.' +
            (published
              ? ' Версия ' + published.version + ' перейдёт в архив.'
              : '')
          : 'Новая версия будет отдельной копией выбранной программы.'
      }
      confirmLabel={publishing ? 'Опубликовать' : 'Создать черновик'}
      onCancel={close}
      onConfirm={() => apply(source)}
    >
      <div className="tw:grid tw:gap-4 tw:text-(--heading)">
        {publishing ? (
          <>
            {published && (
              <div className="tw:rounded-2xl tw:bg-(--surface) tw:p-5">
                <p className={subtle}>Текущая версия</p>
                <strong>Версия {published.version} · будет архивирована</strong>
              </div>
            )}
            <div className="tw:rounded-2xl tw:bg-blue-400/15 tw:p-5">
              <p className={subtle}>Будет опубликована</p>
              <strong>
                Версия {source.version} · {source.title}
              </strong>
            </div>
          </>
        ) : (
          <>
            <div className="tw:rounded-2xl tw:bg-(--surface) tw:p-5">
              <p className={subtle}>Исходная версия</p>
              <strong>
                Версия {source.version} · {labels[source.status]}
              </strong>
            </div>
            <p>Содержание программы скопируется автоматически.</p>
            <label className={row}>
              <input
                type="checkbox"
                className="tw:size-5 tw:accent-(--cta)"
                checked={copy}
                onChange={(e) => setCopy(e.target.checked)}
              />
              Скопировать задания
            </label>
            <label className="tw:grid tw:gap-2">
              Описание изменений
              <input
                className={formControl}
                placeholder="Необязательно"
                value={note}
                onChange={(e) => setNote(e.target.value)}
              />
            </label>
            <p className={subtle}>
              До публикации программа для студентов не изменится.
            </p>
          </>
        )}
      </div>
    </ConfirmDialog>
  );
}
