import { useRef, useState } from 'react';
import { ConfirmDialog } from '@/shared/ui/confirm-dialog';
import { newQuestion } from '../model/demo';
import { validateAssignment } from '../model/rules';
import { useTeacherDemo } from '../model/store';
import {
  kindLabels,
  sections,
  statusLabels,
  type Assignment,
  type AssignmentKind,
  type Question,
} from '../model/types';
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

export function AssignmentEditor({
  initial,
  creating,
  onBack,
  canEdit,
}: {
  initial: Assignment;
  creating: boolean;
  onBack: () => void;
  canEdit: boolean;
}) {
  const persistedDraft = useTeacherDemo((s) => s.draft);
  const [draft, setDraft] = useState(() =>
    structuredClone(
      persistedDraft?.id === initial.id ? persistedDraft : initial,
    ),
  );
  const [editing, setEditing] = useState(
    canEdit && (creating || persistedDraft?.id === initial.id),
  );
  const [tab, setTab] = useState(0);
  const [errors, setErrors] = useState<string[]>([]);
  const [confirm, setConfirm] = useState<
    'leave' | 'publish' | 'archive' | 'kind' | null
  >(null);
  const [nextKind, setNextKind] = useState<AssignmentKind>(draft.kind);
  const [message, setMessage] = useState('');
  const errorRef = useRef<HTMLDivElement>(null);
  const save = useTeacherDemo((s) => s.saveAssignment);
  const setStoredDraft = useTeacherDemo((s) => s.setDraft);
  const setStatus = useTeacherDemo((s) => s.setStatus);
  const dirty = JSON.stringify(draft) !== JSON.stringify(initial);
  function patch(changes: Partial<Assignment>) {
    const updated = { ...draft, ...changes };
    setDraft(updated);
    setStoredDraft(updated);
    setMessage('');
  }
  function patchQuestion(index: number, changes: Partial<Question>) {
    patch({
      questions: draft.questions.map((q, i) =>
        i === index ? { ...q, ...changes } : q,
      ),
    });
  }
  function saveDraft() {
    if (!canEdit) return;
    const issues = validateAssignment(draft);
    setErrors(issues);
    if (issues.length) {
      requestAnimationFrame(() => errorRef.current?.focus());
      return;
    }
    const previous = useTeacherDemo
      .getState()
      .assignments.find((a) => a.id === draft.id);
    const updated = {
      ...draft,
      status: 'draft' as const,
      version: previous ? previous.version + 1 : 1,
    };
    save(updated);
    setDraft(updated);
    setEditing(false);
    setMessage('Черновик сохранён в демо. На сервер ничего не отправлено.');
  }
  function changeStatus(status: 'published' | 'archived') {
    setStatus(draft.id, status);
    setDraft((d) => ({ ...d, status }));
    setConfirm(null);
    setMessage(
      status === 'published'
        ? 'Задание опубликовано в демо.'
        : 'Задание архивировано в демо. Сданные работы и проверки сохранены.',
    );
  }
  const readonly = !editing || !canEdit;
  return (
    <>
      <div className="tw:mb-[20px]">
        <Button
          onClick={() => (dirty && editing ? setConfirm('leave') : onBack())}
        >
          ‹ Банк заданий
        </Button>
      </div>
      <Heading
        title={
          creating && editing ? 'Создание задания' : draft.title || 'Задание'
        }
        description={
          editing
            ? 'Сначала сохраните черновик. Публикация будет доступна в карточке задания.'
            : `${kindLabels[draft.kind]} · ${draft.section} · Версия задания ${draft.version}`
        }
      >
        {!editing && (
          <Badge tone={draft.status === 'published' ? 'green' : 'purple'}>
            {statusLabels[draft.status]}
          </Badge>
        )}
      </Heading>
      {message && (
        <div className="tw:mb-[20px]" role="status">
          <Notice>{message}</Notice>
        </div>
      )}
      {draft.courseVersion !== 3 && (
        <div className="tw:mb-[20px]">
          <Notice warning>
            Задание относится к версии курса {draft.courseVersion}. Публикация в
            текущей версии недоступна.
          </Notice>
        </div>
      )}
      {errors.length > 0 && (
        <div
          ref={errorRef}
          tabIndex={-1}
          role="alert"
          className="tw:mb-[20px] tw:rounded-[14px] tw:border tw:border-solid tw:border-[#b8443c] tw:p-[20px]"
        >
          <strong>Проверьте поля задания</strong>
          <ul>
            {errors.map((error) => (
              <li key={error}>{error}</li>
            ))}
          </ul>
        </div>
      )}
      <div
        className="tw:mb-[24px] tw:flex tw:flex-wrap tw:gap-[8px]"
        role="tablist"
        aria-label="Разделы задания"
      >
        {['Общие сведения', 'Правила выполнения', 'Содержание'].map(
          (label, i) => (
            <button
              key={label}
              role="tab"
              type="button"
              aria-selected={tab === i}
              aria-controls="assignment-tab-content"
              id={`assignment-tab-${i}`}
              className={`tw:rounded-full tw:border tw:border-solid tw:p-[12px_18px] tw:[font:inherit] tw:text-[16px] tw:cursor-pointer tw:focus-visible:outline-2 tw:focus-visible:outline-(--eyebrow) ${tab === i ? 'tw:bg-(--cta) tw:text-(--text-solid) tw:border-(--cta)' : 'tw:bg-(--panel-bg) tw:border-(--line) tw:text-(--muted)'}`}
              onClick={() => setTab(i)}
            >
              {i + 1}. {label}
            </button>
          ),
        )}
      </div>
      <section
        className={panel}
        role="tabpanel"
        id="assignment-tab-content"
        aria-labelledby={`assignment-tab-${tab}`}
      >
        <fieldset
          disabled={readonly}
          className="tw:m-0 tw:grid tw:min-w-0 tw:gap-[24px] tw:border-0 tw:p-0 tw:disabled:opacity-100"
        >
          {tab === 0 && (
            <>
              <h2 className="tw:text-[26px]">Общие сведения</h2>
              <div className="tw:grid tw:grid-cols-2 tw:gap-[20px] tw:max-760:grid-cols-1">
                <Select
                  label="Уровень привязки"
                  value={
                    draft.section === 'Весь курс'
                      ? 'course'
                      : draft.section.startsWith('Модуль')
                        ? 'module'
                        : 'lesson'
                  }
                  onChange={(e) =>
                    patch({
                      section:
                        e.target.value === 'course'
                          ? sections[0]
                          : e.target.value === 'module'
                            ? sections[1]
                            : sections[4],
                    })
                  }
                >
                  <option value="course">Курс</option>
                  <option value="module">Модуль</option>
                  <option value="lesson">Урок</option>
                </Select>
                <Select
                  label="Раздел курса"
                  value={draft.section}
                  onChange={(e) => patch({ section: e.target.value })}
                >
                  {sections.map((s) => (
                    <option key={s}>{s}</option>
                  ))}
                </Select>
              </div>
              <Field label="Название задания">
                <input
                  className={field}
                  value={draft.title}
                  maxLength={200}
                  required
                  onChange={(e) => patch({ title: e.target.value })}
                />
              </Field>
              <Field label="Описание">
                <textarea
                  className={`${field} tw:min-h-[110px]`}
                  value={draft.description}
                  onChange={(e) => patch({ description: e.target.value })}
                />
              </Field>
              <Select
                label="Тип задания"
                value={draft.kind}
                onChange={(e) => {
                  setNextKind(e.target.value as AssignmentKind);
                  setConfirm('kind');
                }}
              >
                {Object.entries(kindLabels).map(([key, label]) => (
                  <option value={key} key={key}>
                    {label}
                  </option>
                ))}
              </Select>
            </>
          )}
          {tab === 1 && (
            <>
              <h2 className="tw:text-[26px]">Правила выполнения</h2>
              <div className="tw:grid tw:grid-cols-3 tw:gap-[20px] tw:max-1180:grid-cols-2 tw:max-760:grid-cols-1">
                <Field label="Максимальный балл">
                  <input
                    className={field}
                    type="number"
                    min="1"
                    value={draft.maxScore}
                    onChange={(e) =>
                      patch({ maxScore: e.target.valueAsNumber })
                    }
                  />
                </Field>
                <Field label="Проходной балл">
                  <input
                    className={field}
                    type="number"
                    min="0"
                    max={draft.maxScore}
                    value={draft.passScore}
                    onChange={(e) =>
                      patch({ passScore: e.target.valueAsNumber })
                    }
                  />
                </Field>
                <Field label="Количество попыток">
                  <input
                    className={field}
                    type="number"
                    min="1"
                    step="1"
                    value={draft.attempts}
                    onChange={(e) =>
                      patch({ attempts: e.target.valueAsNumber })
                    }
                  />
                </Field>
                <Field label="Время, минут (0 — без ограничения)">
                  <input
                    className={field}
                    type="number"
                    min="0"
                    step="1"
                    value={draft.minutes}
                    onChange={(e) => patch({ minutes: e.target.valueAsNumber })}
                  />
                </Field>
                <Field label="Открытие задания">
                  <input
                    className={field}
                    type="datetime-local"
                    value={draft.availableFrom}
                    onChange={(e) => patch({ availableFrom: e.target.value })}
                  />
                </Field>
                <Field label="Дедлайн">
                  <input
                    className={field}
                    type="datetime-local"
                    value={draft.dueAt}
                    onChange={(e) => patch({ dueAt: e.target.value })}
                  />
                </Field>
              </div>
              <label className="tw:flex tw:items-center tw:gap-[10px]">
                <input
                  type="checkbox"
                  checked={draft.required}
                  onChange={(e) => patch({ required: e.target.checked })}
                />
                Обязательное задание
              </label>
              <Notice>
                Даты задаются в часовом поясе{' '}
                {Intl.DateTimeFormat().resolvedOptions().timeZone}. Политика
                проверки настраивается для всего курса.
              </Notice>
            </>
          )}
          {tab === 2 && (
            <>
              <h2 className="tw:text-[26px]">Содержание задания</h2>
              {draft.kind === 'file' ? (
                <>
                  <Field label="Инструкции">
                    <textarea
                      className={`${field} tw:min-h-[200px]`}
                      value={draft.instructions}
                      onChange={(e) => patch({ instructions: e.target.value })}
                    />
                  </Field>
                  <Field label="Критерии оценки (по одному на строку)">
                    <textarea
                      className={`${field} tw:min-h-[130px]`}
                      value={draft.criteria}
                      onChange={(e) => patch({ criteria: e.target.value })}
                    />
                  </Field>
                  <Notice>
                    Учащийся прикрепит файл к ответу. В демо файлы не
                    загружаются и не отправляются.
                  </Notice>
                </>
              ) : (
                <>
                  {draft.questions.map((q, i) => (
                    <article
                      key={q.id}
                      className="tw:grid tw:gap-[16px] tw:rounded-[16px] tw:border tw:border-solid tw:border-(--line) tw:p-[20px]"
                    >
                      <div className="tw:flex tw:items-center tw:justify-between tw:gap-[12px]">
                        <h3 className="tw:text-[15px] tw:font-semibold tw:uppercase tw:tracking-[0.06em] tw:text-(--eyebrow)">
                          Вопрос {String(i + 1).padStart(2, '0')}
                        </h3>
                        {!readonly && (
                          <Button
                            onClick={() =>
                              patch({
                                questions: draft.questions.filter(
                                  (item) => item.id !== q.id,
                                ),
                              })
                            }
                          >
                            Удалить вопрос
                          </Button>
                        )}
                      </div>
                      <Field label="Текст вопроса">
                        <textarea
                          className={field}
                          value={q.text}
                          onChange={(e) =>
                            patchQuestion(i, { text: e.target.value })
                          }
                        />
                      </Field>
                      {draft.kind === 'choice' ? (
                        <>
                          <p className="tw:m-0 tw:text-[14px] tw:text-(--muted)">
                            ВАРИАНТЫ · ОТМЕТЬТЕ ОДИН ПРАВИЛЬНЫЙ
                          </p>
                          {q.options.map((option, j) => (
                            <div
                              key={j}
                              className="tw:flex tw:items-center tw:gap-[12px]"
                            >
                              <input
                                type="radio"
                                name={`correct-${q.id}`}
                                aria-label={`Вопрос ${i + 1}: правильный вариант ${j + 1}`}
                                checked={q.correct === j}
                                onChange={() =>
                                  patchQuestion(i, { correct: j })
                                }
                              />
                              <input
                                className={field}
                                aria-label={`Вопрос ${i + 1}: вариант ${j + 1}`}
                                value={option}
                                onChange={(e) =>
                                  patchQuestion(i, {
                                    options: q.options.map((o, n) =>
                                      n === j ? e.target.value : o,
                                    ),
                                  })
                                }
                              />
                              {!readonly && (
                                <Button
                                  aria-label={`Удалить вариант ${j + 1} вопроса ${i + 1}`}
                                  disabled={q.options.length <= 2}
                                  onClick={() =>
                                    patchQuestion(i, {
                                      options: q.options.filter(
                                        (_, n) => n !== j,
                                      ),
                                      correct:
                                        q.correct === j
                                          ? 0
                                          : q.correct > j
                                            ? q.correct - 1
                                            : q.correct,
                                    })
                                  }
                                >
                                  ×
                                </Button>
                              )}
                            </div>
                          ))}
                          {!readonly && (
                            <Button
                              onClick={() =>
                                patchQuestion(i, {
                                  options: [...q.options, ''],
                                })
                              }
                            >
                              ＋ Добавить вариант
                            </Button>
                          )}
                        </>
                      ) : (
                        <Field label="Эталонный ответ для проверяющего">
                          <textarea
                            className={`${field} tw:min-h-[120px]`}
                            value={q.reference}
                            onChange={(e) =>
                              patchQuestion(i, { reference: e.target.value })
                            }
                          />
                        </Field>
                      )}
                    </article>
                  ))}
                  {!readonly && (
                    <Button
                      onClick={() =>
                        patch({
                          questions: [...draft.questions, newQuestion()],
                        })
                      }
                    >
                      ＋ Добавить вопрос
                    </Button>
                  )}
                </>
              )}
            </>
          )}
        </fieldset>
      </section>
      <footer
        className={`${panel} tw:mt-[24px] tw:flex tw:flex-wrap tw:items-center tw:justify-between tw:gap-[20px]`}
      >
        <div className="tw:text-[16px] tw:text-(--muted)">
          {editing ? (
            <>
              <strong className="tw:block tw:text-(--text)">
                {dirty ? 'Есть несохранённые изменения' : 'Новый черновик'}
              </strong>
              Данные хранятся только в этой вкладке.
            </>
          ) : (
            'Изменение задания создаёт новую версию. Начатые попытки сохраняют свою версию.'
          )}
        </div>
        <div className="tw:flex tw:flex-wrap tw:gap-[10px]">
          {editing ? (
            <>
              <Button onClick={() => (dirty ? setConfirm('leave') : onBack())}>
                Отмена
              </Button>
              <Button primary onClick={saveDraft}>
                {creating ? 'Создать черновик' : 'Сохранить новую версию'}
              </Button>
            </>
          ) : (
            canEdit && (
              <>
                <Button
                  onClick={() => {
                    setEditing(true);
                    setStoredDraft(draft);
                  }}
                >
                  Редактировать
                </Button>
                {draft.status !== 'archived' && (
                  <Button onClick={() => setConfirm('archive')}>
                    Архивировать
                  </Button>
                )}
                {draft.status !== 'published' && (
                  <Button
                    primary
                    disabled={draft.courseVersion !== 3}
                    onClick={() => setConfirm('publish')}
                  >
                    {draft.status === 'archived'
                      ? 'Опубликовать повторно'
                      : 'Опубликовать'}
                  </Button>
                )}
              </>
            )
          )}
        </div>
      </footer>
      <ConfirmDialog
        open={confirm !== null}
        title={
          confirm === 'leave'
            ? 'Есть несохранённые изменения'
            : confirm === 'kind'
              ? 'Изменить тип задания?'
              : confirm === 'publish'
                ? 'Опубликовать задание?'
                : 'Архивировать задание?'
        }
        description={
          confirm === 'leave'
            ? 'Если уйти, изменения формы будут удалены. Сохранённое задание останется.'
            : confirm === 'kind'
              ? 'Содержимое текущего типа будет очищено.'
              : confirm === 'publish'
                ? 'В демо задание станет доступно для новых попыток.'
                : 'Новые попытки будут недоступны. Работы учащихся и история проверок останутся.'
        }
        confirmLabel={
          confirm === 'leave' ? 'Уйти без сохранения' : 'Подтвердить'
        }
        onCancel={() => setConfirm(null)}
        onConfirm={() => {
          if (confirm === 'leave') {
            setStoredDraft(null);
            onBack();
          } else if (confirm === 'kind') {
            patch({
              kind: nextKind,
              questions: [newQuestion()],
              instructions: '',
              criteria: '',
            });
            setConfirm(null);
          } else if (confirm === 'publish') changeStatus('published');
          else if (confirm === 'archive') changeStatus('archived');
        }}
      />
    </>
  );
}
