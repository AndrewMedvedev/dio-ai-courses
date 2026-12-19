import {
  formControl,
  formSelect,
  secondaryActionClass as button,
  primaryActionClass,
} from '@/shared/ui/form-controls';
import { BLOCKED_FILE_EXTENSIONS } from '@/shared/api';
import { toText } from '@/shared/lib/text';
import { useEffect, useState } from 'react';
import { asRecord, asRecords, requestJson, jsonRequest } from '@/shared/api';
import { useLocalState } from '@/shared/lib/storage';
import { usePersistenceScope } from '@/entities/session';

const input = formControl + ' tw:mt-[6px]';
const row = 'tw:flex tw:flex-wrap tw:gap-[12px] tw:items-center';
const blankQuestion = {
  text: '',
  options: ['', ''],
  correctAnswer: 0,
  expectedAnswer: '',
};
const empty = {
  title: '',
  description: '',
  testType: 'multiple_choice',
  questions: [blankQuestion],
  instructions: '',
  tasks: '',
  evaluationCriteria: '',
  submissionInstructions: '',
  allowedExtensions: '',
  maxScore: 10,
  minScore: 6,
  required: true,
  availableFrom: '',
  dueAt: '',
  maxAttempts: '',
  timeLimit: '',
};
type Kind = 'practice' | 'test';
type Entry = { id: string; status: string; title: string };
const lines = (text: string) =>
  text
    .split('\n')
    .map((s) => s.trim())
    .filter(Boolean);
const unit = (lessonId: string) =>
  '/assignments/unit/lesson/' + encodeURIComponent(lessonId);
function message(error: unknown) {
  return error instanceof Error
    ? error.message
    : 'Не удалось сохранить задание.';
}
export function AssignmentEditor({
  readOnly = false,
  manual = true,
  lessonId,
  kind,
}: {
  lessonId: string;
  kind: Kind;
  manual?: boolean;
  readOnly?: boolean;
}) {
  const scope = usePersistenceScope();
  const [draft, setDraft] = useLocalState(
    'assignment-editor:' + scope + ':' + lessonId + ':' + kind,
    empty,
  );
  const [items, setItems] = useState<Entry[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const isTest = kind === 'test';
  const choice = draft.testType === 'multiple_choice';
  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      const page = await requestJson(unit(lessonId), {
        signal: controller.signal,
      });
      const list = await Promise.all(
        asRecords(page.items)
          .filter((a) => a.type === kind && a.status !== 'archived')
          .map(async (a) => {
            const versions = await requestJson(
              '/assignments/' + encodeURIComponent(toText(a.id)) + '/versions',
              { signal: controller.signal },
            );
            const last = asRecords(versions.items).sort(
              (a, b) => Number(b.version) - Number(a.version),
            )[0];
            return {
              id: toText(a.id),
              status: toText(a.status),
              title: toText(last?.title || 'Задание'),
            };
          }),
      );
      if (!controller.signal.aborted)
        setItems((prev) => [
          ...prev,
          ...list.filter(
            (item) => !prev.some((existing) => existing.id === item.id),
          ),
        ]);
    }
    void load().catch((e) => {
      if (!controller.signal.aborted) setError(message(e));
    });
    return () => controller.abort();
  }, [lessonId, kind]);
  function update(patch: Partial<typeof empty>) {
    setDraft((prev) => ({ ...prev, ...patch }));
  }
  function question(index: number, patch: Partial<typeof blankQuestion>) {
    update({
      questions: draft.questions.map((q, i) =>
        i === index ? { ...q, ...patch } : q,
      ),
    });
  }
  async function publish(id: string) {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      await requestJson('/assignments/' + encodeURIComponent(id) + '/publish', {
        method: 'POST',
      });
      setItems((prev) =>
        prev.map((item) =>
          item.id === id ? { ...item, status: 'published' } : item,
        ),
      );
      setNotice(
        'Задание опубликовано. Публикация программы выполняется отдельно.',
      );
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  async function save() {
    if (busy) return;
    setError('');
    setNotice('');
    if (
      draft.availableFrom &&
      draft.dueAt &&
      Date.parse(draft.availableFrom) >= Date.parse(draft.dueAt)
    ) {
      setError('Срок сдачи должен быть позже начала приёма работ.');
      return;
    }
    if (draft.minScore > draft.maxScore) {
      setError('Проходной балл выше максимального.');
      return;
    }
    const extensions = draft.allowedExtensions
      .split(/[,\s]+/)
      .filter(Boolean)
      .map((ext) => (ext === '*' || ext.startsWith('.') ? ext : '.' + ext));
    if (
      !isTest &&
      extensions.some((ext) =>
        BLOCKED_FILE_EXTENSIONS.has(ext.slice(1).toLowerCase()),
      )
    ) {
      setError(
        'Среди форматов есть заблокированные хранилищем. Для такого кода выберите .txt.',
      );
      return;
    }
    const content = isTest
      ? {
          type: kind,
          testType: draft.testType,
          questions: draft.questions.map((q) =>
            choice
              ? {
                  text: q.text.trim(),
                  options: q.options.map((o) => o.trim()),
                  correctAnswer: q.correctAnswer,
                }
              : {
                  text: q.text.trim(),
                  expectedAnswer: q.expectedAnswer.trim(),
                },
          ),
        }
      : {
          type: kind,
          instructions: draft.instructions,
          tasks: lines(draft.tasks),
          evaluationCriteria: lines(draft.evaluationCriteria),
          submissionInstructions: draft.submissionInstructions,
          allowedExtensions: extensions.length ? extensions : ['*'],
        };
    if (
      !draft.title.trim() ||
      (isTest
        ? draft.questions.some(
            (q) =>
              !q.text.trim() ||
              (choice
                ? q.options.some((o) => !o.trim())
                : !q.expectedAnswer.trim()),
          )
        : !lines(draft.tasks).length || !draft.submissionInstructions.trim())
    ) {
      setError('Заполните задание и ответы без пустых строк.');
      return;
    }
    setBusy(true);
    try {
      const response = await jsonRequest(unit(lessonId), 'POST', {
        type: kind,
        title: draft.title,
        description: draft.description,
        content,
        rules: {
          availableFrom: draft.availableFrom
            ? new Date(draft.availableFrom).toISOString()
            : undefined,
          dueAt: draft.dueAt ? new Date(draft.dueAt).toISOString() : undefined,
          required: draft.required,
          maxScore: draft.maxScore,
          minScore: draft.minScore,
          maxAttempts: draft.maxAttempts ? Number(draft.maxAttempts) : null,
          timeLimitSeconds: draft.timeLimit
            ? Number(draft.timeLimit) * 60
            : null,
        },
      });
      const assignment = asRecord(response.assignment);
      if (!assignment.id)
        throw new Error('В ответе нет идентификатора задания.');
      setItems((prev) => [
        { id: toText(assignment.id), title: draft.title, status: 'draft' },
        ...prev,
      ]);
      setDraft(empty);
      setNotice(
        'Черновик сохранён. Опубликуйте его, когда задание будет готово.',
      );
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  const field = (
    key:
      | 'title'
      | 'description'
      | 'instructions'
      | 'tasks'
      | 'evaluationCriteria'
      | 'submissionInstructions'
      | 'allowedExtensions',
    label: string,
    required = false,
  ) => (
    <label>
      {label}
      <textarea
        className={input}
        rows={key === 'title' || key === 'allowedExtensions' ? 1 : 3}
        required={required}
        value={draft[key]}
        onChange={(e) => update({ [key]: e.target.value })}
      />
    </label>
  );
  return (
    <section className="tw:grid tw:gap-[18px] tw:min-w-0 tw:wrap-anywhere tw:[&_label]:font-semibold tw:[&_input:is([type=checkbox],[type=radio])]:accent-(--cta) tw:text-(--heading) tw:pb-[100px]">
      <h2>{isTest ? 'Проверочные вопросы' : 'Практика'}</h2>
      {items.map((item) => (
        <div
          key={item.id}
          className={
            row +
            ' tw:justify-between tw:border-0 tw:border-b tw:border-solid tw:border-(--line) tw:pb-[12px]'
          }
        >
          <strong>{item.title}</strong>
          {item.status === 'draft' && (readOnly || !manual) ? (
            <span>Черновик</span>
          ) : item.status === 'draft' ? (
            <button
              className={button}
              disabled={busy}
              type="button"
              onClick={() => void publish(item.id)}
            >
              Опубликовать задание
            </button>
          ) : (
            <span>Опубликовано</span>
          )}
        </div>
      ))}
      {readOnly ? (
        <p>Для изменения заданий создайте черновик программы курса.</p>
      ) : !manual ? (
        <p>По правилам курса задания создаёт ИИ. Ручное создание отключено.</p>
      ) : (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void save();
          }}
        >
          <fieldset
            disabled={busy}
            className="tw:grid tw:gap-[16px] tw:border-0 tw:p-0 tw:min-w-0"
          >
            <h3>{isTest ? 'Новый тест' : 'Новое задание'}</h3>
            {field('title', 'Название', true)}
            {field('description', 'Описание')}
            {isTest ? (
              <>
                <label>
                  Формат теста
                  <select
                    className={formSelect + ' tw:mt-[6px]'}
                    value={draft.testType}
                    onChange={(e) => update({ testType: e.target.value })}
                  >
                    <option value="multiple_choice">Выбор одного ответа</option>
                    <option value="detailed_answer">Развёрнутый ответ</option>
                  </select>
                </label>
                {draft.questions.map((q, i) => (
                  <div
                    key={i}
                    className="tw:grid tw:gap-[12px] tw:rounded-[16px] tw:border tw:border-solid tw:border-(--line) tw:p-[18px]"
                  >
                    <label>
                      Вопрос {i + 1}
                      <textarea
                        className={input}
                        required
                        value={q.text}
                        onChange={(e) => question(i, { text: e.target.value })}
                      />
                    </label>
                    {choice ? (
                      <>
                        <span>Отметьте правильный ответ</span>
                        {q.options.map((o, j) => (
                          <div
                            key={j}
                            className="tw:flex tw:items-center tw:gap-[10px]"
                          >
                            <input
                              type="radio"
                              name={'correct-' + i}
                              aria-label={'Верный ответ ' + (j + 1)}
                              checked={q.correctAnswer === j}
                              onChange={() => question(i, { correctAnswer: j })}
                            />
                            <input
                              className={input}
                              required
                              aria-label={'Вариант ' + (j + 1)}
                              value={o}
                              onChange={(e) =>
                                question(i, {
                                  options: q.options.map((v, k) =>
                                    k === j ? e.target.value : v,
                                  ),
                                })
                              }
                            />
                            {q.options.length > 2 && (
                              <button
                                type="button"
                                className={button}
                                onClick={() =>
                                  question(i, {
                                    options: q.options.filter(
                                      (_, k) => k !== j,
                                    ),
                                    correctAnswer:
                                      q.correctAnswer === j
                                        ? 0
                                        : q.correctAnswer -
                                          (q.correctAnswer > j ? 1 : 0),
                                  })
                                }
                              >
                                Убрать
                              </button>
                            )}
                          </div>
                        ))}
                        <button
                          type="button"
                          className={button}
                          onClick={() =>
                            question(i, { options: [...q.options, ''] })
                          }
                        >
                          Добавить вариант
                        </button>
                      </>
                    ) : (
                      <label>
                        Эталонный ответ
                        <textarea
                          required
                          className={input}
                          value={q.expectedAnswer}
                          onChange={(e) =>
                            question(i, { expectedAnswer: e.target.value })
                          }
                        />
                      </label>
                    )}
                    {draft.questions.length > 1 && (
                      <button
                        className={button}
                        type="button"
                        onClick={() =>
                          update({
                            questions: draft.questions.filter(
                              (_, k) => k !== i,
                            ),
                          })
                        }
                      >
                        Удалить вопрос
                      </button>
                    )}
                  </div>
                ))}
                <button
                  className={button}
                  type="button"
                  onClick={() =>
                    update({ questions: [...draft.questions, blankQuestion] })
                  }
                >
                  Добавить вопрос
                </button>
              </>
            ) : (
              <>
                {field('instructions', 'Инструкция', true)}
                {field('tasks', 'Задачи, каждая с новой строки', true)}
                {field(
                  'evaluationCriteria',
                  'Критерии проверки, каждый с новой строки',
                )}
                {field('submissionInstructions', 'Как оформить решение', true)}
                {field(
                  'allowedExtensions',
                  'Расширения через запятую, например .py, .sql. Пустое поле разрешает любой поддерживаемый формат',
                )}
              </>
            )}
            <div className={row}>
              {(
                ['maxScore', 'minScore', 'maxAttempts', 'timeLimit'] as const
              ).map((key, i) => (
                <label key={key} className="tw:flex-1 tw:min-w-[156px]">
                  {
                    [
                      'Максимум баллов',
                      'Проходной балл',
                      'Попытки',
                      'Время в минутах',
                    ][i]
                  }
                  <input
                    type="number"
                    className={input}
                    min={i === 1 || i === 2 ? 0 : 1}
                    required={i < 2}
                    placeholder="Без ограничений"
                    value={draft[key]}
                    onChange={(e) =>
                      update({
                        [key]: i < 2 ? Number(e.target.value) : e.target.value,
                      })
                    }
                  />
                </label>
              ))}
            </div>
            <div className={row}>
              {(['availableFrom', 'dueAt'] as const).map((key) => (
                <label key={key} className="tw:flex-1 tw:min-w-[180px]">
                  {key === 'availableFrom'
                    ? 'Начало приёма работ'
                    : 'Срок сдачи'}
                  <input
                    type="datetime-local"
                    className={input}
                    value={draft[key] ?? ''}
                    onChange={(event) => update({ [key]: event.target.value })}
                  />
                </label>
              ))}
            </div>
            <small>
              Даты указаны по местному времени. Пустое поле снимает ограничение.
            </small>
            {draft.maxAttempts === '0' && (
              <p role="status">
                При нулевом лимите студент не сможет начать попытку.
              </p>
            )}
            <label>
              <input
                type="checkbox"
                checked={draft.required}
                onChange={(e) => update({ required: e.target.checked })}
              />{' '}
              Обязательное задание
            </label>
            <div className={row}>
              <button className={primaryActionClass} type="submit">
                {busy ? 'Сохраняем…' : 'Сохранить черновик'}
              </button>
            </div>
          </fieldset>
        </form>
      )}
      {error && <p role="alert">{error}</p>}
      {notice && <p role="status">{notice}</p>}
    </section>
  );
}
