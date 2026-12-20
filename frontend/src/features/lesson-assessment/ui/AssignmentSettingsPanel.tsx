import { useEffect, useState } from 'react';
import { asRecord, jsonRequest, requestJson } from '@/shared/api';
import { ConfirmDialog } from '@/shared/ui/confirm-dialog';
import {
  primaryActionClass,
  secondaryActionClass,
} from '@/shared/ui/form-controls';

const fields = [
  [
    'practiceEnabled',
    'Практические задания',
    'Учащиеся могут начинать практику с загрузкой файла.',
  ],
  ['testsEnabled', 'Тесты', 'Тесты с выбором ответа и с развёрнутым ответом.'],
] as const;
type Setting = (typeof fields)[number][0];
type Values = Partial<
  Record<
    Setting | 'evaluationPolicy' | 'poolSize' | 'creationPolicy',
    boolean | number | string
  >
>;

export function AssignmentSettingsPanel({
  courseVersionId,
  courseTitle,
}: {
  courseVersionId: string;
  courseTitle?: string;
}) {
  return (
    <Settings
      key={courseVersionId}
      courseVersionId={courseVersionId}
      courseTitle={courseTitle}
    />
  );
}
function Settings({
  courseVersionId,
  courseTitle,
}: {
  courseVersionId: string;
  courseTitle?: string;
}) {
  const [loading, setLoading] = useState(true);
  const [revision, retry] = useState(0);
  const [confirm, setConfirm] = useState(false);
  const [values, setValues] = useState<Values>({});
  const [original, setOriginal] = useState<Values>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  useEffect(() => {
    setLoading(true);
    setError('');
    const controller = new AbortController();
    void requestJson(
      `/versions/${encodeURIComponent(courseVersionId)}/assignment-settings`,
      { signal: controller.signal, cache: 'no-store' },
    )
      .then((response) => {
        const source = asRecord(response);
        const next: Values = {};
        for (const [key] of fields)
          if (typeof source[key] === 'boolean') next[key] = source[key];
        for (const key of ['creationPolicy', 'evaluationPolicy'] as const)
          if (typeof source[key] === 'string') next[key] = source[key];
        if (typeof source.poolSize === 'number')
          next.poolSize = source.poolSize;
        if (!controller.signal.aborted) {
          setValues(next);
          setOriginal(next);
        }
      })
      .catch(() => {
        if (!controller.signal.aborted)
          setError('Не удалось загрузить настройки заданий.');
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [courseVersionId, revision]);

  const patch: Values = {};
  for (const key of Object.keys(values) as (keyof Values)[]) {
    if (values[key] !== original[key] && values[key] !== undefined)
      patch[key] = values[key];
  }
  const dirty = Object.keys(patch).length > 0;
  async function save() {
    if (!dirty || busy) return;
    setBusy(true);
    setError('');
    setNotice('');
    try {
      await jsonRequest(
        `/versions/${encodeURIComponent(courseVersionId)}/assignment-settings`,
        'PATCH',
        patch,
      );
      setOriginal(values);
      setNotice(
        'Настройки сохранены. Уже начатые попытки сохраняют свои условия.',
      );
    } catch (reason) {
      setError(
        reason instanceof Error
          ? reason.message
          : 'Не удалось сохранить настройки.',
      );
    } finally {
      setBusy(false);
      setConfirm(false);
    }
  }
  return (
    <section className="tw:grid tw:min-w-0 tw:gap-[24px] tw:text-(--heading)">
      <header className="tw:text-[14px]">
        <h1 className="tw:mt-0 tw:mb-[12px] tw:text-[28px] tw:font-bold">
          Настройки заданий
        </h1>
        <p className="tw:m-0 tw:text-(--muted)">
          Настройки применяются ко всему курсу
          {courseTitle ? ` «${courseTitle}»` : ''}.
        </p>
      </header>
      {loading ? (
        <p role="status">Загружаем настройки…</p>
      ) : !Object.keys(original).length ? (
        <div role="alert">
          <p>{error || 'Настройки недоступны.'}</p>
          <button
            className={secondaryActionClass}
            type="button"
            onClick={() => retry((n) => n + 1)}
          >
            Повторить
          </button>
        </div>
      ) : (
        <>
          <fieldset
            disabled={busy}
            onChange={() => {
              setNotice('');
              setError('');
            }}
            className="tw:m-0 tw:grid tw:min-w-0 tw:gap-[24px] tw:border-0 tw:p-0"
          >
            <section className="tw:grid tw:gap-[12px] tw:rounded-[18px] tw:border tw:border-solid tw:border-(--line) tw:bg-(--panel-bg) tw:p-[24px] tw:text-[15px]">
              <h2 className="tw:m-0 tw:text-[19px]">Типы заданий</h2>
              {fields.map(([key, label, description]) => (
                <label
                  key={key}
                  className="tw:flex tw:items-center tw:justify-between tw:gap-[18px] tw:rounded-[12px] tw:min-h-[68px]"
                >
                  <span className="tw:grid tw:gap-[8px]">
                    <strong>{label}</strong>
                    <small className="tw:text-(--muted)">{description}</small>
                  </span>
                  <span className="tw:relative tw:block tw:h-[26px] tw:w-[46px] tw:shrink-0">
                    <input
                      type="checkbox"
                      role="switch"
                      disabled={values[key] === undefined}
                      aria-label={label}
                      className="tw:peer tw:sr-only"
                      checked={values[key] === true}
                      onChange={(event) =>
                        setValues((current) => ({
                          ...current,
                          [key]: event.target.checked,
                        }))
                      }
                    />
                    <span className="tw:absolute tw:inset-0 tw:rounded-full tw:bg-(--line) tw:transition-colors tw:peer-checked:bg-(--cta) tw:peer-focus-visible:outline-2 tw:peer-focus-visible:outline-offset-2 tw:peer-focus-visible:outline-(--ink-accent) tw:peer-disabled:opacity-50" />
                    <span className="tw:absolute tw:top-[3px] tw:left-[3px] tw:size-[20px] tw:rounded-full tw:bg-(--heading) tw:transition-transform tw:peer-checked:translate-x-[20px]" />
                  </span>
                </label>
              ))}
              <p className="tw:m-0 tw:text-[13px] tw:text-(--muted)">
                Отключение типа запрещает новые попытки, но не отменяет начатые.
              </p>
            </section>
            <section className="tw:grid tw:gap-[12px] tw:rounded-[18px] tw:border tw:border-solid tw:border-(--line) tw:bg-(--panel-bg) tw:p-[24px] tw:text-[15px]">
              <h2 className="tw:m-0 tw:text-[19px]">Кто проверяет работы</h2>
              {(
                [
                  [
                    'TEACHER_ONLY',
                    'Только преподаватель',
                    'В очередь попадают сданные работы без преподавательского ревью.',
                  ],
                  [
                    'AI_ONLY',
                    'Только AI',
                    'Ручная очередь не формируется. Работы доступны во «Всех попытках».',
                  ],
                  [
                    'HYBRID',
                    'AI + преподаватель',
                    'В очередь попадают работы с готовым AI-ревью и без завершённого преподавательского.',
                  ],
                ] as const
              ).map(([value, label, description]) => (
                <label
                  key={value}
                  className={`tw:flex tw:items-center tw:gap-[14px] tw:rounded-[12px] tw:border tw:border-solid tw:p-[20px] ${String(values.evaluationPolicy).toUpperCase() === value ? 'tw:border-(--ink-accent) tw:bg-[rgba(var(--accent-rgb),0.14)]' : 'tw:border-(--line) tw:bg-(--surface)'}`}
                >
                  <input
                    type="radio"
                    className="tw:size-[18px] tw:shrink-0 tw:accent-(--ink-accent)"
                    disabled={original.evaluationPolicy === undefined}
                    name="evaluation-policy"
                    value={value}
                    checked={
                      String(values.evaluationPolicy).toUpperCase() === value
                    }
                    onChange={() =>
                      setValues((current) => ({
                        ...current,
                        evaluationPolicy:
                          String(original.evaluationPolicy) ===
                          String(original.evaluationPolicy).toLowerCase()
                            ? value.toLowerCase()
                            : value,
                      }))
                    }
                  />
                  <span className="tw:grid tw:gap-[8px]">
                    <strong>{label}</strong>
                    <small className="tw:text-(--muted)">{description}</small>
                  </span>
                </label>
              ))}
            </section>
            {values.evaluationPolicy !== original.evaluationPolicy && (
              <aside className="tw:rounded-[12px] tw:bg-(--surface) tw:p-[20px]">
                <strong>Изменение политики</strong>
                <p className="tw:mb-0 tw:text-[13px] tw:text-(--muted)">
                  Новая политика может повлиять на сданные, но ещё не
                  обработанные работы.
                </p>
              </aside>
            )}
          </fieldset>
          {error && <p role="alert">{error}</p>}
          {notice && <p role="status">{notice}</p>}
          <footer className="tw:flex tw:flex-wrap tw:items-center tw:justify-between tw:gap-[12px]">
            <span className="tw:text-[13px] tw:text-(--muted)">
              {dirty
                ? 'Есть несохранённые изменения'
                : 'Нет несохранённых изменений'}
            </span>
            <div className="tw:flex tw:flex-wrap tw:gap-[12px]">
              <button
                type="button"
                className={secondaryActionClass}
                disabled={!dirty || busy}
                onClick={() => {
                  setValues(original);
                  setError('');
                  setNotice('');
                }}
              >
                Отменить
              </button>
              <button
                className={primaryActionClass}
                type="button"
                disabled={busy || !dirty}
                onClick={() => setConfirm(true)}
              >
                {busy ? 'Сохраняем…' : 'Сохранить настройки'}
              </button>
            </div>
          </footer>
          <ConfirmDialog
            open={confirm}
            title="Сохранить настройки?"
            description="Отключение типа запрещает новые попытки, но не отменяет начатые. Изменение политики может повлиять на сданные, но ещё не обработанные работы."
            cancelLabel="Вернуться"
            confirmLabel="Сохранить"
            onCancel={() => setConfirm(false)}
            onConfirm={save}
          />
        </>
      )}
    </section>
  );
}
