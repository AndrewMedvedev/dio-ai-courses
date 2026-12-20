import { useEffect, useMemo, useState } from 'react';
import { asRecord, asRecords, type RawApiRecord } from '@/shared/api';
import { toText } from '@/shared/lib/text';
import {
  formControl,
  formSelect,
  primaryActionClass,
  secondaryActionClass,
} from '@/shared/ui/form-controls';
import { ConfirmDialog } from '@/shared/ui/confirm-dialog';
import type { LearningCourse } from '@/entities/course';
import type { AssessmentUnitType } from '../api/assessment-api';
import {
  deleteDraftAssignment,
  getLatestAssignmentVersion,
  listUnitAssignments,
  updateAssignmentStatus,
} from '../api/assessment-api';
import { AssignmentEditor } from './AssignmentEditor';

type Unit = { unitType: AssessmentUnitType; id: string; title: string };
type Row = { assignment: RawApiRecord; unit: Unit };
const levels = { COURSE_VERSION: 'Курс', MODULE: 'Модуль', LESSON: 'Урок' };
const formats = {
  MULTIPLE_CHOICE: 'Тест с выбором ответа',
  DETAILED_ANSWER: 'Тест с развёрнутым ответом',
  PRACTICE: 'Практика с загрузкой файла',
};
type Format = keyof typeof formats;
const unitKey = (unit: Unit) => unit.unitType + ':' + unit.id;
const formatOf = (item: RawApiRecord) => {
  const content = asRecord(item.content);
  const type = toText(
    item.type ?? item.assignmentType ?? item.assignment_type ?? content.type,
  ).toUpperCase();
  return type === 'TEST'
    ? toText(
        item.testType ??
          item.test_type ??
          content.testType ??
          content.test_type,
      ).toUpperCase() || 'TEST'
    : type;
};
const actions = {
  publish: [
    'Опубликовать задание?',
    'Если в разделе несколько опубликованных заданий одного типа, система случайно выбирает одно из них для новой попытки.',
    'Опубликовать',
  ],
  archive: [
    'Архивировать задание?',
    'Задание перестанет выдаваться в новых попытках. Уже начатые попытки и результаты сохраняются.',
    'Архивировать',
  ],
  restore: [
    'Опубликовать архивное?',
    'Если версия задания не совпадает с версией курса, задание не будет выдаваться в новых попытках.',
    'Опубликовать',
  ],
  delete: [
    'Удалить черновик?',
    'Восстановить черновик будет нельзя.',
    'Удалить черновик',
  ],
};
const compact = ' tw:min-h-[36px]! tw:px-[14px]! tw:py-[7px]! tw:text-[13px]!';
const sourceOf = (item: RawApiRecord) =>
  toText(item.source ?? item.creatorType ?? item.creator_type).toUpperCase();
const labelStatus = (value: unknown) => {
  const status = toText(value).toUpperCase();
  return status === 'PUBLISHED'
    ? 'Опубликовано'
    : status === 'ARCHIVED'
      ? 'В архиве'
      : status === 'DRAFT'
        ? 'Черновик'
        : toText(value) || '—';
};

export function AssessmentBank({ course }: { course: LearningCourse }) {
  const units = useMemo<Unit[]>(() => {
    const result: Unit[] = [];
    if (course.versionId)
      result.push({
        unitType: 'COURSE_VERSION',
        id: course.versionId,
        title: course.title,
      });
    for (const module of course.blocks) {
      result.push({ unitType: 'MODULE', id: module.id, title: module.title });
      for (const lesson of module.lessons)
        result.push({
          unitType: 'LESSON',
          id: lesson.id,
          title: `${module.title} · ${lesson.title}`,
        });
    }
    return result;
  }, [course]);
  const [rows, setRows] = useState<Row[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [revision, setRevision] = useState(0);
  const [query, setQuery] = useState('');
  const [unitFilter, setUnitFilter] = useState('all');
  const [typeFilter, setTypeFilter] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');
  const [sourceFilter, setSourceFilter] = useState('all');
  const [page, setPage] = useState(1);
  const [editor, setEditor] = useState<{
    unit: Unit;
    id?: string;
    version?: RawApiRecord;
    assignment?: RawApiRecord;
  } | null>(null);
  const [format, setFormat] = useState<Format>('PRACTICE');
  const [pending, setPending] = useState<{
    row: Row;
    action: keyof typeof actions;
  } | null>(null);
  const pageSize = 10;

  useEffect(() => {
    const controller = new AbortController();
    let next = 0;
    setBusy(true);
    setRows([]);
    setError('');
    void Promise.all(
      Array.from({ length: Math.min(4, units.length) }, async () => {
        while (next < units.length && !controller.signal.aborted) {
          const unit = units[next++];
          let currentPage = 1;
          let more = true;
          while (more && currentPage <= 100 && !controller.signal.aborted) {
            try {
              const response = await listUnitAssignments(
                unit.unitType,
                unit.id,
                currentPage,
                50,
                controller.signal,
              );
              const items: RawApiRecord[] = [];
              for (const assignment of asRecords(
                response.items ?? response.results ?? response,
              )) {
                if (controller.signal.aborted) return;
                try {
                  const version = await getLatestAssignmentVersion(
                    toText(assignment.id),
                    controller.signal,
                  );
                  items.push({
                    ...assignment,
                    title: version.title,
                    version: version.version,
                    content: version.content,
                    rules: version.rules,
                    latestVersion: version,
                  });
                } catch {
                  if (controller.signal.aborted) return;
                  setError(
                    `Не удалось загрузить версию задания: ${unit.title}.`,
                  );
                  items.push(assignment);
                }
              }
              if (controller.signal.aborted) return;
              setRows((previous) => {
                const found = new Set(
                  previous.map(
                    (row) =>
                      `${row.unit.unitType}:${row.unit.id}:${toText(row.assignment.id)}`,
                  ),
                );
                const additions = items
                  .filter((item) => item.id)
                  .filter(
                    (item) =>
                      !found.has(
                        `${unit.unitType}:${unit.id}:${toText(item.id)}`,
                      ),
                  )
                  .map((assignment) => ({ assignment, unit }));
                return [...previous, ...additions];
              });
              const meta = asRecord(response.meta);
              more = Boolean(
                meta.hasNext ??
                meta.has_next ??
                response.hasNext ??
                response.has_next,
              );
              currentPage += 1;
            } catch {
              more = false;
              if (!controller.signal.aborted)
                setError(
                  (current) =>
                    current || `Не удалось загрузить задания: ${unit.title}.`,
                );
            }
          }
        }
      }),
    ).finally(() => {
      if (!controller.signal.aborted) setBusy(false);
    });
    return () => controller.abort();
  }, [units, revision]);

  const filtered = rows.filter(({ assignment, unit }) => {
    const name = toText(assignment.title ?? assignment.name).toLowerCase();
    const kind = formatOf(assignment);
    const status = toText(assignment.status).toUpperCase();
    const source = sourceOf(assignment);
    return (
      (!query || name.includes(query.trim().toLowerCase())) &&
      (unitFilter === 'all' || unitKey(unit) === unitFilter) &&
      (typeFilter === 'all' ||
        kind === typeFilter ||
        (typeFilter === 'TEST' &&
          (kind === 'MULTIPLE_CHOICE' || kind === 'DETAILED_ANSWER'))) &&
      (statusFilter === 'all' || status === statusFilter) &&
      (sourceFilter === 'all' || source === sourceFilter)
    );
  });
  const pages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const current = Math.min(page, pages);
  const visible = filtered.slice((current - 1) * pageSize, current * pageSize);
  function refresh(message: string) {
    setEditor(null);
    setNotice(message);
    setPage(1);
    setRevision((v) => v + 1);
  }
  async function confirmAction() {
    if (!pending) return;
    const { row, action } = pending;
    const id = toText(row.assignment.id);
    if (action === 'delete') await deleteDraftAssignment(id);
    else
      await updateAssignmentStatus(
        id,
        action === 'archive' ? 'archive' : 'publish',
      );
    setPending(null);
    refresh(
      action === 'delete'
        ? 'Черновик удалён.'
        : action === 'archive'
          ? 'Задание архивировано.'
          : 'Задание опубликовано.',
    );
  }
  function openCard({ assignment, unit }: Row) {
    const version = asRecord(assignment.latestVersion);
    const kind = formatOf(assignment);
    if (
      !version.content ||
      (kind !== 'PRACTICE' &&
        kind !== 'MULTIPLE_CHOICE' &&
        kind !== 'DETAILED_ANSWER')
    ) {
      setError('Не удалось загрузить содержание задания.');
      return;
    }
    setError('');
    setNotice('');
    setFormat(kind);
    setEditor({ unit, id: toText(assignment.id), version, assignment });
  }

  const dialog = pending && (
    <ConfirmDialog
      open
      cancelLabel="Вернуться"
      className="tw:w-[min(756px,94vw)]! tw:max-w-[94vw]!"
      eyebrow={toText(
        pending.row.assignment.title ?? pending.row.assignment.name,
      )}
      title={actions[pending.action][0]}
      description={actions[pending.action][1]}
      confirmLabel={actions[pending.action][2]}
      danger={pending.action === 'delete' || pending.action === 'archive'}
      onCancel={() => setPending(null)}
      onConfirm={confirmAction}
    />
  );
  function rowActions(row: Row) {
    const status = toText(row.assignment.status).toUpperCase();
    return (
      <div className="tw:flex tw:flex-wrap tw:gap-[6px]">
        {(['publish', 'restore', 'archive', 'delete'] as const).map(
          (action) => {
            if (
              status !==
              {
                publish: 'DRAFT',
                restore: 'ARCHIVED',
                archive: 'PUBLISHED',
                delete: 'DRAFT',
              }[action]
            )
              return null;
            return (
              <button
                key={action}
                type="button"
                className={secondaryActionClass + compact}
                disabled={busy}
                onClick={() => setPending({ row, action })}
              >
                {action === 'delete' ? 'Удалить' : actions[action][2]}
              </button>
            );
          },
        )}
      </div>
    );
  }
  if (editor) {
    const row = { assignment: editor.assignment ?? {}, unit: editor.unit };
    const status = toText(row.assignment.status).toUpperCase();
    return (
      <>
        {dialog}
        <AssignmentEditor
          unitId={editor.unit.id}
          unitType={editor.unit.unitType}
          kind={format === 'PRACTICE' ? 'practice' : 'test'}
          bank={{
            format,
            version: editor.version,
            id: editor.id,
            status: labelStatus(status),
            actions: rowActions(row),
            onClose: () => setEditor(null),
            onSaved: refresh,
            fields: (
              <div className="tw:grid tw:grid-cols-[minmax(160px,220px)_1fr] tw:gap-[16px] tw:max-760:grid-cols-1">
                <label>
                  Уровень привязки
                  <select
                    className={formSelect + ' tw:mt-[6px]'}
                    disabled={!!editor.id}
                    value={editor.unit.unitType}
                    onChange={(e) => {
                      const unit = units.find(
                        (u) => u.unitType === e.target.value,
                      );
                      if (unit) setEditor({ unit });
                    }}
                  >
                    {Object.entries(levels).map(([key, title]) => (
                      <option
                        key={key}
                        value={key}
                        disabled={!units.some((u) => u.unitType === key)}
                      >
                        {title}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Раздел курса
                  <select
                    className={formSelect + ' tw:mt-[6px]'}
                    disabled={!!editor.id}
                    value={unitKey(editor.unit)}
                    onChange={(e) => {
                      const unit = units.find(
                        (u) => unitKey(u) === e.target.value,
                      );
                      if (unit) setEditor({ unit });
                    }}
                  >
                    {units
                      .filter((u) => u.unitType === editor.unit.unitType)
                      .map((u) => (
                        <option key={unitKey(u)} value={unitKey(u)}>
                          {u.title}
                        </option>
                      ))}
                  </select>
                </label>
                <label className="tw:col-span-full">
                  Тип задания
                  <select
                    className={formSelect + ' tw:mt-[6px]'}
                    disabled={!!editor.id}
                    value={format}
                    onChange={(e) => setFormat(e.target.value as Format)}
                  >
                    {Object.entries(formats).map(([key, title]) => (
                      <option key={key} value={key}>
                        {title}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
            ),
          }}
        />
      </>
    );
  }
  return (
    <section className="tw:grid tw:min-w-0 tw:gap-[22px] tw:text-(--heading)">
      {dialog}
      <header className="tw:flex tw:flex-wrap tw:items-center tw:justify-between tw:gap-[14px] tw:text-[14px]">
        <div className="tw:w-full">
          <h1 className="tw:m-0 tw:text-[28px] tw:leading-[42px] tw:max-760:text-[22px]">
            Банк заданий
          </h1>
          <p className="tw:mt-[9px] tw:mb-0 tw:leading-[21px] tw:text-(--muted)">
            Все задания курса: содержание, версии и доступность для новых
            попыток.
          </p>
        </div>
        <strong className="tw:text-(--muted)">
          Всего заданий: {rows.length}
        </strong>
        <button
          type="button"
          className={
            primaryActionClass +
            ' tw:w-[224px] tw:justify-between! tw:text-[14px]! tw:py-[10px]!'
          }
          disabled={!units.length}
          onClick={() => {
            setFormat('PRACTICE');
            setEditor({
              unit: units.find((u) => unitKey(u) === unitFilter) ?? units[0],
            });
          }}
        >
          Создать задание<span aria-hidden="true">→</span>
        </button>
      </header>
      <div className="tw:grid tw:grid-cols-[1.2fr_1.28fr_1.2fr_1fr_1fr] tw:gap-[12px] tw:text-[12px] tw:text-(--muted) tw:[&_:is(input,select)]:border-(--line) tw:[&_:is(input,select)]:bg-(--code-bg) tw:dark:[&_:is(input,select)]:bg-(--panel-bg) tw:font-semibold tw:[&_label]:min-w-0 tw:[&_input]:text-[14px] tw:[&_select]:text-[14px] tw:max-1100:grid-cols-2 tw:max-600:grid-cols-1">
        <label className="tw:grid tw:gap-[6px]">
          Поиск
          <input
            className={formControl}
            value={query}
            onChange={(event) => {
              setQuery(event.target.value);
              setPage(1);
            }}
            placeholder="Название задания"
          />
        </label>
        <label className="tw:grid tw:gap-[6px]">
          Раздел
          <select
            className={formSelect}
            value={unitFilter}
            onChange={(event) => {
              setUnitFilter(event.target.value);
              setPage(1);
            }}
          >
            <option value="all">Все разделы</option>
            {units.map((unit) => (
              <option key={`${unit.unitType}:${unit.id}`} value={unitKey(unit)}>
                {unit.title}
              </option>
            ))}
          </select>
        </label>
        <label className="tw:grid tw:gap-[6px]">
          Тип
          <select
            className={formSelect}
            value={typeFilter}
            onChange={(event) => {
              setTypeFilter(event.target.value);
              setPage(1);
            }}
          >
            <option value="all">Все типы</option>
            <option value="TEST">Все тесты</option>
            <option value="MULTIPLE_CHOICE">Выбор ответа</option>
            <option value="DETAILED_ANSWER">Развёрнутый ответ</option>
            <option value="PRACTICE">Практика</option>
          </select>
        </label>
        <label className="tw:grid tw:gap-[6px]">
          Статус
          <select
            className={formSelect}
            value={statusFilter}
            onChange={(event) => {
              setStatusFilter(event.target.value);
              setPage(1);
            }}
          >
            <option value="all">Все статусы</option>
            <option value="DRAFT">Черновик</option>
            <option value="PUBLISHED">Опубликовано</option>
            <option value="ARCHIVED">В архиве</option>
          </select>
        </label>
        <label className="tw:grid tw:gap-[6px]">
          Источник
          <select
            className={formSelect}
            value={sourceFilter}
            onChange={(event) => {
              setSourceFilter(event.target.value);
              setPage(1);
            }}
          >
            <option value="all">Все источники</option>
            <option value="TEACHER">Учитель</option>
            <option value="AI">AI</option>
          </select>
        </label>
      </div>
      {error && (
        <p
          role="alert"
          className="tw:rounded-[12px] tw:bg-(--surface) tw:p-[14px]"
        >
          {error}{' '}
          <button
            type="button"
            className={secondaryActionClass + compact}
            disabled={busy}
            onClick={() => setRevision((v) => v + 1)}
          >
            Повторить загрузку
          </button>
        </p>
      )}
      {notice && <p role="status">{notice}</p>}

      <div className="tw:min-w-0 tw:overflow-x-auto tw:bg-(--panel-bg) tw:rounded-[18px] tw:border tw:border-solid tw:border-(--line)">
        <table className="tw:w-full tw:min-w-[920px] tw:text-[12px] tw:[&_td]:h-[72px] tw:[&_td]:box-border tw:[&_th]:h-[64px] tw:[&_th]:box-border tw:[&_th:first-child]:w-[24%] tw:[&_th:nth-child(3)]:w-[19%] tw:[&_td]:border-0 tw:[&_td]:border-b tw:[&_td]:border-solid tw:[&_td]:border-(--line) tw:border-collapse tw:text-left">
          <thead className="tw:bg-(--panel-bg)">
            <tr>
              {[
                'Название',
                'Тип',
                'Раздел',
                'Статус',
                'Источник',
                'Версия',
                'Дедлайн',
              ].map((title) => (
                <th
                  key={title}
                  className="tw:border-0 tw:border-b tw:border-solid tw:border-(--line) tw:px-[16px] tw:py-[14px] tw:text-[13px] tw:text-(--muted)"
                >
                  {title}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {visible.map((row) => {
              const { assignment, unit } = row;
              const status = toText(assignment.status).toUpperCase();
              const kind = formatOf(assignment);
              const due = Date.parse(toText(asRecord(assignment.rules).dueAt));
              return (
                <tr
                  key={`${unit.unitType}:${unit.id}:${toText(assignment.id)}`}
                  onClick={() => openCard(row)}
                  className="tw:cursor-pointer tw:hover:bg-(--surface) tw:focus-within:bg-(--surface)"
                >
                  <td className="tw:px-[16px] tw:py-[14px]">
                    <button
                      type="button"
                      className="tw:cursor-pointer tw:border-0 tw:bg-transparent tw:p-0 tw:text-left tw:text-[13px] tw:font-semibold tw:wrap-anywhere tw:text-(--heading) tw:focus-visible:outline-2 tw:focus-visible:outline-(--ink-accent) tw:hover:underline"
                    >
                      {toText(assignment.title ?? assignment.name) ||
                        'Открыть задание'}
                    </button>
                  </td>
                  <td className="tw:p-[12px]">
                    {kind === 'PRACTICE'
                      ? 'Практика'
                      : kind === 'MULTIPLE_CHOICE'
                        ? 'Выбор ответа'
                        : kind === 'DETAILED_ANSWER'
                          ? 'Развёрнутый ответ'
                          : kind === 'TEST'
                            ? 'Тест'
                            : '—'}
                  </td>
                  <td className="tw:p-[12px]">
                    <small className="tw:block tw:text-(--muted)">
                      {levels[unit.unitType]}
                    </small>
                    {unit.title}
                  </td>
                  <td className="tw:p-[12px]">
                    <span
                      className={
                        'tw:inline-block tw:box-border tw:min-w-[110px] tw:rounded-[8px] tw:px-[9px] tw:py-[7px] tw:whitespace-nowrap tw:text-[11px] tw:font-bold ' +
                        (status === 'PUBLISHED'
                          ? 'tw:bg-(--home-practice-bg) tw:text-(--home-practice-text)'
                          : status === 'DRAFT'
                            ? 'tw:bg-[rgba(var(--success-rgb),0.18)] tw:text-(--success-text)'
                            : 'tw:bg-(--surface) tw:text-(--muted)')
                      }
                    >
                      {labelStatus(status)}
                    </span>
                  </td>
                  <td className="tw:px-[16px] tw:py-[14px]">
                    {sourceOf(assignment) === 'TEACHER'
                      ? 'Учитель'
                      : sourceOf(assignment) || '—'}
                  </td>
                  <td className="tw:px-[16px] tw:py-[14px]">
                    {toText(assignment.version ?? assignment.currentVersion) ||
                      '—'}
                  </td>
                  <td className="tw:px-[16px] tw:py-[14px]">
                    {Number.isFinite(due)
                      ? new Date(due).toLocaleString('ru-RU', {
                          day: 'numeric',
                          month: 'short',
                          hour: '2-digit',
                          minute: '2-digit',
                        })
                      : '—'}
                  </td>
                </tr>
              );
            })}
            {!visible.length && (
              <tr>
                <td
                  colSpan={7}
                  className="tw:p-[28px] tw:text-center tw:text-(--muted)"
                >
                  {busy ? (
                    'Загружаем задания…'
                  ) : !rows.length ? (
                    error ? (
                      'Список недоступен'
                    ) : (
                      'В банке пока нет заданий'
                    )
                  ) : (
                    <>
                      Ничего не найдено.{' '}
                      <button
                        className={secondaryActionClass + compact}
                        type="button"
                        onClick={() => {
                          setQuery('');
                          setUnitFilter('all');
                          setTypeFilter('all');
                          setStatusFilter('all');
                          setSourceFilter('all');
                          setPage(1);
                        }}
                      >
                        Сбросить фильтры
                      </button>
                    </>
                  )}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      <footer className="tw:text-[12px] tw:font-semibold tw:flex tw:flex-wrap tw:items-center tw:justify-between tw:gap-[12px]">
        <span>
          {filtered.length
            ? `${(current - 1) * pageSize + 1}–${Math.min(current * pageSize, filtered.length)} из ${filtered.length}`
            : '0 заданий'}
        </span>
        <div className="tw:flex tw:gap-[8px]">
          <button
            type="button"
            className={
              secondaryActionClass +
              compact +
              ' tw:min-w-[100px] tw:border-(--line)! tw:bg-(--panel-bg)! tw:text-(--heading)!'
            }
            disabled={current <= 1}
            onClick={() => setPage(current - 1)}
          >
            Назад
          </button>
          <button
            type="button"
            className={
              secondaryActionClass +
              compact +
              ' tw:min-w-[100px] tw:border-(--line)! tw:bg-(--panel-bg)! tw:text-(--heading)!'
            }
            disabled={current >= pages}
            onClick={() => setPage(current + 1)}
          >
            Вперёд
          </button>
        </div>
      </footer>
    </section>
  );
}
