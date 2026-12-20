import {
  formControl as field,
  formLabel,
  formSelect,
  secondaryActionClass as btn,
  primaryActionClass,
} from '@/shared/ui/form-controls';
import { useEffect, useRef, useState } from 'react';
import {
  asRecord,
  asRecords,
  ApiError,
  attachmentsApi,
  jsonRequest,
  requestJson,
  type RawApiRecord,
} from '@/shared/api';
import { usePermissionStore } from '@/entities/session';
import { toText } from '@/shared/lib/text';
import {
  getEvaluationById,
  listAttemptEvaluations,
  listCourseAttempts,
  updateEvaluation,
  type ReadAttemptBasicInfoDTO,
  type UpdateEvaluationRequest,
} from '../api/assessment-api';
import type { EvaluationOutcome, EvaluationResponse } from '../model/types';

const key = (value: unknown) => encodeURIComponent(toText(value));
const row = 'tw:flex tw:flex-wrap tw:items-center tw:gap-[12px]';
function requestFailureMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 403) return 'Нет доступа к дополнительным данным.';
    if (error.status === 404) return 'Дополнительные данные больше недоступны.';
    if (error.status && error.status >= 500)
      return 'Временная ошибка загрузки дополнительных данных.';
  }
  return error instanceof DOMException && error.name === 'AbortError'
    ? ''
    : 'Не удалось загрузить дополнительные данные.';
}
const statuses: Record<string, string> = {
  submitted: 'Сдано',
  in_progress: 'В работе',
  expired: 'Срок истёк',
  cancelled: 'Отменена',
  completed: 'Готово',
  pending: 'Ожидает проверки',
  failed: 'Ошибка',
};
function unitLabel(item: RawApiRecord, unitNames: Record<string, string>) {
  const unitId = toText(item.unitId);
  const knownName = unitNames[unitId];
  if (knownName) return knownName;
  const type =
    item.unitType === 'lesson'
      ? 'Урок'
      : item.unitType === 'module'
        ? 'Модуль'
        : 'Весь курс';
  const version = toText(item.courseVersion);
  return version ? `${type} · версия курса ${version}` : type;
}
function status(value: unknown) {
  const code = toText(value).toLowerCase();
  return statuses[code] ?? (code || '—');
}
const results: Record<string, string> = {
  passed: 'Зачтено',
  needs_revision: 'Требует доработки',
  failed: 'Не зачтено',
};
function isEvaluationOutcome(value: string): value is EvaluationOutcome {
  return value === 'passed' || value === 'failed' || value === 'needs_revision';
}
const panel =
  'tw:grid tw:min-w-0 tw:gap-[16px] tw:rounded-[16px] tw:border tw:border-solid tw:border-(--line) tw:bg-(--panel-bg) tw:p-[20px]';
type ReviewQueueDetail = RawApiRecord & {
  evaluations?: EvaluationResponse[] | null;
};
function isAI(g: EvaluationResponse) {
  return g.examinerType === 'ai';
}
function updateConfirmed(
  actual: EvaluationResponse,
  expected: UpdateEvaluationRequest,
) {
  return (
    (expected.result === undefined || actual.result === expected.result) &&
    (expected.score === undefined || actual.score === expected.score) &&
    (expected.feedback === undefined || actual.feedback === expected.feedback)
  );
}
function History({
  grades,
  max,
  courseId,
}: {
  grades: EvaluationResponse[];
  max: number;
  courseId: string;
}) {
  const [details, setDetails] = useState<Record<string, EvaluationResponse>>(
    {},
  );
  const [loadingId, setLoadingId] = useState('');
  const [detailError, setDetailError] = useState('');
  const [detailErrorId, setDetailErrorId] = useState('');
  const detailRequest = useRef<AbortController | null>(null);
  useEffect(() => () => detailRequest.current?.abort(), []);
  const ai = grades.filter(isAI);
  const teachers = grades.filter((g) => !isAI(g));
  async function showDetails(g: EvaluationResponse) {
    if (details[g.id] || loadingId) return;
    const controller = new AbortController();
    detailRequest.current = controller;
    setLoadingId(g.id);
    setDetailError('');
    setDetailErrorId('');
    try {
      const current = await getEvaluationById(
        courseId,
        g.id,
        controller.signal,
      );
      if (controller.signal.aborted) return;
      if (current.id !== g.id) {
        setDetailErrorId(g.id);
        setDetailError(
          'Сервер вернул другую оценку. Повторите получение данных.',
        );
        return;
      }
      setDetails((existing) => ({ ...existing, [g.id]: current }));
    } catch (reason) {
      if (!controller.signal.aborted) {
        setDetailErrorId(g.id);
        setDetailError(
          reason instanceof ApiError
            ? reason.userMessage
            : 'Не удалось загрузить оценку.',
        );
      }
    } finally {
      if (!controller.signal.aborted) setLoadingId('');
    }
  }
  function card(g: EvaluationResponse, i: number) {
    const shown = details[g.id] ?? g;
    const date =
      shown.completedAt === null ? null : new Date(shown.completedAt);
    const result = toText(shown.result).toLowerCase();
    return (
      <article
        key={toText(g.id) || i}
        className="tw:rounded-[12px] tw:bg-(--surface) tw:p-[16px]"
      >
        <div className={row + ' tw:justify-between'}>
          <strong>
            {shown.canEdit
              ? 'Ваша оценка'
              : isAI(shown)
                ? 'ИИ'
                : 'Преподаватель'}
          </strong>
          <small>
            {!date || Number.isNaN(date.getTime())
              ? 'Дата не указана'
              : date.toLocaleString('ru-RU')}
          </small>
        </div>
        <p>
          {results[result] ?? (result || status(g.status))} ·{' '}
          {toText(shown.score) || '—'} / {Number.isFinite(max) ? max : '—'}
        </p>
        <p className="tw:mb-0 tw:whitespace-pre-wrap">
          {toText(shown.feedback) || 'Без комментария'}
        </p>
        <p>Статус: {status(shown.status)}</p>
        {details[g.id] ? (
          <span>Подробности загружены</span>
        ) : (
          <button
            type="button"
            className={btn}
            disabled={Boolean(loadingId)}
            onClick={() => void showDetails(g)}
          >
            {loadingId === g.id ? 'Загружаем…' : 'Актуальные подробности'}
          </button>
        )}
        {detailError && detailErrorId === g.id && (
          <p role="alert">
            {detailError}{' '}
            <button
              type="button"
              className={btn}
              onClick={() => void showDetails(g)}
            >
              Повторить
            </button>
          </p>
        )}
      </article>
    );
  }
  return (
    <>
      <p className="tw:m-0 tw:text-[14px] tw:text-(--muted)">
        Каждое ревью показано отдельно, без общей оценки.
      </p>{' '}
      <section className={panel}>
        <h3 className="tw:m-0">AI-ревью · только чтение</h3>
        {ai.length ? ai.map(card) : 'AI-ревью пока нет.'}
      </section>
      <section className={panel}>
        <h3 className="tw:m-0">Проверки преподавателей</h3>
        {teachers.length
          ? teachers.map(card)
          : 'Проверок преподавателей пока нет.'}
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
  evaluationPolicy,
  policyVersionId,
  done,
  updated,
}: {
  name: string;
  unit: string;
  back: () => void;
  item: RawApiRecord;
  allowGrade: boolean;
  courseId: string;
  evaluationPolicy: string;
  policyVersionId: string;
  done: () => void;
  updated: (evaluation: EvaluationResponse) => void;
}) {
  const [data, setData] = useState<{
    attempt: RawApiRecord;
    version: RawApiRecord;
    grades: EvaluationResponse[];
    gradesError: string;
  } | null>(null);
  const [error, setError] = useState('');
  const [retry, setRetry] = useState(0);
  const [uncertain, setUncertain] = useState(false);
  const [needsReconcile, setNeedsReconcile] = useState(false);
  const [saving, setSaving] = useState(false);
  const savingRef = useRef(false);
  const [score, setScore] = useState('');
  const [result, setResult] = useState<EvaluationOutcome | ''>('');
  const [feedback, setFeedback] = useState('');
  const [editing, setEditing] = useState<EvaluationResponse | null>(null);
  const [conflictDraft, setConflictDraft] =
    useState<UpdateEvaluationRequest | null>(null);
  const [readOnlyExisting, setReadOnlyExisting] = useState(false);
  const [tab, setTab] = useState<'overview' | 'history' | 'answer'>('overview');
  const allowed = usePermissionStore(
    (s) => allowGrade && s.hasPermission('assessment:review'),
  );
  const path = '/courses/' + key(courseId) + '/evaluations/';
  const policyMatchesAttempt = Boolean(
    policyVersionId && toText(item.courseVersionId) === policyVersionId,
  );
  const confirmedPolicy = policyMatchesAttempt
    ? evaluationPolicy.toUpperCase()
    : '';
  const hybridReady =
    data?.grades.some(
      (evaluation) =>
        evaluation.examinerType === 'ai' && evaluation.status === 'completed',
    ) ?? false;
  const policyAllowsManual =
    confirmedPolicy !== 'AI_ONLY' &&
    (confirmedPolicy !== 'HYBRID' || hybridReady);
  const editController = useRef<AbortController | null>(null);
  const pendingUpdate = useRef<{
    evaluationId: string;
    previous: EvaluationResponse;
    expected: UpdateEvaluationRequest;
  } | null>(null);
  useEffect(() => () => editController.current?.abort(), [item.id]);
  useEffect(() => {
    const controller = new AbortController();
    const signal = controller.signal;
    async function load() {
      const [attemptResult, versionResult, gradesResult] =
        await Promise.allSettled([
          requestJson(
            '/attempts/' + key(item.id) + '/courses/' + key(courseId),
            {
              signal,
            },
          ),
          requestJson(
            '/assignments/' +
              key(item.assignmentId) +
              '/versions/' +
              key(item.versionId),
            { signal },
          ),
          listAttemptEvaluations(courseId, toText(item.id), 'teacher', signal),
        ]);
      if (signal.aborted) return;
      if (attemptResult.status === 'rejected') {
        setError(requestFailureMessage(attemptResult.reason));
        return;
      }
      if (versionResult.status === 'rejected') {
        setError(requestFailureMessage(versionResult.reason));
        return;
      }
      setData({
        attempt: attemptResult.value,
        version: versionResult.value,
        grades: gradesResult.status === 'fulfilled' ? gradesResult.value : [],
        gradesError:
          gradesResult.status === 'rejected'
            ? requestFailureMessage(gradesResult.reason)
            : '',
      });
    }
    void load().catch((reason: unknown) => {
      if (!signal.aborted) setError(requestFailureMessage(reason));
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
      const refreshed = await listAttemptEvaluations(
        courseId,
        toText(item.id),
        'teacher',
        new AbortController().signal,
      );
      setData(
        (current) =>
          current && { ...current, grades: refreshed, gradesError: '' },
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
  async function beginEdit(evaluation: EvaluationResponse) {
    if (
      !allowed ||
      evaluation.canEdit !== true ||
      savingRef.current ||
      toText(data?.attempt.status).toLowerCase() !== 'submitted' ||
      !policyAllowsManual
    )
      return;
    editController.current?.abort();
    const controller = new AbortController();
    editController.current = controller;
    setError('');
    setSaving(true);
    try {
      const current = await getEvaluationById(
        courseId,
        evaluation.id,
        controller.signal,
      );
      if (controller.signal.aborted) return;
      if (current.id !== evaluation.id) {
        setError('Сервер вернул другую оценку. Повторите получение данных.');
        return;
      }
      if (
        !current.canEdit ||
        !allowed ||
        toText(data?.attempt.status).toLowerCase() !== 'submitted' ||
        !policyAllowsManual
      ) {
        if (!current.canEdit) setReadOnlyExisting(true);
        setError(
          'Оценку нельзя редактировать: изменились права или условия проверки.',
        );
        return;
      }
      setReadOnlyExisting(false);
      setData((existing) =>
        existing
          ? {
              ...existing,
              grades: existing.grades.map((grade) =>
                grade.id === current.id ? current : grade,
              ),
            }
          : existing,
      );
      updated(current);
      setEditing(current);
      setConflictDraft(null);
      setScore(String(current.score));
      setResult(current.result);
      setFeedback(current.feedback);
    } catch (reason) {
      if (!controller.signal.aborted)
        setError(
          reason instanceof ApiError
            ? reason.userMessage
            : 'Не удалось получить актуальную оценку.',
        );
    } finally {
      if (!controller.signal.aborted) setSaving(false);
    }
  }
  async function reconcileUpdate(
    evaluationId: string,
    previous: EvaluationResponse,
    expected: UpdateEvaluationRequest,
  ) {
    try {
      const actual = await getEvaluationById(courseId, evaluationId);
      if (actual.id !== evaluationId) {
        setNeedsReconcile(true);
        setError('Сервер вернул другую оценку. Повторите сверку.');
        return;
      }
      pendingUpdate.current = null;
      setData((current) =>
        current
          ? {
              ...current,
              grades: current.grades.map((grade) =>
                grade.id === actual.id ? actual : grade,
              ),
            }
          : current,
      );
      updated(actual);
      if (!actual.canEdit) {
        setConflictDraft(null);
        setReadOnlyExisting(true);
        setEditing(null);
        setNeedsReconcile(false);
        setError(
          'Оценка больше недоступна для редактирования. Данные обновлены.',
        );
        return;
      }
      setReadOnlyExisting(false);
      setNeedsReconcile(false);
      if (updateConfirmed(actual, expected)) {
        setConflictDraft(null);
        setEditing(null);
        setError('Изменения подтверждены сервером.');
        return;
      }
      const conflicts: UpdateEvaluationRequest = {};
      const resultDraft =
        expected.result !== undefined && actual.result === previous.result
          ? expected.result
          : actual.result;
      const scoreDraft =
        expected.score !== undefined && actual.score === previous.score
          ? expected.score
          : actual.score;
      const feedbackDraft =
        expected.feedback !== undefined && actual.feedback === previous.feedback
          ? expected.feedback
          : actual.feedback;
      if (
        expected.result !== undefined &&
        actual.result !== previous.result &&
        actual.result !== expected.result
      )
        conflicts.result = expected.result;
      if (
        expected.score !== undefined &&
        actual.score !== previous.score &&
        actual.score !== expected.score
      )
        conflicts.score = expected.score;
      if (
        expected.feedback !== undefined &&
        actual.feedback !== previous.feedback &&
        actual.feedback !== expected.feedback
      )
        conflicts.feedback = expected.feedback;
      setResult(resultDraft);
      setScore(String(scoreDraft));
      setFeedback(feedbackDraft);
      setConflictDraft(Object.keys(conflicts).length ? conflicts : null);
      setEditing(actual);
      setError(
        Object.keys(conflicts).length
          ? 'Оценка изменилась на сервере в том же поле. В форме показано серверное значение; примените черновик явно, если хотите заменить его.'
          : 'Изменения не подтверждены. Черновик сохранён; повторное сохранение доступно после проверки.',
      );
    } catch (reason) {
      setNeedsReconcile(true);
      setError(
        reason instanceof ApiError
          ? reason.userMessage
          : 'Не удалось сверить оценку. Повторите сверку перед отправкой.',
      );
    }
  }
  async function retryReconcile() {
    const pending = pendingUpdate.current;
    if (!pending || savingRef.current) return;
    savingRef.current = true;
    setSaving(true);
    await reconcileUpdate(
      pending.evaluationId,
      pending.previous,
      pending.expected,
    );
    savingRef.current = false;
    setSaving(false);
  }
  async function submit() {
    const scoreValue = Number(score);
    if (
      !data ||
      !allowed ||
      !policyAllowsManual ||
      toText(data.attempt.status).toLowerCase() !== 'submitted' ||
      (editing !== null && editing.canEdit !== true) ||
      savingRef.current ||
      saving ||
      uncertain ||
      needsReconcile ||
      readOnlyExisting ||
      !Number.isFinite(max) ||
      score === '' ||
      !Number.isFinite(scoreValue) ||
      scoreValue < 0 ||
      !result ||
      !feedback.trim() ||
      scoreValue > max
    )
      return;
    savingRef.current = true;
    setSaving(true);
    setError('');
    let updateBody: UpdateEvaluationRequest | null = null;
    try {
      let evaluation: EvaluationResponse;
      if (editing) {
        const body: UpdateEvaluationRequest = {};
        if (result && result !== editing.result) body.result = result;
        if (Number(score) !== editing.score) body.score = Number(score);
        if (feedback.trim() !== editing.feedback)
          body.feedback = feedback.trim();
        if (!Object.keys(body).length) {
          setEditing(null);
          savingRef.current = false;
          setSaving(false);
          return;
        }
        updateBody = body;
        evaluation = await updateEvaluation(courseId, editing.id, body);
      } else {
        evaluation = await jsonRequest<EvaluationResponse>(
          path + key(item.id),
          'POST',
          { result, score: Number(score), feedback: feedback.trim() },
        );
      }
      setData((current) =>
        current
          ? {
              ...current,
              grades: current.grades.some((grade) => grade.id === evaluation.id)
                ? current.grades.map((grade) =>
                    grade.id === evaluation.id ? evaluation : grade,
                  )
                : [...current.grades, evaluation],
              gradesError: '',
            }
          : current,
      );
      setEditing(null);
      setConflictDraft(null);
      setUncertain(false);
      savingRef.current = false;
      setSaving(false);
      if (editing) updated(evaluation);
      else done();
    } catch (reason) {
      if (
        reason instanceof ApiError &&
        reason.status &&
        reason.status >= 400 &&
        reason.status < 500 &&
        reason.status !== 408
      ) {
        setError(reason.userMessage || 'Не удалось сохранить ревью.');
        savingRef.current = false;
        setSaving(false);
        return;
      }
      if (editing && updateBody) {
        pendingUpdate.current = {
          evaluationId: editing.id,
          previous: editing,
          expected: updateBody,
        };
        setNeedsReconcile(true);
        setError('Результат сохранения неизвестен. Сверяем оценку…');
        await reconcileUpdate(editing.id, editing, updateBody);
        savingRef.current = false;
        setSaving(false);
      } else {
        setUncertain(true);
        await refresh();
        setTab('history');
      }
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
      {tab === 'history' &&
        (data.gradesError ? (
          <p role="status">{data.gradesError}</p>
        ) : (
          <History grades={data.grades} max={max} courseId={courseId} />
        ))}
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
            {data.grades.some((evaluation) => evaluation.canEdit) &&
            !editing ? (
              <div className="tw:grid tw:gap-[12px]">
                {data.grades
                  .filter((evaluation) => evaluation.canEdit)
                  .map((evaluation) => (
                    <article
                      key={evaluation.id}
                      className="tw:rounded-[12px] tw:bg-(--surface) tw:p-[16px]"
                    >
                      <strong>Ваша оценка</strong>
                      <p>
                        {results[evaluation.result] ?? evaluation.result} ·{' '}
                        {evaluation.score} / {max}
                      </p>
                      <p className="tw:whitespace-pre-wrap">
                        {evaluation.feedback || 'Без комментария'}
                      </p>
                      <p>
                        Статус: {status(evaluation.status)}
                        {evaluation.completedAt &&
                        !Number.isNaN(Date.parse(evaluation.completedAt))
                          ? ' · ' +
                            new Date(evaluation.completedAt).toLocaleString(
                              'ru-RU',
                            )
                          : ''}
                      </p>
                      {allowed &&
                        policyAllowsManual &&
                        toText(data.attempt.status).toLowerCase() ===
                          'submitted' && (
                          <button
                            type="button"
                            className={btn}
                            disabled={saving}
                            onClick={() => void beginEdit(evaluation)}
                          >
                            Редактировать
                          </button>
                        )}
                      {!allowed ? (
                        <p>Только просмотр. Нет права на проверку.</p>
                      ) : confirmedPolicy === 'AI_ONLY' ? (
                        <p>Редактирование запрещено политикой AI_ONLY.</p>
                      ) : confirmedPolicy === 'HYBRID' && !hybridReady ? (
                        <p>
                          Редактирование доступно после завершения проверки ИИ.
                        </p>
                      ) : null}
                    </article>
                  ))}
              </div>
            ) : !allowed ? (
              'Только просмотр. Нет права на проверку.'
            ) : toText(data.attempt.status).toLowerCase() !== 'submitted' ? (
              'Только просмотр. Попытка не сдана.'
            ) : !Number.isFinite(max) ? (
              'Не указан максимальный балл.'
            ) : data.gradesError ? (
              'Не удалось проверить историю оценок. Обновите страницу перед созданием проверки.'
            ) : readOnlyExisting ? (
              'Оценка существует, но сейчас недоступна для редактирования. Повторное создание заблокировано.'
            ) : confirmedPolicy === 'AI_ONLY' ? (
              'Ручная проверка запрещена политикой AI_ONLY.'
            ) : confirmedPolicy === 'HYBRID' && !hybridReady ? (
              'Ручная проверка станет доступна после завершения проверки ИИ.'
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
                      onChange={(e) => {
                        if (isEvaluationOutcome(e.target.value))
                          setResult(e.target.value);
                      }}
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
                    saving ||
                    uncertain ||
                    needsReconcile ||
                    !feedback.trim() ||
                    !result ||
                    !score
                  }
                  className={primaryActionClass + ' tw:justify-self-start'}
                  type="submit"
                >
                  {saving
                    ? 'Сохраняем…'
                    : editing
                      ? 'Сохранить изменения'
                      : 'Сохранить проверку'}
                </button>
                {conflictDraft && (
                  <div className="tw:grid tw:gap-[8px]" role="alert">
                    <p className="tw:m-0">
                      Серверные значения остаются в форме. Ваш конфликтующий
                      черновик:{' '}
                      {conflictDraft.result
                        ? results[conflictDraft.result]
                        : ''}
                      {conflictDraft.score !== undefined
                        ? ' · ' + conflictDraft.score + ' баллов'
                        : ''}
                      {conflictDraft.feedback !== undefined
                        ? ' · «' + conflictDraft.feedback + '»'
                        : ''}
                    </p>
                    <button
                      type="button"
                      className={btn}
                      disabled={saving}
                      onClick={() => {
                        if (conflictDraft.result !== undefined)
                          setResult(conflictDraft.result);
                        if (conflictDraft.score !== undefined)
                          setScore(String(conflictDraft.score));
                        if (conflictDraft.feedback !== undefined)
                          setFeedback(conflictDraft.feedback);
                        setConflictDraft(null);
                        setError(
                          'Черновик применён. Сохраните изменения, чтобы отправить PUT.',
                        );
                      }}
                    >
                      Применить мой черновик
                    </button>
                  </div>
                )}
                {editing && needsReconcile && (
                  <button
                    type="button"
                    className={btn}
                    disabled={saving}
                    onClick={() => void retryReconcile()}
                  >
                    Сверить оценку
                  </button>
                )}
                {editing && (
                  <button
                    type="button"
                    className={btn}
                    disabled={saving}
                    onClick={() => {
                      setEditing(null);
                      setConflictDraft(null);
                      setScore('');
                      setResult('');
                      setFeedback('');
                    }}
                  >
                    Отмена
                  </button>
                )}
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
  evaluationPolicyVersionId = '',
}: {
  courseId: string;
  allowGrade?: boolean;
  unitNames?: Record<string, string>;
  evaluationPolicy?: string;
  evaluationPolicyVersionId?: string;
}) {
  const canRead = usePermissionStore((s) =>
    s.hasPermission('assessment:read_review'),
  );

  const [queue, setQueue] = useState<'needsReview' | 'all'>('needsReview');
  const [selected, select] = useState('');
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);
  const [revision, reload] = useState(0);
  const [items, setItems] = useState<ReadAttemptBasicInfoDTO[]>([]);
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

  const [details, setDetails] = useState<Record<string, ReviewQueueDetail>>({});

  useEffect(() => {
    if (!canRead) return;
    const controller = new AbortController();
    setBusy(true);
    setError('');
    select('');
    void listCourseAttempts(
      courseId,
      page,
      10,
      queue === 'needsReview' ? true : undefined,
      controller.signal,
    )
      .then((data) => {
        if (controller.signal.aborted) return;
        setDetails({});
        const rows = data.items;
        setItems(rows);
        const count = Number(data.meta?.total ?? data.total ?? rows.length);
        setTotals((prev) => ({ ...prev, [queue]: count }));
        const last = Math.max(
          1,
          Number(data.meta?.pages ?? data.pages) || Math.ceil(count / 10),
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

        const [attemptResult, versionResult, evaluationResult] =
          await Promise.allSettled([
            requestJson(
              '/attempts/' + attemptId + '/courses/' + key(courseId),
              {
                signal,
                cache: 'no-store',
              },
            ),
            requestJson(
              '/assignments/' + assignmentId + '/versions/' + versionId,
              { signal, cache: 'no-store' },
            ),
            listAttemptEvaluations(courseId, id, 'teacher', signal),
          ]);
        const attemptData =
          attemptResult.status === 'fulfilled'
            ? asRecord(attemptResult.value)
            : null;
        const versionData =
          versionResult.status === 'fulfilled'
            ? asRecord(versionResult.value)
            : null;
        const evaluations =
          evaluationResult.status === 'fulfilled'
            ? evaluationResult.value
            : null;

        return {
          id,
          value: {
            ...item,
            ...(attemptData ?? {}),
            unitType: item.unitType,
            unitId: item.unitId,
            ...(versionData ? { title: versionData.title } : {}),
            evaluations,
            detailError: [
              attemptResult.status === 'rejected'
                ? requestFailureMessage(attemptResult.reason)
                : '',
              versionResult.status === 'rejected'
                ? requestFailureMessage(versionResult.reason)
                : '',
              evaluationResult.status === 'rejected'
                ? requestFailureMessage(evaluationResult.reason)
                : '',
            ]
              .filter(Boolean)
              .join(' '),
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
  }, [items, courseId, canRead]);
  if (!canRead) return null;
  const opened = items.find((item) => toText(item.id) === selected);
  if (opened && selected) {
    const detail = details[selected] ?? opened;
    return (
      <Submission
        item={opened}
        name={'Участник ' + toText(opened.memberId).slice(-8)}
        unit={unitLabel(detail, unitNames)}
        back={() => select('')}
        courseId={courseId}
        allowGrade={allowGrade}
        evaluationPolicy={evaluationPolicy}
        policyVersionId={evaluationPolicyVersionId}
        updated={(evaluation) => {
          setDetails((current) => {
            const itemDetails = current[selected];
            if (!itemDetails?.evaluations) return current;
            return {
              ...current,
              [selected]: {
                ...itemDetails,
                evaluations: itemDetails.evaluations.map((grade) =>
                  grade.id === evaluation.id ? evaluation : grade,
                ),
              },
            };
          });
        }}
        done={() => {
          setNotice('Оценка сохранена.');
          select('');
          setTotals({});
          reload((n) => n + 1);
        }}
      />
    );
  }
  const pending = busy || items.some((item) => !details[toText(item.id)]);
  const hasDetailErrors = items.some((item) =>
    Boolean(toText(details[toText(item.id)]?.detailError)),
  );
  const visibleItems = items.filter((item) => {
    const value = query.trim().toLowerCase();
    const detail = details[toText(item.id)] ?? item;
    const textMatch =
      !value ||
      toText(detail.title ?? item.assignmentId)
        .toLowerCase()
        .includes(value) ||
      toText(item.memberId).toLowerCase().includes(value) ||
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
            {[
              ...Object.entries(unitNames),
              ...items
                .filter((item) => !unitNames[item.unitId])
                .map(
                  (item) => [item.unitId, unitLabel(item, unitNames)] as const,
                ),
            ].map(([id, title]) => (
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
      {hasDetailErrors && (
        <div role="status">
          Часть дополнительных данных недоступна.
          <button className={btn} onClick={() => reload((n) => n + 1)}>
            Повторить загрузку
          </button>
        </div>
      )}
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
                const detail: ReviewQueueDetail = details[id] ?? item;
                const evaluations = detail.evaluations ?? null;
                const aiReview = evaluations?.find(isAI);
                const teachers =
                  evaluations?.filter(
                    (evaluation) => evaluation.examinerType === 'teacher',
                  ) ?? [];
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
                        {unitLabel(detail, unitNames)}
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
