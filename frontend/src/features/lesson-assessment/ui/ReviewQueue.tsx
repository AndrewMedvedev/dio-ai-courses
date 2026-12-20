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
  ApiError,
  attachmentsApi,
  jsonRequest,
  requestJson,
  type RawApiRecord,
} from '@/shared/api';
import { usePermissionStore, useSessionStore } from '@/entities/session';
import { toText } from '@/shared/lib/text';

const key = (value: unknown) => encodeURIComponent(toText(value));
const row = 'tw:flex tw:flex-wrap tw:items-center tw:gap-[12px]';
const statuses: Record<string, string> = {
  submitted: 'Сдано',
  in_progress: 'В работе',
  expired: 'Срок истёк',
  cancelled: 'Отменена',
  completed: 'Готово',
  pending: 'Ожидает проверки',
  failed: 'Ошибка',
};
function status(value: unknown) {
  const code = toText(value).toLowerCase();
  return statuses[code] ?? (code || '—');
}
const results: Record<string, string> = {
  passed: 'Зачтено',
  needs_revision: 'Требует доработки',
  failed: 'Не зачтено',
};
const panel =
  'tw:grid tw:min-w-0 tw:gap-[16px] tw:rounded-[16px] tw:border tw:border-solid tw:border-(--line) tw:bg-(--panel-bg) tw:p-[20px]';
function isAI(g: RawApiRecord) {
  return toText(g.examinerType ?? g.examiner_type).toLowerCase() === 'ai';
}
function History({ grades, max }: { grades: RawApiRecord[]; max: number }) {
  const [filter, setFilter] = useState('Все');
  const user = useSessionStore((s) => s.user);
  const me = toText(user?.id || user?.user_id || user?.userId);
  function ownership(g: RawApiRecord) {
    const author = toText(g.examinerId ?? g.examiner_id);
    return author && me ? (author === me ? 'Мои' : 'Чужие') : '';
  }
  const ai = grades.filter(isAI);
  const teachers = grades.filter((g) => !isAI(g));
  const visible = teachers.filter(
    (g) => filter === 'Все' || ownership(g) === filter,
  );
  function card(g: RawApiRecord, i: number) {
    const date = new Date(toText(g.createdAt ?? g.created_at));
    const result = toText(g.result).toLowerCase();
    const author = toText(
      g.examinerName ?? g.examiner_name ?? g.examinerId ?? g.examiner_id,
    );
    return (
      <article
        key={toText(g.id) || i}
        className="tw:rounded-[12px] tw:bg-(--surface) tw:p-[16px]"
      >
        <div className={row + ' tw:justify-between'}>
          <strong>
            {isAI(g)
              ? 'AI'
              : ownership(g) === 'Мои'
                ? 'Вы'
                : author
                  ? 'Преподаватель · ' + author
                  : 'Преподаватель · автор не передан'}
          </strong>
          <small>
            {Number.isNaN(date.getTime())
              ? 'Дата не указана'
              : date.toLocaleString('ru-RU')}
          </small>
        </div>
        <p>
          {results[result] ?? (result || status(g.status))} ·{' '}
          {toText(g.score) || '—'} / {Number.isFinite(max) ? max : '—'}
        </p>
        <p className="tw:mb-0 tw:whitespace-pre-wrap">
          {toText(g.feedback) || 'Без комментария'}
        </p>
      </article>
    );
  }
  return (
    <>
      <p className="tw:m-0 tw:text-[14px] tw:text-(--muted)">
        Каждое ревью показано отдельно, без общей оценки.
      </p>{' '}
      <div className={row}>
        {['Все', 'Мои', 'Чужие'].map((f) => (
          <button
            type="button"
            key={f}
            aria-pressed={filter === f}
            className={
              (filter === f ? primaryActionClass : btn) +
              ' tw:min-w-[148px] tw:justify-center tw:rounded-full'
            }
            onClick={() => setFilter(f)}
          >
            {f}
          </button>
        ))}
        <small className="tw:text-(--muted)">
          Фильтр относится только к проверкам преподавателей.
        </small>
      </div>
      <section className={panel}>
        <h3 className="tw:m-0">AI-ревью · только чтение</h3>
        {ai.length ? ai.map(card) : 'AI-ревью пока нет.'}
      </section>
      <section className={panel}>
        <h3 className="tw:m-0">Проверки преподавателей</h3>
        {visible.length
          ? visible.map(card)
          : filter === 'Все'
            ? 'Проверок преподавателей пока нет.'
            : filter === 'Мои'
              ? 'Ваших проверок не найдено.'
              : 'Проверок других преподавателей не найдено.'}
        {teachers.some((g) => !ownership(g)) && (
          <small>
            Проверки без подтверждённого авторства видны только в разделе «Все».
          </small>
        )}
      </section>
    </>
  );
}
function Submission({
  name,
  unit,
  back,
  item,
  allowGrade,
  courseId,
  done,
}: {
  name: string;
  unit: string;
  back: () => void;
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
  const [retry, setRetry] = useState(0);
  const [uncertain, setUncertain] = useState(false);
  const [saving, setSaving] = useState(false);
  const [score, setScore] = useState('');
  const [result, setResult] = useState('');
  const [feedback, setFeedback] = useState('');
  const [tab, setTab] = useState<'overview' | 'history' | 'answer'>('overview');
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
  }, [item, courseId, path, retry]);
  const backButton = (
    <button
      type="button"
      disabled={saving}
      className={btn + ' tw:justify-self-start tw:rounded-full'}
      onClick={back}
    >
      ← К работам учащихся
    </button>
  );
  if (!data)
    return (
      <div>
        {backButton}
        <p role="status">{error || 'Загружаем работу…'}</p>
        {error && (
          <button
            className={btn}
            onClick={() => {
              setError('');
              setRetry((n) => n + 1);
            }}
          >
            Повторить
          </button>
        )}
      </div>
    );
  const content = asRecord(data.version.content),
    answers = asRecord(data.attempt.answers),
    rules = asRecord(data.version.rules);
  const questions = asRecords(content.questions);
  const file = toText(answers.stored_object_id ?? answers.storedObjectId);
  const max = Number(rules.maxScore ?? rules.max_score);
  const min = Number(rules.minScore ?? rules.min_score ?? rules.passing_score);
  const criteria = content.evaluationCriteria ?? content.evaluation_criteria;
  async function refresh() {
    setSaving(true);
    try {
      const refreshed = await requestJson(path + 'attempt/' + key(item.id), {
        cache: 'no-store',
      });
      setData(
        (current) =>
          current && { ...current, grades: asRecords(refreshed.items) },
      );
      setError(
        'История обновлена. Проверьте, появилось ли ваше ревью. Повторная отправка заблокирована.',
      );
    } catch {
      setError('Исход сохранения неизвестен. Не удалось обновить историю.');
    } finally {
      setSaving(false);
    }
  }
  async function submit() {
    if (
      !allowed ||
      saving ||
      uncertain ||
      !Number.isFinite(max) ||
      Number(score) < 0 ||
      !result ||
      score === '' ||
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
    } catch (reason) {
      if (
        reason instanceof ApiError &&
        reason.status &&
        reason.status >= 400 &&
        reason.status < 500 &&
        reason.status !== 408
      ) {
        setError(reason.userMessage || 'Не удалось сохранить ревью.');
        setSaving(false);
        return;
      }
      setUncertain(true);
      await refresh();
      setTab('history');
    }
  }
  return (
    <div className="tw:grid tw:gap-[24px] tw:text-(--text) tw:min-w-0 tw:wrap-anywhere tw:text-[14px]">
      <header>
        <h1 className="tw:mt-0 tw:mb-[12px] tw:text-[28px]">Проверка работы</h1>
        <p className="tw:m-0 tw:text-(--muted)">
          {name} · {toText(data.version.title)} · {unit}
        </p>
      </header>
      <div className={row + ' tw:justify-between'}>
        {backButton}
        <div
          className={
            row +
            ' tw:text-[12px] tw:font-semibold tw:[&>span]:rounded-full tw:[&>span]:bg-(--panel-bg) tw:[&>span]:px-[16px] tw:[&>span]:py-[10px]'
          }
        >
          <span>Попытка {toText(data.attempt.attempt) || '—'}</span>
          <span>{status(data.attempt.status)}</span>
          <span>Версия {toText(data.version.version) || '—'}</span>
        </div>
      </div>
      <div
        className="tw:grid tw:grid-cols-3 tw:gap-[12px] tw:max-700:grid-cols-1"
        role="tablist"
        aria-label="Разделы проверки работы"
      >
        {(
          [
            ['overview', '1. Общие сведения'],
            ['history', '2. История проверок'],
            ['answer', '3. Задание и ответ'],
          ] as const
        ).map(([id, label]) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={tab === id}
            className={`${tab === id ? primaryActionClass : btn} tw:w-full tw:justify-center tw:rounded-full`}
            onClick={() => setTab(id)}
          >
            {label}
          </button>
        ))}
      </div>
      {tab === 'overview' && (
        <section className="tw:grid tw:gap-[18px] tw:rounded-[16px] tw:border tw:border-solid tw:border-(--line) tw:bg-(--panel-bg) tw:p-[20px]">
          <h4 className="tw:m-0 tw:text-[18px]">Информация о работе</h4>
          <div className="tw:grid tw:grid-cols-3 tw:gap-[18px] tw:max-700:grid-cols-1">
            <div>
              <small className="tw:text-(--muted)">Учащийся</small>
              <p>{name}</p>
            </div>
            <div>
              <small className="tw:text-(--muted)">Задание</small>
              <p>{toText(data.version.title)}</p>
            </div>
            <div>
              <small className="tw:text-(--muted)">Попытка</small>
              <p>{toText(data.attempt.attempt) || '—'}</p>
            </div>
            <div>
              <small className="tw:text-(--muted)">Состояние попытки</small>
              <p>{status(data.attempt.status)}</p>
            </div>
            <div>
              <small className="tw:text-(--muted)">Версия задания</small>
              <p>{toText(data.version.version) || '—'}</p>
            </div>
            <div>
              <small className="tw:text-(--muted)">Максимальный балл</small>
              <p>{Number.isFinite(max) ? max : '—'}</p>
            </div>
          </div>
          <div className={row}>
            Раздел: {unit} · Проходной балл: {Number.isFinite(min) ? min : '—'}
          </div>
          Результат проверки указывается независимо от балла.
          <button
            className={btn + ' tw:justify-self-start'}
            onClick={() => setTab('answer')}
          >
            К заданию и ответу
          </button>
        </section>
      )}
      {tab === 'history' && <History grades={data.grades} max={max} />}
      {tab === 'answer' && (
        <div className="tw:grid tw:min-w-0 tw:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)] tw:items-start tw:gap-[24px] tw:max-1024:grid-cols-1">
          <section className={panel}>
            <h4 className="tw:m-0 tw:text-[18px]">Задание и ответ</h4>
            <p className="tw:m-0 tw:text-(--muted)">
              {toText(data.version.description)}
            </p>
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
              </>
            ) : !asRecords(answers.responses).length ? (
              <pre className="tw:m-0 tw:whitespace-pre-wrap">
                {JSON.stringify({ content, answers }, null, 2)}
              </pre>
            ) : (
              asRecords(answers.responses).map((response, i) => {
                const index = Number(
                  response.question_index ?? response.questionIndex,
                );
                const q = questions[index] ?? {};
                const options: unknown[] = Array.isArray(q.options)
                  ? q.options
                  : [];
                const answer =
                  response.text ??
                  options[
                    Number(response.option_index ?? response.optionIndex)
                  ];
                const expected =
                  q.expectedAnswer ??
                  q.expected_answer ??
                  options[Number(q.correctAnswer ?? q.correct_answer)];
                return (
                  <div
                    key={i}
                    className="tw:grid tw:gap-[14px] tw:border-0 tw:border-t tw:border-solid tw:border-(--line) tw:pt-[20px]"
                  >
                    {!questions[index] || answer === undefined ? (
                      <pre className="tw:whitespace-pre-wrap">
                        {JSON.stringify({ question: q, response }, null, 2)}
                      </pre>
                    ) : (
                      <>
                        <strong className="tw:text-[16px]">
                          {String(index + 1).padStart(2, '0')}. {toText(q.text)}
                        </strong>
                        <p className="tw:m-0 tw:whitespace-pre-wrap">
                          <small className="tw:mb-[8px] tw:block tw:font-semibold tw:text-(--muted) tw:uppercase">
                            Ответ учащегося
                          </small>{' '}
                          {toText(answer) || '—'}
                        </p>
                        <p className="tw:m-0 tw:rounded-[12px] tw:bg-(--surface) tw:p-[16px] tw:text-[13px] tw:whitespace-pre-wrap">
                          <small className="tw:mb-[8px] tw:block tw:font-semibold tw:text-(--muted) tw:uppercase">
                            Эталонный ответ
                          </small>{' '}
                          {toText(expected) || '—'}
                        </p>
                      </>
                    )}
                  </div>
                );
              })
            )}
            {Array.isArray(criteria) && criteria.length > 0 && (
              <div>
                <strong>Критерии оценки</strong>
                <ul>
                  {criteria.map((c, i) => (
                    <li key={i}>{toText(c)}</li>
                  ))}
                </ul>
              </div>
            )}
          </section>
          <aside className={panel}>
            <h3 className="tw:m-0">Ваша проверка</h3>
            <span>
              Максимум: {Number.isFinite(max) ? max : '—'} · Проходной балл:{' '}
              {Number.isFinite(min) ? min : '—'}
            </span>
            {!allowed ? (
              'Только просмотр. Нет права на проверку.'
            ) : toText(data.attempt.status).toLowerCase() !== 'submitted' ? (
              'Только просмотр. Попытка не сдана.'
            ) : !Number.isFinite(max) ? (
              'Не указан максимальный балл.'
            ) : (
              <form
                className="tw:grid tw:gap-[12px] tw:border-0 tw:border-t tw:border-solid tw:border-(--line) tw:pt-[16px]"
                onSubmit={(e) => {
                  e.preventDefault();
                  void submit();
                }}
              >
                <div className="tw:grid tw:min-w-0 tw:gap-[16px]">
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
                      <option value="needs_revision">Требует доработки</option>
                      <option value="failed">Не зачтено</option>
                    </select>
                  </label>
                </div>
                <label className={formLabel}>
                  Комментарий учащемуся
                  <textarea
                    className={field}
                    required
                    rows={5}
                    value={feedback}
                    onChange={(e) => setFeedback(e.target.value)}
                  />
                </label>
                <button
                  disabled={
                    saving || uncertain || !feedback.trim() || !result || !score
                  }
                  className={primaryActionClass + ' tw:justify-self-start'}
                  type="submit"
                >
                  {saving ? 'Сохраняем…' : 'Сохранить проверку'}
                </button>
                {result === 'passed' && score !== '' && Number(score) < min && (
                  <p role="status">
                    Балл ниже проходного. Вы всё равно можете зачесть работу.
                  </p>
                )}
                {result === 'needs_revision' && (
                  <p>Доработка не открывает эту попытку заново.</p>
                )}
              </form>
            )}
          </aside>
        </div>
      )}
      {error && <p role="alert">{error}</p>}
      {uncertain && (
        <button className={btn} disabled={saving} onClick={refresh}>
          Обновить список ревью
        </button>
      )}
    </div>
  );
}
export function ReviewQueue({
  courseId,
  allowGrade = true,
  unitNames = {},
  evaluationPolicy = '',
}: {
  courseId: string;
  allowGrade?: boolean;
  unitNames?: Record<string, string>;
  evaluationPolicy?: string;
}) {
  const canRead = usePermissionStore((s) =>
    s.hasPermission('assessment:read_review'),
  );

  const [queue, setQueue] = useState<'needsReview' | 'all'>('needsReview');
  const [selected, select] = useState('');
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);
  const [revision, reload] = useState(0);
  const [items, setItems] = useState<RawApiRecord[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [query, setQuery] = useState('');
  const [unitFilter, setUnitFilter] = useState('all');
  const [statusFilter, setStatusFilter] = useState('submitted');
  const [totals, setTotals] = useState<Partial<Record<typeof queue, number>>>(
    {},
  );
  const total = totals[queue];
  const manual = queue === 'needsReview';
  const policy = evaluationPolicy.toUpperCase();
  function switchQueue(next: typeof queue) {
    setQueue(next);
    setStatusFilter(next === 'all' ? 'all' : 'submitted');
    setPage(1);
    setNotice('');
  }

  const [details, setDetails] = useState<Record<string, RawApiRecord>>({});
  const [memberUserIds, setMemberUserIds] = useState<Record<string, string>>(
    {},
  );
  useEffect(() => {
    if (!canRead) return;
    const controller = new AbortController();
    setBusy(true);
    setError('');
    select('');
    void requestJson(
      '/attempts/courses/' +
        key(courseId) +
        (queue === 'needsReview' ? '?needsReview=true&page=' : '?page=') +
        page +
        '&size=10',
      { signal: controller.signal, cache: 'no-store' },
    )
      .then((data) => {
        if (controller.signal.aborted) return;
        setDetails({});
        const rows = asRecords(data.items);
        setItems(rows);
        const count = Number(
          asRecord(data.meta).total ?? data.total ?? rows.length,
        );
        setTotals((prev) => ({ ...prev, [queue]: count }));
        const last = Math.max(
          1,
          Number(asRecord(data.meta).pages ?? data.pages) ||
            Math.ceil(count / 10),
        );
        setPages(last);
        if (page > last) setPage(last);
      })
      .catch(() => {
        if (!controller.signal.aborted)
          setError('Не удалось загрузить список работ.');
      })
      .finally(() => {
        if (!controller.signal.aborted) setBusy(false);
      });
    return () => controller.abort();
  }, [courseId, canRead, page, revision, queue]);
  useEffect(() => {
    if (!canRead) return;
    const controller = new AbortController();
    void requestJson('/members/' + key(courseId) + '?size=100', {
      signal: controller.signal,
      cache: 'no-store',
    })
      .then((response) => {
        if (controller.signal.aborted) return;
        setMemberUserIds(
          Object.fromEntries(
            asRecords(response.items).map((member) => [
              toText(member.id),
              toText(member.userId),
            ]),
          ),
        );
      })
      .catch(() => {
        if (!controller.signal.aborted) setMemberUserIds({});
      });
    return () => controller.abort();
  }, [courseId, canRead]);
  useEffect(() => {
    if (!canRead) return;
    const controller = new AbortController();
    const signal = controller.signal;
    if (!items.length) {
      setDetails({});
      return () => controller.abort();
    }
    void Promise.all(
      items.map(async (item) => {
        const id = toText(item.id);
        const attemptId = key(id);
        const assignmentId = key(item.assignmentId);
        const versionId = key(item.versionId);
        const userId = memberUserIds[toText(item.memberId)];
        const paths = [
          '/attempts/' + attemptId + '/courses/' + key(courseId),
          '/assignments/' + assignmentId,
          '/assignments/' + assignmentId + '/versions/' + versionId,
          '/courses/' + key(courseId) + '/evaluations/attempt/' + attemptId,
        ];
        const [
          attemptData,
          assignmentData,
          versionData,
          evaluationData,
          userData,
        ] = await Promise.all([
          ...paths.map((path) =>
            requestJson(path, { signal, cache: 'no-store' }).catch(() => ({})),
          ),
          userId
            ? requestJson('/users/' + key(userId), {
                signal,
                cache: 'no-store',
              }).catch(() => ({}))
            : Promise.resolve({}),
        ]);
        const assignment = asRecord(assignmentData);
        const evaluations = asRecords(asRecord(evaluationData).items);
        return {
          id,
          value: {
            ...item,
            ...asRecord(attemptData),
            unitType: assignment.unitType,
            unitId: assignment.unitId,
            title: asRecord(versionData).title,
            fullName: asRecord(userData).fullName,
            username: asRecord(userData).username,
            evaluations: Array.isArray(asRecord(evaluationData).items)
              ? evaluations
              : null,
          },
        };
      }),
    ).then((result) => {
      if (signal.aborted) return;
      setDetails(
        Object.fromEntries(result.map(({ id, value }) => [id, value])),
      );
    });
    return () => controller.abort();
  }, [items, courseId, memberUserIds, canRead]);
  if (!canRead) return null;
  const opened = items.find((item) => toText(item.id) === selected);
  if (opened && selected) {
    const detail = details[selected] ?? opened;
    return (
      <Submission
        item={opened}
        name={
          toText(detail.fullName ?? detail.username) ||
          'Участник ' + toText(opened.memberId).slice(-8)
        }
        unit={unitNames[toText(detail.unitId)] || 'Раздел не указан'}
        back={() => select('')}
        courseId={courseId}
        allowGrade={allowGrade}
        done={() => {
          setNotice('Ревью сохранено. Прогресс учащегося не изменился.');
          select('');
          setTotals({});
          reload((n) => n + 1);
        }}
      />
    );
  }
  const pending = busy || items.some((item) => !details[toText(item.id)]);
  const visibleItems = items.filter((item) => {
    const value = query.trim().toLowerCase();
    const detail = details[toText(item.id)] ?? item;
    const textMatch =
      !value ||
      toText(detail.fullName ?? detail.username ?? item.memberId)
        .toLowerCase()
        .includes(value) ||
      toText(detail.title ?? item.assignmentId)
        .toLowerCase()
        .includes(value);
    const unitMatch =
      unitFilter === 'all' || toText(detail.unitId) === unitFilter;
    const currentStatus = toText(detail.status).toLowerCase();
    const statusMatch =
      manual || statusFilter === 'all' || currentStatus === statusFilter;
    return textMatch && unitMatch && statusMatch;
  });
  return (
    <section className="tw:grid tw:min-w-0 tw:gap-[24px] tw:text-(--heading)">
      <h1 className="tw:m-0 tw:text-[28px] tw:font-bold">Работы учащихся</h1>
      <div className={row} role="tablist" aria-label="Список попыток">
        <button
          type="button"
          role="tab"
          aria-selected={queue === 'needsReview'}
          className={`${queue === 'needsReview' ? primaryActionClass : btn} tw:min-w-[220px] tw:justify-center tw:rounded-full`}
          onClick={() => {
            switchQueue('needsReview');
          }}
        >
          {`Требуют проверки · ${totals.needsReview ?? '—'}`}
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={queue === 'all'}
          className={`${queue === 'all' ? primaryActionClass : btn} tw:min-w-[220px] tw:justify-center tw:rounded-full`}
          onClick={() => {
            switchQueue('all');
          }}
        >
          {`Все попытки · ${totals.all ?? '—'}`}
        </button>
      </div>
      {notice && <p role="status">{notice}</p>}
      <div className="tw:grid tw:min-w-0 tw:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)_minmax(0,1fr)] tw:[&_label]:min-w-0 tw:[&_label]:grid-cols-1 tw:[&_select]:cursor-pointer tw:[&_select]:truncate tw:gap-[12px] tw:max-1100:grid-cols-2 tw:max-700:grid-cols-1">
        <label className="tw:grid tw:gap-[6px] tw:text-[12px] tw:text-(--muted)">
          Учащийся или задание
          <input
            className="tw:box-border tw:w-full tw:min-w-0 tw:h-[44px]! tw:rounded-[10px] tw:border tw:border-solid tw:border-(--line) tw:bg-(--surface) tw:px-[12px] tw:text-[14px] tw:text-(--heading)"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Поиск по имени или названию"
          />
        </label>
        <label className="tw:grid tw:gap-[6px] tw:text-[13px] tw:text-(--muted)">
          Раздел
          <select
            className="tw:box-border tw:w-full tw:min-w-0 tw:h-[44px]! tw:rounded-[10px] tw:border tw:border-solid tw:border-(--line) tw:bg-(--surface) tw:px-[12px] tw:text-[14px] tw:text-(--heading)"
            value={unitFilter}
            onChange={(event) => setUnitFilter(event.target.value)}
          >
            <option value="all">Все разделы</option>
            {Object.entries(unitNames).map(([id, title]) => (
              <option key={id} value={id}>
                {title}
              </option>
            ))}
          </select>
        </label>
        <label className="tw:grid tw:gap-[6px] tw:text-[13px] tw:text-(--muted)">
          Состояние попытки
          <select
            className="tw:box-border tw:w-full tw:min-w-0 tw:h-[44px]! tw:rounded-[10px] tw:border tw:border-solid tw:border-(--line) tw:bg-(--surface) tw:px-[12px] tw:text-[14px] tw:text-(--heading)"
            value={statusFilter}
            onChange={(event) => {
              const status = event.target.value;
              if (manual && status !== 'submitted') switchQueue('all');
              setStatusFilter(status);
            }}
          >
            <option value="all">Любое состояние</option>
            <option value="submitted">Сдано</option>
            <option value="in_progress">В работе</option>
            <option value="expired">Срок истёк</option>
            <option value="cancelled">Отменена</option>
          </select>
        </label>
      </div>
      {error ? (
        <div role="alert">
          {error}{' '}
          <button className={btn} onClick={() => reload((n) => n + 1)}>
            Повторить
          </button>
        </div>
      ) : pending ? (
        <p role="status">Загружаем работы…</p>
      ) : !visibleItems.length ? (
        <div className={panel + ' tw:justify-items-center tw:text-center'}>
          {items.length ? (
            <>
              <strong>Ничего не найдено</strong>
              <button
                className={btn}
                onClick={() => {
                  setQuery('');
                  setUnitFilter('all');
                  setStatusFilter(manual ? 'submitted' : 'all');
                }}
              >
                Сбросить фильтры
              </button>
            </>
          ) : !manual ? (
            'Попыток пока нет.'
          ) : policy === 'AI_ONLY' ? (
            <>
              Ручная очередь не формируется.
              <button className={btn} onClick={() => switchQueue('all')}>
                Все попытки
              </button>
            </>
          ) : (
            'Все работы проверены. Новые сданные работы появятся здесь.'
          )}
        </div>
      ) : (
        <div className="tw:overflow-x-auto tw:rounded-[16px] tw:border tw:border-solid tw:border-(--line)">
          <table className="tw:w-full tw:min-w-[720px] tw:border-collapse tw:text-left tw:text-[13px]">
            <thead className="tw:bg-(--surface) tw:text-[12px] tw:text-(--muted)">
              <tr>
                {[
                  'Учащийся',
                  'Задание / раздел',
                  'Попытка',
                  'Состояние',
                  'AI-ревью',
                  'Преподаватель',
                ].map((title) => (
                  <th
                    key={title}
                    className="tw:border-0 tw:border-b tw:border-solid tw:border-(--line) tw:px-[16px] tw:py-[14px]"
                  >
                    {title}
                  </th>
                ))}
                <th className="tw:px-[12px] tw:py-[14px]">
                  <span className="tw:sr-only">Действия</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {visibleItems.map((item) => {
                const id = toText(item.id);
                const detail = details[id] ?? item;
                const evaluations = asRecords(detail.evaluations);
                const aiReview = evaluations.find(isAI);
                const teachers = evaluations.filter(
                  (g) =>
                    toText(g.examinerType ?? g.examiner_type).toLowerCase() ===
                    'teacher',
                );
                return (
                  <tr
                    key={id}
                    className="tw:border-0 tw:border-t tw:border-solid tw:border-(--line) tw:odd:bg-(--surface)"
                  >
                    <td className="tw:px-[16px] tw:py-[18px]">
                      {toText(detail.fullName ?? detail.username) ||
                        `Участник ${toText(item.memberId).slice(-8)}`}
                    </td>
                    <td className="tw:px-[16px] tw:py-[18px]">
                      {toText(detail.title) ||
                        `Задание ${toText(item.assignmentId).slice(-8)}`}
                      <small className="tw:block tw:mt-[4px] tw:text-(--muted)">
                        {unitNames[toText(detail.unitId)] ||
                          `Версия курса ${toText(item.courseVersion) || '—'}`}
                      </small>
                    </td>
                    <td className="tw:px-[16px] tw:py-[18px]">
                      {toText(detail.attempt) || '—'}
                    </td>
                    <td className="tw:px-[16px] tw:py-[18px]">
                      {status(detail.status)}
                    </td>
                    <td className="tw:px-[16px] tw:py-[18px]">
                      {!detail.evaluations
                        ? '—'
                        : aiReview
                          ? status(aiReview.status)
                          : 'Нет'}
                    </td>
                    <td className="tw:px-[16px] tw:py-[18px]">
                      {!detail.evaluations
                        ? '—'
                        : teachers.length
                          ? 'Есть · ' + teachers.length
                          : 'Нет'}
                    </td>
                    <td className="tw:px-[10px] tw:py-[18px]">
                      <button
                        className={btn}
                        type="button"
                        onClick={() => {
                          select(id);
                          setNotice('');
                        }}
                      >
                        Открыть
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      <div className={row + ' tw:mt-[12px]'}>
        {!pending && !error && total !== undefined && (
          <span>
            {items.length ? (page - 1) * 10 + 1 : 0}–
            {(page - 1) * 10 + items.length} из {total}
          </span>
        )}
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
            Вперёд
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
    </section>
  );
}
