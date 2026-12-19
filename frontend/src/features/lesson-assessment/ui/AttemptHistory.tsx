import { secondaryActionClass } from '@/shared/ui/form-controls';
import { useEffect, useState } from 'react';
import {
  asRecord,
  asRecords,
  requestJson,
  type RawApiRecord,
} from '@/shared/api';
import { toText } from '@/shared/lib/text';
import { getEvaluation } from '../api/assessment-api';

const labels: Record<string, string> = {
  in_progress: 'В работе',
  submitted: 'Отправлена',
  expired: 'Время истекло',
  cancelled: 'Отменена',
  passed: 'Зачтено',
  failed: 'Не зачтено',
  needs_revision: 'Нужна доработка',
};
export function AttemptHistory({
  courseId,
  lessonId,
  kind,
}: {
  courseId: string;
  lessonId: string;
  kind: 'test' | 'practice';
}) {
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<RawApiRecord[]>([]);
  const [page, setPage] = useState(1);
  const [more, setMore] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [selected, select] = useState('');
  const [detail, setDetail] = useState('');
  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    const signal = controller.signal;
    setBusy(true);
    setError('');
    setItems([]);
    select('');
    void requestJson(
      '/attempts/my/unit/' +
        encodeURIComponent(lessonId) +
        '/unit-type/lesson/type/' +
        kind +
        '?page=' +
        page +
        '&size=10',
      { signal, cache: 'no-store' },
    )
      .then((data) => {
        if (signal.aborted) return;
        setItems(asRecords(data.items));
        setMore(
          Boolean(
            asRecord(data.meta).has_next ??
            data.hasNext ??
            Number(data.pages) > page,
          ),
        );
      })
      .catch(() => {
        if (!signal.aborted) setError('Не удалось загрузить историю попыток.');
      })
      .finally(() => {
        if (!signal.aborted) setBusy(false);
      });
    return () => controller.abort();
  }, [open, lessonId, kind, page]);
  useEffect(() => {
    if (!open || !selected) return;
    const controller = new AbortController();
    const signal = controller.signal;
    setDetail('Загружаем результат…');
    async function load() {
      const attempt = await requestJson(
        '/attempts/' +
          encodeURIComponent(selected) +
          '/my/courses/' +
          encodeURIComponent(courseId),
        { signal, cache: 'no-store' },
      );
      const status = toText(attempt.status);
      const grade =
        status === 'submitted'
          ? await getEvaluation(courseId, selected, signal)
          : null;
      if (signal.aborted) return;
      const expires =
        attempt.expiresAt && status === 'in_progress'
          ? 'Срок сдачи — ' +
            new Date(toText(attempt.expiresAt)).toLocaleString('ru-RU')
          : '';
      setDetail(
        [
          !grade && status === 'submitted'
            ? 'Ожидает проверки'
            : (labels[grade?.result ?? status] ?? status),
          expires,
          grade?.score != null ? 'Баллы — ' + grade.score : '',
          grade?.ai_feedback,
        ]
          .filter(Boolean)
          .join('\n'),
      );
    }
    void load().catch(() => {
      if (!signal.aborted) setDetail('Не удалось загрузить результат.');
    });
    return () => controller.abort();
  }, [selected, courseId, open]);
  return (
    <details
      onToggle={(e) => setOpen(e.currentTarget.open)}
      className="tw:mt-[16px] tw:text-(--heading) tw:text-[15px] tw:rounded-[16px] tw:bg-(--panel-bg) tw:p-[18px]"
    >
      <summary className="tw:cursor-pointer tw:font-semibold">
        История попыток
      </summary>
      {busy ? (
        <p role="status">Загружаем…</p>
      ) : error ? (
        <p role="alert">{error}</p>
      ) : items.length === 0 ? (
        <p>Попыток пока нет.</p>
      ) : (
        items.map((item) => {
          const id = toText(item.id);
          return (
            <div
              key={id}
              className="tw:mt-[12px] tw:pt-[12px] tw:border-0 tw:border-t tw:border-solid tw:border-(--line)"
            >
              <button
                className="tw:cursor-pointer tw:p-0 tw:border-0 tw:bg-transparent tw:text-(--heading) tw:flex tw:flex-wrap tw:w-full tw:text-left tw:justify-between tw:gap-[12px]"
                type="button"
                aria-expanded={selected === id}
                onClick={() => select(id === selected ? '' : id)}
              >
                <span>
                  № {toText(item.attempt)} · {toText(item.title)}
                </span>
                <span>
                  {labels[toText(item.status)] ?? toText(item.status)} ·{' '}
                  {selected === id ? 'Скрыть' : 'Подробнее'}
                </span>
              </button>
              {selected === id && (
                <p
                  role="status"
                  className="tw:whitespace-pre-wrap tw:wrap-anywhere"
                >
                  {detail}
                </p>
              )}
            </div>
          );
        })
      )}
      {!busy && !error && (
        <div className="tw:flex tw:gap-[10px]">
          {page > 1 && (
            <button
              type="button"
              className={secondaryActionClass}
              onClick={() => setPage(page - 1)}
            >
              Назад
            </button>
          )}
          {more && (
            <button
              type="button"
              className={secondaryActionClass}
              onClick={() => setPage(page + 1)}
            >
              Дальше
            </button>
          )}
        </div>
      )}
    </details>
  );
}
