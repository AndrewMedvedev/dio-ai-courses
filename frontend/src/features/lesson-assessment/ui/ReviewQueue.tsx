import {
  formControl as field,
  formLabel,
  formSelect,
  secondaryActionClass as btn,
  primaryActionClass,
} from '@/shared/ui/form-controls';
import { useEffect, useState } from 'react';
import {
  asRecord,
  asRecords,
  attachmentsApi,
  jsonRequest,
  requestJson,
  type RawApiRecord,
} from '@/shared/api';
import { usePermissionStore } from '@/entities/session';
import { toText } from '@/shared/lib/text';

const key = (value: unknown) => encodeURIComponent(toText(value));
const row = 'tw:flex tw:flex-wrap tw:items-center tw:gap-[12px]';
function Submission({
  item,
  allowGrade,
  courseId,
  done,
}: {
  item: RawApiRecord;
  allowGrade: boolean;
  courseId: string;
  done: () => void;
}) {
  const [data, setData] = useState<{
    attempt: RawApiRecord;
    version: RawApiRecord;
    grades: RawApiRecord[];
  } | null>(null);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const [score, setScore] = useState('');
  const [result, setResult] = useState('');
  const [feedback, setFeedback] = useState('');
  const allowed = usePermissionStore(
    (s) => allowGrade && s.hasPermission('assessment:review'),
  );
  const path = '/courses/' + key(courseId) + '/evaluations/';
  useEffect(() => {
    const controller = new AbortController();
    const signal = controller.signal;
    async function load() {
      const [attempt, version, grades] = await Promise.all([
        requestJson('/attempts/' + key(item.id) + '/courses/' + key(courseId), {
          signal,
        }),
        requestJson(
          '/assignments/' +
            key(item.assignmentId) +
            '/versions/' +
            key(item.versionId),
          { signal },
        ),
        requestJson(path + 'attempt/' + key(item.id), { signal }),
      ]);
      if (!signal.aborted)
        setData({ attempt, version, grades: asRecords(grades.items) });
    }
    void load().catch(() => {
      if (!signal.aborted)
        setError('Не удалось получить ответы и условия задания.');
    });
    return () => controller.abort();
  }, [item, courseId, path]);
  if (!data) return <p role="status">{error || 'Загружаем работу…'}</p>;
  const content = asRecord(data.version.content),
    answers = asRecord(data.attempt.answers),
    rules = asRecord(data.version.rules);
  const questions = asRecords(content.questions);
  const file = toText(answers.stored_object_id ?? answers.storedObjectId);
  const max = Number(rules.maxScore ?? rules.max_score);
  async function submit() {
    if (
      !allowed ||
      saving ||
      !result ||
      !score ||
      !feedback.trim() ||
      Number(score) > max
    )
      return;
    setSaving(true);
    setError('');
    try {
      await jsonRequest(path + key(item.id), 'POST', {
        result,
        score: Number(score),
        feedback: feedback.trim(),
      });
      done();
    } catch {
      setSaving(false);
      setError('Оценка не сохранена. Проверьте баллы и обновите список работ.');
    }
  }
  return (
    <div className="tw:grid tw:gap-[14px] tw:min-w-0 tw:wrap-anywhere tw:py-[16px]">
      <h3>{toText(data.version.title)}</h3>
      <p>{toText(data.version.description)}</p>
      {file ? (
        <>
          <p>{toText(content.instructions)}</p>
          <ol>
            {Array.isArray(content.tasks) &&
              content.tasks.map((t, i) => <li key={i}>{toText(t)}</li>)}
          </ol>
          <button
            type="button"
            className={btn}
            onClick={() =>
              void attachmentsApi
                .downloadAttachment(file)
                .catch(() => setError('Не удалось скачать решение.'))
            }
          >
            Скачать решение
          </button>
          {Array.isArray(content.evaluationCriteria) && (
            <ul>
              {content.evaluationCriteria.map((c, i) => (
                <li key={i}>{toText(c)}</li>
              ))}
            </ul>
          )}
        </>
      ) : (
        asRecords(answers.responses).map((response, i) => {
          const index = Number(
            response.question_index ?? response.questionIndex,
          );
          const q = questions[index] ?? {};
          const options: unknown[] = Array.isArray(q.options) ? q.options : [];
          const answer =
            response.text ??
            options[Number(response.option_index ?? response.optionIndex)];
          const expected =
            q.expectedAnswer ??
            q.expected_answer ??
            options[Number(q.correctAnswer ?? q.correct_answer)];
          return (
            <div
              key={i}
              className="tw:p-[16px] tw:rounded-[14px] tw:bg-(--surface)"
            >
              <strong>
                {index + 1}. {toText(q.text)}
              </strong>
              <p className="tw:whitespace-pre-wrap">{toText(answer)}</p>
              <p className="tw:text-(--muted)">Эталон — {toText(expected)}</p>
            </div>
          );
        })
      )}
      {data.grades.map((g) => (
        <p key={toText(g.id)}>
          Предыдущая проверка · {toText(g.score)} баллов · {toText(g.feedback)}
        </p>
      ))}
      {allowed && data.attempt.status === 'submitted' && (
        <form
          className="tw:grid tw:gap-[12px]"
          onSubmit={(e) => {
            e.preventDefault();
            void submit();
          }}
        >
          <div className={row}>
            <label className={formLabel}>
              Баллы из {max}
              <input
                type="number"
                step="any"
                min={0}
                required
                max={max}
                className={field}
                value={score}
                onChange={(e) => setScore(e.target.value)}
              />
            </label>
            <label className={formLabel}>
              Результат
              <select
                required
                className={formSelect}
                value={result}
                onChange={(e) => setResult(e.target.value)}
              >
                <option value="" disabled>
                  Выберите итог
                </option>
                <option value="passed">Зачтено</option>
                <option value="needs_revision">На доработку</option>
                <option value="failed">Не зачтено</option>
              </select>
            </label>
          </div>
          <label className={formLabel}>
            Комментарий студенту
            <textarea
              className={field}
              required
              rows={3}
              value={feedback}
              onChange={(e) => setFeedback(e.target.value)}
            />
          </label>
          <button
            disabled={saving || !feedback.trim() || !Number.isFinite(max)}
            className={primaryActionClass + ' tw:justify-self-start'}
            type="submit"
          >
            {saving ? 'Сохраняем…' : 'Отправить оценку'}
          </button>
        </form>
      )}
      {error && <p role="alert">{error}</p>}
    </div>
  );
}
export function ReviewQueue({
  courseId,
  allowGrade = true,
}: {
  courseId: string;
  allowGrade?: boolean;
}) {
  const canRead = usePermissionStore((s) =>
    s.hasPermission('assessment:read_review'),
  );
  const [open, setOpen] = useState(false);
  const [selected, select] = useState('');
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);
  const [revision, reload] = useState(0);
  const [items, setItems] = useState<RawApiRecord[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  useEffect(() => {
    if (!open || !canRead) return;
    const controller = new AbortController();
    setBusy(true);
    setError('');
    select('');
    void requestJson(
      '/attempts/courses/' +
        key(courseId) +
        '?needs_review=true&page=' +
        page +
        '&size=10',
      { signal: controller.signal, cache: 'no-store' },
    )
      .then((data) => {
        if (controller.signal.aborted) return;
        setItems(asRecords(data.items));
        setPages(
          Math.max(
            1,
            Number(asRecord(data.meta).pages ?? data.pages) ||
              Math.ceil(Number(data.total || 0) / 10),
          ),
        );
      })
      .catch(() => {
        if (!controller.signal.aborted)
          setError('Не удалось загрузить список работ.');
      })
      .finally(() => {
        if (!controller.signal.aborted) setBusy(false);
      });
    return () => controller.abort();
  }, [courseId, open, canRead, page, revision]);
  if (!canRead) return null;
  return (
    <details
      onToggle={(e) => setOpen(e.currentTarget.open)}
      className="tw:mb-[18px] tw:p-[20px] tw:bg-(--panel-bg) tw:rounded-[16px] tw:text-(--heading)"
    >
      <summary className="tw:font-semibold tw:cursor-pointer">
        Работы на проверку
      </summary>
      {notice && <p role="status">{notice}</p>}
      {busy ? (
        <p>Загружаем работы…</p>
      ) : error ? (
        <p role="alert">{error}</p>
      ) : !items.length ? (
        <p>На этой странице нет работ для проверки.</p>
      ) : (
        items.map((item, i) => {
          const id = toText(item.id);
          return (
            <div
              className="tw:py-[12px] tw:border-0 tw:border-b tw:border-solid tw:border-(--line)"
              key={id}
            >
              <button
                className={btn}
                type="button"
                aria-expanded={selected === id}
                onClick={() => select(id === selected ? '' : id)}
              >
                Работа {(page - 1) * 10 + i + 1} · Версия курса{' '}
                {toText(item.courseVersion)} · Участник{' '}
                {toText(item.memberId).slice(-8)}
              </button>
              {open && selected === id && (
                <Submission
                  allowGrade={allowGrade}
                  item={item}
                  courseId={courseId}
                  done={() => {
                    setNotice('Оценка отправлена.');
                    select('');
                    setPage(1);
                    reload((n) => n + 1);
                  }}
                />
              )}
            </div>
          );
        })
      )}
      <div className={row + ' tw:mt-[12px]'}>
        {page > 1 && (
          <button
            type="button"
            className={btn}
            onClick={() => setPage(page - 1)}
          >
            Назад
          </button>
        )}
        {page < pages && (
          <button
            type="button"
            className={btn}
            onClick={() => setPage(page + 1)}
          >
            Дальше
          </button>
        )}
        <button
          type="button"
          disabled={busy}
          className={btn}
          onClick={() => reload((n) => n + 1)}
        >
          Обновить
        </button>
      </div>
    </details>
  );
}
