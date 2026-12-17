import { useEffect, useState } from 'react';
import { formatDate } from '../lib/format';
import { ConfirmDialog } from '@/shared/ui/confirm-dialog';
import { useTeacherDemo } from '../model/store';
import { resultLabels, type Review, type ReviewResult } from '../model/types';
import {
  Badge,
  Button,
  field,
  Field,
  Heading,
  Notice,
  panel,
  Select,
} from './controls';

export function AttemptReview({
  id,
  canReview,
  onBack,
  onDirty,
}: {
  id: string;
  canReview: boolean;
  onBack: () => void;
  onDirty: (dirty: boolean) => void;
}) {
  const attempt = useTeacherDemo((s) => s.attempts.find((a) => a.id === id));
  const versions = useTeacherDemo((s) => s.versions);
  const storeReview = useTeacherDemo((s) => s.review);
  const [tab, setTab] = useState('answer');
  const [historyFilter, setHistoryFilter] = useState('all');
  const [editingId, setEditingId] = useState<string | null>(null);
  const [score, setScore] = useState('');
  const [result, setResult] = useState<ReviewResult>('passed');
  const [feedback, setFeedback] = useState('');
  const [error, setError] = useState('');
  const [saved, setSaved] = useState(false);
  const [confirm, setConfirm] = useState<'leave' | 'save' | null>(null);
  const dirty = Boolean(score || feedback || editingId);
  useEffect(() => {
    onDirty(dirty);
    return () => onDirty(false);
  }, [dirty, onDirty]);
  if (!attempt)
    return (
      <Notice>
        Попытка не найдена. <Button onClick={onBack}>К работам учащихся</Button>
      </Notice>
    );
  const assignment =
    versions[`${attempt.assignmentId}:${attempt.assignmentVersion}`];
  if (!assignment)
    return (
      <Notice>
        Сохранённая версия задания недоступна. Проверка отключена.{' '}
        <Button onClick={onBack}>Назад</Button>
      </Notice>
    );
  const mine = attempt.reviews.find((r) => r.authorId === 'demo-teacher');
  const allowed =
    canReview &&
    attempt.status === 'submitted' &&
    (!mine || editingId === mine.id);
  const history = attempt.reviews.filter(
    (r) =>
      historyFilter === 'all' ||
      (historyFilter === 'mine'
        ? r.authorId === 'demo-teacher'
        : r.authorId !== 'demo-teacher'),
  );
  function save() {
    if (!allowed) return;
    const numericScore = Number(score);
    if (
      !score.trim() ||
      !Number.isFinite(numericScore) ||
      numericScore < 0 ||
      numericScore > assignment.maxScore
    ) {
      setError(`Балл должен быть от 0 до ${assignment.maxScore}.`);
      setConfirm(null);
      return;
    }
    if (!feedback.trim()) {
      setError('Добавьте комментарий к проверке.');
      setConfirm(null);
      return;
    }
    const review: Review = {
      id: editingId || crypto.randomUUID(),
      authorId: 'demo-teacher',
      author: 'Вы · преподаватель',
      score: numericScore,
      result,
      feedback: feedback.trim(),
      updatedAt: new Date().toISOString(),
    };
    storeReview(id, review);
    setEditingId(null);
    setScore('');
    setFeedback('');
    setSaved(true);
    setConfirm(null);
    setError('');
    setTab('history');
  }
  return (
    <>
      <div className="tw:mb-[20px]">
        <Button onClick={() => (dirty ? setConfirm('leave') : onBack())}>
          ‹ Работы учащихся
        </Button>
      </div>
      <Heading
        title={attempt.student}
        description={`${assignment.title} · Попытка ${attempt.number} · Версия задания ${attempt.assignmentVersion}`}
      >
        <Badge tone={attempt.status === 'submitted' ? 'green' : 'default'}>
          {attempt.status === 'submitted'
            ? 'Сдано'
            : attempt.status === 'expired'
              ? 'Срок истёк'
              : 'Выполняется'}
        </Badge>
      </Heading>
      {saved && (
        <div role="status" className="tw:mb-[20px]">
          <Notice>
            Проверка сохранена в демо. Работа больше не находится в очереди.
            Прогресс курса не изменён.
          </Notice>
        </div>
      )}
      <div className="tw:mb-[24px] tw:flex tw:flex-wrap tw:gap-[8px]">
        {[
          ['answer', 'Задание и ответ'],
          ['info', 'Общие сведения'],
          ['history', `История проверок · ${attempt.reviews.length}`],
        ].map(([key, title]) => (
          <Button key={key} primary={tab === key} onClick={() => setTab(key)}>
            {title}
          </Button>
        ))}
      </div>
      {tab === 'info' ? (
        <section className={panel}>
          <h2 className="tw:text-[26px]">Общие сведения</h2>
          <dl className="tw:grid tw:grid-cols-2 tw:gap-[20px] tw:leading-[1.7]">
            {[
              ['Учащийся', attempt.student],
              ['Сдано', formatDate(attempt.submittedAt)],
              ['Раздел', assignment.section],
              ['Версия задания', String(attempt.assignmentVersion)],
              ['Максимальный балл', String(assignment.maxScore)],
              ['Проходной балл', String(assignment.passScore)],
            ].map(([label, value]) => (
              <div key={label}>
                <dt className="tw:text-[15px] tw:text-(--muted)">{label}</dt>
                <dd className="tw:m-0">{value}</dd>
              </div>
            ))}
          </dl>
        </section>
      ) : tab === 'history' ? (
        <section className={`${panel} tw:grid tw:gap-[20px]`}>
          <Select
            label="Показывать проверки"
            value={historyFilter}
            onChange={(e) => setHistoryFilter(e.target.value)}
          >
            <option value="all">Все проверки</option>
            <option value="mine">Мои</option>
            <option value="others">Других преподавателей</option>
          </Select>
          {!history.length && (
            <Notice>В этой категории пока нет проверок.</Notice>
          )}
          {history.map((r) => (
            <article
              key={r.id}
              className="tw:rounded-[16px] tw:border tw:border-solid tw:border-(--line) tw:p-[20px]"
            >
              <div className="tw:flex tw:flex-wrap tw:justify-between tw:gap-[16px]">
                <h3 className="tw:text-[19px]">{r.author}</h3>
                <Badge tone={r.result === 'passed' ? 'green' : 'purple'}>
                  {resultLabels[r.result]}
                </Badge>
              </div>
              <p>
                {r.score} из {assignment.maxScore} баллов
              </p>
              <p className="tw:whitespace-pre-wrap tw:leading-[1.7]">
                {r.feedback}
              </p>
              <small className="tw:text-(--muted)">
                {formatDate(r.updatedAt)}
              </small>
              {canReview && r.authorId === 'demo-teacher' && (
                <div className="tw:mt-[20px]">
                  <Button
                    onClick={() => {
                      setEditingId(r.id);
                      setScore(String(r.score));
                      setResult(r.result);
                      setFeedback(r.feedback);
                      setTab('answer');
                      setSaved(false);
                    }}
                  >
                    Изменить мою проверку
                  </Button>
                </div>
              )}
            </article>
          ))}
        </section>
      ) : (
        <div className="tw:grid tw:grid-cols-[1.15fr_1fr] tw:items-start tw:gap-[24px] tw:max-1180:grid-cols-1">
          <section className={`${panel} tw:grid tw:gap-[24px]`}>
            <h2 className="tw:text-[26px]">Задание и ответ учащегося</h2>
            {assignment.kind === 'file' ? (
              <>
                <p className="tw:whitespace-pre-wrap tw:leading-[1.7]">
                  {assignment.instructions}
                </p>
                <Notice>Критерии: {assignment.criteria}</Notice>
              </>
            ) : (
              assignment.questions.map((q, i) => (
                <article key={q.id}>
                  <h3 className="tw:mb-[14px] tw:text-[19px] tw:leading-[1.6]">
                    {i + 1}. {q.text}
                  </h3>
                  <div className="tw:rounded-[12px] tw:bg-(--canvas-bg) tw:p-[18px] tw:leading-[1.7] tw:whitespace-pre-wrap">
                    {attempt.answers[i] || 'Ответ ещё не отправлен'}
                  </div>
                  <p className="tw:text-[15px] tw:text-(--muted)">
                    Эталон:{' '}
                    {assignment.kind === 'choice'
                      ? q.options[q.correct]
                      : q.reference || 'Не указан'}
                  </p>
                </article>
              ))
            )}
            {assignment.kind === 'file' && (
              <Notice>{attempt.answers[0] || 'Файл не отправлен.'}</Notice>
            )}
            {attempt.aiFeedback && (
              <div className="tw:border-0 tw:border-t tw:border-solid tw:border-(--line) tw:pt-[20px]">
                <h3 className="tw:mb-[12px] tw:text-[18px] tw:text-(--eyebrow)">
                  ИИ-ревью
                </h3>
                <p className="tw:m-0 tw:leading-[1.7]">{attempt.aiFeedback}</p>
              </div>
            )}
          </section>
          <section className={`${panel} tw:grid tw:gap-[20px]`}>
            <h2 className="tw:text-[26px]">
              {editingId ? 'Изменение моей проверки' : 'Проверка преподавателя'}
            </h2>
            {!canReview ? (
              <Notice>
                В демонстрационной роли наблюдателя проверка доступна только для
                чтения.
              </Notice>
            ) : attempt.status !== 'submitted' ? (
              <Notice>Проверять можно только отправленную работу.</Notice>
            ) : mine && !editingId ? (
              <>
                <Notice>
                  Вы уже проверили эту работу. Изменить свою проверку можно в
                  истории.
                </Notice>
                <Button onClick={() => setTab('history')}>
                  История проверок
                </Button>
              </>
            ) : (
              <>
                {error && (
                  <p
                    role="alert"
                    className="tw:text-[#b8443c] tw:dark:text-[#ffb4a9]"
                  >
                    {error}
                  </p>
                )}
                <Select
                  label="Результат проверки"
                  value={result}
                  onChange={(e) => {
                    setResult(e.target.value as ReviewResult);
                    setSaved(false);
                  }}
                >
                  {Object.entries(resultLabels).map(([v, label]) => (
                    <option key={v} value={v}>
                      {label}
                    </option>
                  ))}
                </Select>
                <Field label={`Балл (0–${assignment.maxScore})`}>
                  <input
                    className={field}
                    type="number"
                    min="0"
                    max={assignment.maxScore}
                    value={score}
                    onChange={(e) => {
                      setScore(e.target.value);
                      setSaved(false);
                    }}
                  />
                </Field>
                <Field label="Комментарий учащемуся">
                  <textarea
                    className={`${field} tw:min-h-[180px]`}
                    value={feedback}
                    onChange={(e) => {
                      setFeedback(e.target.value);
                      setSaved(false);
                    }}
                  />
                </Field>
                <Notice>
                  Результат и балл независимы. Сохранение не изменяет прогресс
                  курса.
                </Notice>
                <Button primary onClick={() => setConfirm('save')}>
                  Сохранить проверку
                </Button>
              </>
            )}
          </section>
        </div>
      )}
      <ConfirmDialog
        open={confirm !== null}
        title={
          confirm === 'leave' ? 'Не сохранять проверку?' : 'Сохранить проверку?'
        }
        description={
          confirm === 'leave'
            ? 'Введённый балл и комментарий будут потеряны.'
            : 'Результат сохранится только в этой демонстрационной вкладке.'
        }
        onCancel={() => setConfirm(null)}
        onConfirm={() => (confirm === 'leave' ? onBack() : save())}
      />
    </>
  );
}
