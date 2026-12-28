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
import { getErrorMessage } from '@/shared/lib/errors';
import { card, row, subtle } from './workspaceStyles';

interface Props {
  course: LearningCourse;
  versions: CourseVersionResponse[];
  reload: () => void;
  edit: () => void;
}
const labels: Record<string, string> = {
  published: 'Опубликована',
  draft: 'Черновик',
  archived: 'В архиве',
  in_generation: 'Создаётся',
};
export function ProgramVersions({ course, versions, reload, edit }: Props) {
  const [compare, setCompare] = useState(false);
  const [source, setSource] = useState<CourseVersionResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [note, setNote] = useState('');
  const [copy, setCopy] = useState(true);
  const draft = versions.find((v) => v.status === 'draft');
  const published = versions.find((v) => v.status === 'published');
  const working = draft ?? versions.find((v) => v.status === 'in_generation');
  async function apply(v: CourseVersionResponse) {
    setBusy(true);
    setError('');
    try {
      if (v.status === 'draft')
        await publishCourse(course.id, { cache: 'no-store' }, v.id);
      else await createCourseDraft(course.id, v.id, copy, note.trim());
      forgetCourseCache(
        course.id,
        course.blocks.map((b) => b.id),
        course.blocks.flatMap((b) => b.lessons.map((l) => l.id)),
      );
      setSource(null);
      reload();
    } catch (e) {
      setError(
        getErrorMessage(
          e,
          e instanceof Error ? e.message : 'Не удалось изменить версию курса.',
        ) || 'Не удалось изменить версию курса.',
      );
    } finally {
      setBusy(false);
    }
  }
  const choose = (v: CourseVersionResponse) => {
    setError('');
    setSource(v);
    setNote('');
    setCopy(true);
  };
  return (
    <section className={card}>
      <h2>Версии курса</h2>
      <div className="tw:my-6 tw:grid tw:grid-cols-[1fr_auto_1fr] tw:items-stretch tw:gap-4">
        {[published, working].map((v, i) => (
          <div
            key={i}
            className={
              i
                ? 'tw:col-start-3 tw:row-start-1 tw:rounded-2xl tw:bg-(--navigation-active) tw:p-6'
                : 'tw:col-start-1 tw:row-start-1 tw:rounded-2xl tw:bg-(--surface) tw:p-6'
            }
          >
            <span className={subtle}>
              {i ? 'В работе' : 'Опубликованная программа'}
            </span>
            <h3 className="tw:my-3 tw:text-2xl">
              {v
                ? 'Версия ' + v.version
                : i
                  ? 'Нет черновика'
                  : 'Нет публикаций'}
            </h3>
            <p className="tw:mb-5 tw:wrap-anywhere">
              {v?.changelog ||
                v?.title ||
                (i
                  ? 'Начните с копии одной из версий.'
                  : 'Опубликуйте готовый черновик.')}
            </p>
            {i === 1 &&
              (draft ? (
                <div className={row}>
                  <button className={primaryActionClass} onClick={edit}>
                    Открыть редактор
                  </button>
                  <button
                    className={secondaryActionClass}
                    disabled={busy}
                    onClick={() => choose(draft)}
                  >
                    Опубликовать
                  </button>
                </div>
              ) : working ? (
                <span>Идёт генерация</span>
              ) : published ? (
                <button
                  className={primaryActionClass}
                  disabled={busy}
                  onClick={() => choose(published)}
                >
                  Создать черновик
                </button>
              ) : null)}
          </div>
        ))}
        <span
          aria-hidden
          className="tw:col-start-2 tw:row-start-1 tw:self-center tw:text-2xl"
        >
          →
        </span>
      </div>
      {source && (
        <form
          className="tw:my-6 tw:grid tw:gap-4 tw:rounded-2xl tw:border tw:border-solid tw:border-(--line) tw:p-5"
          onSubmit={(e) => {
            e.preventDefault();
            void apply(source);
          }}
        >
          <h3>
            {source.status === 'draft'
              ? 'Опубликовать версию ' + source.version + '?'
              : 'Черновик на основе версии ' + source.version}
          </h3>
          {source.status === 'draft' ? (
            <p>
              {published
                ? 'Версия ' + published.version + ' перейдёт в архив. '
                : ''}
              Задания публикуются отдельно. Проверьте их в банке заданий.
            </p>
          ) : (
            <>
              <label>
                Что изменится
                <input
                  className={formControl + ' tw:mt-2 tw:w-full'}
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                  placeholder="Комментарий к версии"
                />
              </label>
              <label>
                <input
                  type="checkbox"
                  checked={copy}
                  onChange={(e) => setCopy(e.target.checked)}
                />{' '}
                Скопировать задания
              </label>
            </>
          )}
          {error && <p role="alert">{error}</p>}
          <div className={row}>
            <button disabled={busy} className={primaryActionClass}>
              {busy
                ? 'Сохраняем…'
                : source.status === 'draft'
                  ? 'Опубликовать версию'
                  : 'Создать черновик'}
            </button>
            <button
              type="button"
              className={secondaryActionClass}
              disabled={busy}
              onClick={() => setSource(null)}
            >
              Отмена
            </button>
          </div>
        </form>
      )}
      <div className={row + ' tw:mb-4 tw:justify-between'}>
        <h3>История версий</h3>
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
      {versions.map((v) => (
        <div
          key={v.id}
          className="tw:flex tw:flex-wrap tw:items-center tw:gap-5 tw:border-0 tw:border-t tw:border-solid tw:border-(--line) tw:py-5"
        >
          <strong>Версия {v.version}</strong>
          <span className={subtle}>{labels[v.status] ?? v.status}</span>
          <span className="tw:min-w-0 tw:flex-1 tw:wrap-anywhere">
            {v.changelog || v.title}
          </span>
          {!working && v.status === 'archived' && (
            <button
              disabled={busy}
              className={secondaryActionClass}
              onClick={() => {
                choose(v);
                window.scrollTo({ top: 0, behavior: 'smooth' });
              }}
            >
              Создать копию
            </button>
          )}
        </div>
      ))}
    </section>
  );
}
