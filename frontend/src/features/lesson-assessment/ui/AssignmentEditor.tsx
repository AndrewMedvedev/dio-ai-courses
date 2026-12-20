import {
  formControl,
  formSelect,
  secondaryActionClass as button,
  primaryActionClass,
} from '@/shared/ui/form-controls';
import { ConfirmDialog } from '@/shared/ui/confirm-dialog';
import { type RawApiRecord, BLOCKED_FILE_EXTENSIONS } from '@/shared/api';
import { toText } from '@/shared/lib/text';
import { useEffect, useState, type ReactNode } from 'react';
import { asRecord, asRecords, requestJson } from '@/shared/api';
import { useLocalState } from '@/shared/lib/storage';
import { usePersistenceScope } from '@/entities/session';
import {
  createAssignment,
  createAssignmentVersion,
  serializeAssessmentUnitType,
  type AssessmentUnitType,
} from '../api/assessment-api';

const unit = (unitType: AssessmentUnitType, unitId: string) =>
  '/assignments/unit/' +
  serializeAssessmentUnitType(unitType) +
  '/' +
  encodeURIComponent(unitId);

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

function message(error: unknown) {
  return error instanceof Error
    ? error.message
    : 'Не удалось сохранить задание.';
}
type BankEditor = {
  id?: string;
  version?: RawApiRecord;
  format: string;
  fields: ReactNode;
  actions: ReactNode;
  status: string;
  onClose: () => void;
  onSaved: (message: string) => void;
};
function localDate(value: unknown) {
  const date = new Date(toText(value));
  return Number.isFinite(date.getTime())
    ? new Date(date.getTime() - date.getTimezoneOffset() * 60000)
        .toISOString()
        .slice(0, 16)
    : '';
}
function versionDraft(version?: RawApiRecord): typeof empty {
  if (!version) return empty;
  const content = asRecord(version.content),
    rules = asRecord(version.rules);
  const join = (value: unknown, separator = '\n') =>
    Array.isArray(value) ? value.join(separator) : toText(value);
  const questions = asRecords(content.questions).map((q) => ({
    text: toText(q.text),
    options: Array.isArray(q.options) ? q.options.map(String) : ['', ''],
    correctAnswer: Number(q.correctAnswer ?? -1),
    expectedAnswer: toText(q.expectedAnswer),
  }));
  return {
    ...empty,
    title: toText(version.title),
    description: toText(version.description),
    questions: questions.length ? questions : [blankQuestion],
    instructions: toText(content.instructions),
    tasks: join(content.tasks),
    evaluationCriteria: join(content.evaluationCriteria),
    submissionInstructions: toText(content.submissionInstructions),
    allowedExtensions: join(content.allowedExtensions, ', '),
    maxScore: Number(rules.maxScore ?? 10),
    minScore: Number(rules.minScore ?? 6),
    required: rules.required !== false,
    availableFrom: localDate(rules.availableFrom),
    dueAt: localDate(rules.dueAt),
    maxAttempts: toText(rules.maxAttempts),
    timeLimit:
      rules.timeLimitSeconds == null
        ? ''
        : String(Number(rules.timeLimitSeconds) / 60),
  };
}
export function AssignmentEditor({
  readOnly = false,
  manual = true,
  lessonId,
  unitType = 'LESSON',
  unitId,
  kind,
  bank,
}: {
  bank?: BankEditor;
  lessonId?: string;
  unitType?: AssessmentUnitType;
  unitId?: string;
  kind: Kind;
  manual?: boolean;
  readOnly?: boolean;
}) {
  const scope = usePersistenceScope();
  const targetId = unitId ?? lessonId ?? '';
  const [initial] = useState(() => versionDraft(bank?.version));
  const session = useState(initial);
  const [view, setView] = useState(!!bank?.id);
  const [discard, setDiscard] = useState(false);
  const persisted = useLocalState(
    'assignment-editor:' + scope + ':' + unitType + ':' + targetId + ':' + kind,
    empty,
  );
  const [draft, setDraft] = bank ? session : persisted;
  const dirty = draft !== initial;
  const inBank = !!bank;
  const [items, setItems] = useState<Entry[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [step, setStep] = useState<'overview' | 'rules' | 'content'>(
    'overview',
  );
  const isTest = kind === 'test';
  const choice = bank
    ? bank.format === 'MULTIPLE_CHOICE'
    : draft.testType === 'multiple_choice';
  useEffect(() => {
    if (inBank) return;
    const controller = new AbortController();
    async function load() {
      if (!targetId) throw new Error('Не выбрана образовательная единица.');
      const page = await requestJson(unit(unitType, targetId), {
        signal: controller.signal,
      });
      const list = asRecords(page.items)
        .filter(
          (assignment) =>
            toText(
              assignment.type ??
                assignment.assignmentType ??
                assignment.assignment_type,
            ).toUpperCase() === (kind === 'test' ? 'TEST' : 'PRACTICE'),
        )
        .map((assignment) => ({
          id: toText(assignment.id),
          status: toText(assignment.status).toLowerCase(),
          title:
            toText(assignment.title ?? assignment.name) ||
            `Задание ${toText(assignment.id).slice(-8)}`,
        }));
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
  }, [unitType, targetId, kind, inBank]);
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
    if (busy || view) return;
    setError('');
    setNotice('');
    if (!draft.title.trim()) {
      setStep('overview');
      setError('Укажите название задания.');
      return;
    }
    if (
      draft.maxScore < 1 ||
      draft.minScore < 0 ||
      Number(draft.maxAttempts) < 0 ||
      !Number.isInteger(Number(draft.maxAttempts)) ||
      (draft.timeLimit !== '' &&
        (!Number.isInteger(Number(draft.timeLimit)) ||
          Number(draft.timeLimit) < 1))
    ) {
      setStep('rules');
      setError(
        'Проверьте баллы, количество попыток и лимит времени в целых минутах.',
      );
      return;
    }
    if (
      draft.availableFrom &&
      draft.dueAt &&
      Date.parse(draft.availableFrom) >= Date.parse(draft.dueAt)
    ) {
      setStep('rules');
      setError('Срок сдачи должен быть позже начала приёма работ.');
      return;
    }
    if (draft.minScore > draft.maxScore) {
      setStep('rules');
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
      setStep('content');
      setError(
        'Среди форматов есть заблокированные хранилищем. Для такого кода выберите .txt.',
      );
      return;
    }
    const content = isTest
      ? {
          type: 'test',
          testType: choice ? 'multiple_choice' : 'detailed_answer',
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
          type: 'practice',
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
                ? q.options.length < 2 ||
                  q.correctAnswer < 0 ||
                  q.correctAnswer >= q.options.length ||
                  q.options.some((o) => !o.trim())
                : !q.expectedAnswer.trim()),
          )
        : !draft.instructions.trim() ||
          !lines(draft.tasks).length ||
          !draft.submissionInstructions.trim())
    ) {
      setStep('content');
      setError('Заполните задание и ответы без пустых строк.');
      return;
    }
    setBusy(true);
    try {
      if (!targetId) throw new Error('Не выбрана образовательная единица.');
      const body = {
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
          maxAttempts:
            draft.maxAttempts === '' ? null : Number(draft.maxAttempts),
          timeLimitSeconds: draft.timeLimit
            ? Number(draft.timeLimit) * 60
            : null,
        },
      };
      if (bank?.id) {
        await createAssignmentVersion(bank.id, body);
        bank.onSaved('Новая версия задания сохранена.');
        return;
      }
      const response = await createAssignment(unitType, targetId, {
        ...body,
        type: content.type === 'test' ? 'test' : 'practice',
      });
      const assignment = asRecord(response.assignment);
      if (!assignment.id)
        throw new Error('В ответе нет идентификатора задания.');
      if (bank) {
        bank.onSaved('Черновик создан.');
        return;
      }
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
        rows={key === 'tasks' || key === 'evaluationCriteria' ? 3 : 1}
        required={required}
        value={draft[key]}
        onChange={(e) => update({ [key]: e.target.value })}
      />
    </label>
  );
  return (
    <section className="tw:grid tw:gap-[18px] tw:min-w-0 tw:wrap-anywhere tw:[&_label]:text-[12px] tw:[&_label]:text-(--muted) tw:[&_:is(textarea,select,input)]:text-[14px] tw:[&_:is(textarea,select,input)]:border-(--line) tw:[&_:is(textarea,select,input)]:bg-(--code-bg) tw:dark:[&_:is(textarea,select,input)]:bg-(--bg-dark) tw:text-[14px] tw:[&_label]:min-w-0 tw:dark:[&_input]:[color-scheme:dark] tw:[&_label]:font-semibold tw:[&_input:is([type=checkbox],[type=radio])]:accent-(--cta) tw:text-(--heading)">
      <h2 className="tw:m-0 tw:text-[28px] tw:leading-[42px] tw:max-760:text-[22px]">
        {bank
          ? view
            ? draft.title
            : bank.id
              ? 'Редактирование задания'
              : 'Создание задания'
          : isTest
            ? 'Создание теста'
            : 'Создание практического задания'}
      </h2>
      {bank && (
        <div className={row + ' tw:-mt-[9px] tw:leading-[21px]'}>
          <span className="tw:flex-1 tw:text-(--muted)">
            {view
              ? bank.status + ' · Только чтение'
              : bank.id
                ? 'Изменения будут сохранены как новая версия.'
                : 'Сначала сохраните черновик. Публикация будет доступна в карточке задания.'}
          </span>
          {view && (
            <>
              <button type="button" className={button} onClick={bank.onClose}>
                ‹ К банку заданий
              </button>
              {bank.actions}
              <button
                className={primaryActionClass}
                type="button"
                onClick={() => setView(false)}
              >
                Редактировать
              </button>
            </>
          )}
        </div>
      )}
      {bank && discard && (
        <ConfirmDialog
          open
          title="Есть несохранённые изменения"
          description="Изменения будут потеряны. Вернитесь к форме, чтобы сохранить введённые данные."
          cancelLabel="Вернуться"
          confirmLabel="Выйти без сохранения"
          onCancel={() => setDiscard(false)}
          onConfirm={bank.onClose}
        />
      )}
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
            className={
              'tw:m-0 tw:grid tw:content-start tw:gap-[24px] tw:border-0 tw:p-0 tw:min-w-0 ' +
              (bank && !view
                ? 'tw:grid-rows-[auto_auto_1fr] tw:min-h-[min(830px,calc(100dvh-160px))] tw:max-760:min-h-0'
                : '')
            }
          >
            <nav
              aria-label="Шаги создания задания"
              className="tw:grid tw:grid-cols-3 tw:gap-[16px] tw:pb-[12px] tw:max-700:grid-cols-1"
            >
              {(
                [
                  ['overview', '1. Общие сведения'],
                  ['rules', '2. Правила выполнения'],
                  ['content', '3. Содержание'],
                ] as const
              ).map(([id, label]) => (
                <button
                  key={id}
                  type="button"
                  aria-current={step === id ? 'step' : undefined}
                  className={`${step === id ? primaryActionClass : button} tw:min-h-[44px]! tw:py-[10px]! tw:justify-center tw:rounded-full tw:text-center tw:text-[14px]! tw:shadow-none! tw:aria-[current=step]:bg-(--cta)! tw:[&:not([aria-current])]:bg-(--panel-bg)! tw:[&:not([aria-current])]:border-(--line)! tw:[&:not([aria-current])]:text-(--heading)!`}
                  onClick={() => setStep(id)}
                >
                  {label}
                </button>
              ))}
            </nav>
            <fieldset
              disabled={view}
              className="tw:m-0 tw:grid tw:min-w-0 tw:gap-[18px] tw:rounded-[18px] tw:border tw:border-solid tw:border-(--line) tw:bg-(--panel-bg) tw:p-[24px] tw:max-760:p-[14px] tw:disabled:[&_button]:hidden tw:disabled:[&_*]:opacity-100!"
            >
              <h3 className="tw:m-0 tw:text-[18px]">
                {step === 'overview'
                  ? 'Общие сведения'
                  : step === 'rules'
                    ? 'Правила выполнения'
                    : 'Содержание задания'}
              </h3>
              {step === 'overview' && (
                <div className="tw:grid tw:gap-[14px]">
                  {bank?.fields}
                  {field('title', 'Название задания', true)}
                  {field('description', 'Описание')}
                </div>
              )}
              {step === 'content' &&
                (isTest ? (
                  <>
                    {!bank && (
                      <label>
                        Формат теста
                        <select
                          className={formSelect + ' tw:mt-[6px]'}
                          value={draft.testType}
                          onChange={(e) => update({ testType: e.target.value })}
                        >
                          <option value="multiple_choice">
                            Выбор одного ответа
                          </option>
                          <option value="detailed_answer">
                            Развёрнутый ответ
                          </option>
                        </select>
                      </label>
                    )}
                    {draft.questions.map((q, i) => (
                      <div
                        key={i}
                        className="tw:grid tw:gap-[12px] tw:rounded-[16px] tw:border tw:border-solid tw:border-(--line) tw:p-[18px]"
                      >
                        <label>
                          Вопрос {String(i + 1).padStart(2, '0')}
                          <textarea
                            className={input}
                            required
                            value={q.text}
                            onChange={(e) =>
                              question(i, { text: e.target.value })
                            }
                          />
                        </label>
                        {choice ? (
                          <>
                            <span>
                              Варианты · отметьте один правильный ответ
                            </span>
                            {q.options.map((o, j) => (
                              <div
                                key={j}
                                className="tw:flex tw:items-center tw:gap-[10px] tw:[&_small]:shrink-0 tw:max-600:flex-wrap"
                              >
                                <input
                                  type="radio"
                                  name={'correct-' + i}
                                  aria-label={'Верный ответ ' + (j + 1)}
                                  checked={q.correctAnswer === j}
                                  onChange={() =>
                                    question(i, { correctAnswer: j })
                                  }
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
                                {q.correctAnswer === j && (
                                  <small className="tw:text-(--success-text)">
                                    Правильный ответ
                                  </small>
                                )}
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
                              className={
                                button +
                                ' tw:justify-self-start tw:border-0! tw:bg-transparent! tw:shadow-none! tw:p-0! tw:text-[14px]!'
                              }
                              onClick={() =>
                                question(i, { options: [...q.options, ''] })
                              }
                            >
                              + Добавить вариант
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
                      className={
                        button +
                        ' tw:justify-self-end tw:w-[252px] tw:min-h-[42px]! tw:py-[9px]! tw:text-[14px]! tw:bg-(--surface)! tw:border-(--line)! tw:text-(--heading)!'
                      }
                      type="button"
                      onClick={() =>
                        update({
                          questions: [...draft.questions, blankQuestion],
                        })
                      }
                    >
                      + Добавить вопрос
                    </button>
                    <small>
                      {choice
                        ? 'Минимум 2 варианта. Только один правильный ответ.'
                        : 'Эталон нужен для проверки и не выдаётся при начале попытки.'}
                    </small>
                  </>
                ) : (
                  <>
                    {field('instructions', 'Инструкции', true)}
                    <div className="tw:grid tw:grid-cols-2 tw:gap-[24px] tw:max-760:grid-cols-1">
                      {field('tasks', 'Задачи · по одной на строку', true)}
                      {field(
                        'evaluationCriteria',
                        'Критерии оценки · по одному на строку',
                      )}
                    </div>
                    <div className="tw:grid tw:grid-cols-[2fr_1fr] tw:gap-[24px] tw:max-760:grid-cols-1">
                      {field(
                        'submissionInstructions',
                        'Инструкция по сдаче',
                        true,
                      )}
                      {field(
                        'allowedExtensions',
                        'Допустимые расширения · через запятую',
                      )}
                    </div>
                  </>
                ))}
              {step === 'rules' && (
                <div className="tw:grid tw:gap-[14px]">
                  <div className="tw:grid tw:grid-cols-3 tw:gap-[20px] tw:max-1100:grid-cols-2 tw:max-700:grid-cols-1">
                    {(['availableFrom', 'dueAt'] as const).map((key) => (
                      <label key={key} className="tw:flex-1 tw:min-w-[180px]">
                        {key === 'availableFrom'
                          ? 'Дата открытия'
                          : 'Общий дедлайн'}
                        <input
                          type="datetime-local"
                          className={input}
                          value={draft[key] ?? ''}
                          onChange={(event) =>
                            update({ [key]: event.target.value })
                          }
                        />
                      </label>
                    ))}

                    {(
                      [
                        'maxScore',
                        'minScore',
                        'maxAttempts',
                        'timeLimit',
                      ] as const
                    ).map((key, i) => (
                      <label
                        key={key}
                        className="tw:min-w-0 tw:[&:last-child]:order-1 tw:[&:nth-last-child(2)]:order-2 tw:[&:nth-child(3)]:order-3 tw:[&:nth-child(4)]:order-4"
                      >
                        {
                          [
                            'Максимальный балл',
                            'Проходной балл',
                            'Количество попыток',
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
                              [key]:
                                i < 2 ? Number(e.target.value) : e.target.value,
                            })
                          }
                        />
                      </label>
                    ))}
                  </div>{' '}
                  <small>
                    {Intl.DateTimeFormat().resolvedOptions().timeZone} · Пустое
                    поле снимает ограничение. Лимит попыток действует для этой
                    версии задания. Сдать работу можно до общего дедлайна или
                    окончания времени попытки — что наступит раньше.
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
                </div>
              )}
            </fieldset>
            {!view && (
              <div
                className={
                  row +
                  ' tw:self-end tw:rounded-[16px] tw:justify-between tw:border tw:border-solid tw:border-(--line) tw:bg-(--surface) tw:px-[24px] tw:py-[16px] tw:[&_button]:text-[14px]! tw:[&_button]:py-[10px]! tw:max-760:px-[12px]'
                }
              >
                {bank ? (
                  <>
                    <div className="tw:grid tw:flex-1 tw:min-w-[180px] tw:gap-[6px]">
                      <strong>
                        {dirty
                          ? 'Есть несохранённые изменения'
                          : bank.id
                            ? 'Режим редактирования'
                            : 'Создание черновика'}
                      </strong>
                      <small className="tw:text-(--muted)">
                        {bank.id
                          ? 'Изменения применятся после сохранения.'
                          : 'Данные ещё не отправлены на сервер.'}
                      </small>
                    </div>{' '}
                    <button
                      type="button"
                      className={
                        button +
                        ' tw:min-w-[150px] tw:bg-(--panel-bg)! tw:border-(--line)! tw:text-(--heading)!'
                      }
                      onClick={() =>
                        dirty ? setDiscard(true) : bank.onClose()
                      }
                    >
                      Отмена
                    </button>
                    <button
                      type="submit"
                      className={
                        primaryActionClass + ' tw:w-[238px] tw:justify-between!'
                      }
                    >
                      {busy
                        ? 'Сохраняем…'
                        : bank.id
                          ? 'Сохранить новую версию'
                          : 'Создать черновик'}
                      <span aria-hidden="true">→</span>
                    </button>
                  </>
                ) : (
                  <>
                    <button
                      className={button}
                      type="button"
                      disabled={step === 'overview'}
                      onClick={() =>
                        setStep(step === 'content' ? 'rules' : 'overview')
                      }
                    >
                      Назад
                    </button>
                    {step !== 'content' ? (
                      <button
                        className={primaryActionClass}
                        type="button"
                        onClick={() =>
                          setStep(step === 'overview' ? 'rules' : 'content')
                        }
                      >
                        Далее
                      </button>
                    ) : (
                      <button className={primaryActionClass} type="submit">
                        {busy ? 'Сохраняем…' : 'Сохранить черновик'}
                      </button>
                    )}
                  </>
                )}
              </div>
            )}
          </fieldset>
        </form>
      )}
      {error && <p role="alert">{error}</p>}
      {notice && <p role="status">{notice}</p>}
    </section>
  );
}
