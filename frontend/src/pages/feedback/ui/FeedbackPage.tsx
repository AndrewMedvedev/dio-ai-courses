import { useEffect, useState } from 'react';
import { ApiError } from '@/shared/api';
import {
  fetchFeedbacks,
  type FeedbackPage as FeedbackPageResult,
} from '@/entities/feedback';
import { usePersistenceScope } from '@/entities/session';

const buttonClass =
  'tw:min-h-[44px] tw:rounded-full tw:border tw:border-solid tw:border-(--line) tw:bg-transparent tw:px-[16px] tw:text-[15px] tw:font-semibold tw:text-(--text) tw:cursor-pointer tw:hover:bg-(--surface) tw:disabled:opacity-50';
const inputClass =
  'tw:min-h-[44px] tw:rounded-[10px] tw:border tw:border-solid tw:border-(--line) tw:bg-(--panel-bg) tw:px-[12px] tw:text-[15px] tw:text-(--text)';
type Sort = 'created_at:desc' | 'created_at:asc';

function dayStart(value: string) {
  if (!value) return undefined;
  const [year, month, day] = value.split('-').map(Number);
  return new Date(year, month - 1, day).toISOString();
}

function dayEnd(value: string) {
  if (!value) return undefined;
  const [year, month, day] = value.split('-').map(Number);
  return new Date(year, month - 1, day + 1, 0, 0, 0, -1).toISOString();
}

export function FeedbackPage() {
  const scope = usePersistenceScope();

  const [rating, setRating] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [sort, setSort] = useState<Sort>('created_at:desc');
  const [page, setPage] = useState(1);
  const [result, setResult] = useState<FeedbackPageResult | null>(null);
  const [error, setError] = useState<'load' | 'denied' | null>(null);
  const [reload, setReload] = useState(0);
  const invalidRange = Boolean(dateFrom && dateTo && dateFrom > dateTo);

  useEffect(() => {
    setResult(null);
    setError(null);
  }, [scope]);

  useEffect(() => {
    if (invalidRange) {
      setResult(null);
      setError(null);
      return;
    }
    const controller = new AbortController();
    let active = true;
    setError(null);
    void fetchFeedbacks(
      {
        page,
        size: 20,
        rating: rating ? Number(rating) : undefined,
        createdAfter: dayStart(dateFrom),
        createdBefore: dayEnd(dateTo),
        sort,
      },
      controller.signal,
    )
      .then((response) => {
        if (active && !controller.signal.aborted) setResult(response);
      })
      .catch((cause: unknown) => {
        if (!active || controller.signal.aborted) return;
        setError(
          cause instanceof ApiError && cause.status === 403 ? 'denied' : 'load',
        );
        setResult(null);
      });
    return () => {
      active = false;
      controller.abort();
    };
  }, [dateFrom, dateTo, invalidRange, page, rating, reload, scope, sort]);

  function updateFilter(update: () => void) {
    setPage(1);
    setResult(null);
    update();
  }
  const hasNext =
    result?.has_next ??
    result?.hasNext ??
    (result ? page * (result.size ?? 20) < result.total : false);

  return (
    <section className="tw:w-full tw:text-(--text)">
      <h1 className="tw:m-0 tw:text-[clamp(1.5rem,3vw,2rem)] tw:leading-[1.3] tw:text-(--heading)">
        Отзывы о платформе
      </h1>
      <div className="tw:mt-[20px] tw:flex tw:flex-wrap tw:items-end tw:gap-[16px] tw:rounded-[16px] tw:border tw:border-solid tw:border-(--line) tw:bg-(--panel-bg) tw:p-[18px]">
        <label className="tw:grid tw:gap-[8px] tw:text-[14px] tw:text-(--muted)">
          Оценка
          <select
            aria-label="Оценка"
            className={`${inputClass} tw:min-w-[88px]`}
            value={rating}
            onChange={(event) =>
              updateFilter(() => setRating(event.target.value))
            }
          >
            <option value="">Все</option>
            {[1, 2, 3, 4, 5].map((value) => (
              <option key={value} value={value}>
                {value}
              </option>
            ))}
          </select>
        </label>
        <label className="tw:grid tw:gap-[8px] tw:text-[14px] tw:text-(--muted)">
          Дата от
          <input
            aria-label="Дата от"
            type="date"
            className={`${inputClass} tw:min-w-[148px]`}
            value={dateFrom}
            onChange={(event) =>
              updateFilter(() => setDateFrom(event.target.value))
            }
          />
        </label>
        <label className="tw:grid tw:gap-[8px] tw:text-[14px] tw:text-(--muted)">
          Дата до
          <input
            aria-label="Дата до"
            type="date"
            className={`${inputClass} tw:min-w-[148px]`}
            value={dateTo}
            onChange={(event) =>
              updateFilter(() => setDateTo(event.target.value))
            }
          />
        </label>
        <label className="tw:grid tw:gap-[8px] tw:text-[14px] tw:text-(--muted)">
          Сортировка
          <select
            aria-label="Сортировка"
            className={`${inputClass} tw:min-w-[170px]`}
            value={sort}
            onChange={(event) =>
              updateFilter(() => setSort(event.target.value as Sort))
            }
          >
            <option value="created_at:desc">Сначала новые</option>
            <option value="created_at:asc">Сначала старые</option>
          </select>
        </label>
        <button
          type="button"
          className={buttonClass}
          onClick={() => {
            const alreadyReset =
              rating === '' &&
              dateFrom === '' &&
              dateTo === '' &&
              sort === 'created_at:desc' &&
              page === 1;
            if (alreadyReset) return;
            setRating('');
            setDateFrom('');
            setDateTo('');
            setSort('created_at:desc');
            setPage(1);
            setResult(null);
          }}
        >
          Сбросить
        </button>
      </div>
      {invalidRange && (
        <p role="alert" className="tw:text-[14px]">
          Дата начала не может быть позже даты окончания.
        </p>
      )}
      {result && (
        <p className="tw:my-[16px] tw:text-[14px] tw:text-(--muted)">
          Найдено отзывов: {result.total}
        </p>
      )}
      {invalidRange ? null : error ? (
        <div
          role="alert"
          className="tw:mt-[20px] tw:rounded-[16px] tw:border tw:border-solid tw:border-(--line) tw:p-[20px]"
        >
          <p>
            {error === 'denied'
              ? 'Доступ к отзывам запрещён.'
              : 'Не удалось загрузить отзывы.'}
          </p>
          {error === 'load' && (
            <button
              type="button"
              className={buttonClass}
              onClick={() => setReload((value) => value + 1)}
            >
              Повторить
            </button>
          )}
        </div>
      ) : !result ? (
        <p role="status" className="tw:mt-[20px] tw:text-(--muted)">
          Загрузка отзывов…
        </p>
      ) : result.items.length === 0 ? (
        <p
          role="status"
          className="tw:mt-[20px] tw:rounded-[16px] tw:border tw:border-solid tw:border-(--line) tw:p-[24px] tw:text-(--muted)"
        >
          {rating || dateFrom || dateTo
            ? 'По заданным фильтрам отзывов нет.'
            : 'Отзывов пока нет.'}
        </p>
      ) : (
        <div className="tw:mt-[20px] tw:grid tw:gap-[12px]">
          {result.items.map((feedback) => (
            <article
              key={feedback.id}
              className="tw:min-w-0 tw:rounded-[16px] tw:border tw:border-solid tw:border-(--line) tw:bg-(--panel-bg) tw:p-[18px]"
            >
              <div className="tw:flex tw:flex-wrap tw:items-center tw:justify-between tw:gap-[8px]">
                <strong className="tw:min-w-0 tw:break-all">
                  {feedback.email}
                </strong>
                <time
                  className="tw:text-[12px] tw:text-(--muted)"
                  dateTime={feedback.createdAt}
                >
                  {new Intl.DateTimeFormat(undefined, {
                    dateStyle: 'medium',
                    timeStyle: 'short',
                  }).format(new Date(feedback.createdAt))}
                </time>
              </div>
              <p
                aria-label={`Оценка: ${feedback.rating} из 5`}
                className="tw:my-[12px] tw:text-[20px] tw:text-(--eyebrow)"
              >
                {'★'.repeat(Math.max(0, Math.min(5, feedback.rating)))}
                <span className="tw:text-(--line)">
                  {'★'.repeat(5 - Math.max(0, Math.min(5, feedback.rating)))}
                </span>
              </p>
              <details>
                <summary className="tw:cursor-pointer tw:text-[14px] tw:font-semibold">
                  Комментарий
                </summary>
                <p className="tw:mb-0 tw:whitespace-pre-wrap tw:[overflow-wrap:anywhere] tw:text-[14px] tw:leading-[1.6]">
                  {feedback.comment}
                </p>
              </details>
            </article>
          ))}
        </div>
      )}
      {!error && result && (page > 1 || hasNext) && (
        <div className="tw:mt-[16px] tw:flex tw:justify-between">
          <button
            type="button"
            className={buttonClass}
            disabled={page === 1}
            onClick={() => {
              setResult(null);
              setPage((value) => value - 1);
            }}
          >
            Предыдущая
          </button>
          <span className="tw:self-center tw:text-[13px] tw:text-(--muted)">
            Страница {page}
          </span>
          <button
            type="button"
            className={buttonClass}
            disabled={!hasNext}
            onClick={() => {
              setResult(null);
              setPage((value) => value + 1);
            }}
          >
            Следующая
          </button>
        </div>
      )}
    </section>
  );
}
