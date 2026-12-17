import { useState } from 'react';
import { formatDate } from '../lib/format';
import { useTeacherDemo } from '../model/store';
import {
  kindLabels,
  sections,
  statusLabels,
  type Assignment,
} from '../model/types';
import {
  Badge,
  Button,
  Empty,
  field,
  Field,
  Heading,
  Notice,
  Pagination,
  Select,
} from './controls';

export function AssignmentBank({
  scope,
  onOpen,
  onCreate,
  canEdit,
}: {
  scope: string;
  onOpen: (assignment: Assignment) => void;
  onCreate: () => void;
  canEdit: boolean;
}) {
  const assignments = useTeacherDemo((s) => s.assignments);
  const [search, setSearch] = useState('');
  const [section, setSection] = useState('');
  const [kind, setKind] = useState('');
  const [status, setStatus] = useState('');
  const [source, setSource] = useState('');
  const [page, setPage] = useState(1);
  const filtered = assignments.filter(
    (a) =>
      a.title.toLocaleLowerCase().includes(search.trim().toLocaleLowerCase()) &&
      (!section || a.section === section) &&
      (!scope || scope === a.section) &&
      (!kind || a.kind === kind) &&
      (!status || a.status === status) &&
      (!source || a.source === source),
  );
  const currentPage = Math.min(
    page,
    Math.max(1, Math.ceil(filtered.length / 5)),
  );
  return (
    <>
      <Heading
        title="Банк заданий"
        description="Все задания курса: содержание, версии и доступность для новых попыток."
      />
      <div className="tw:mb-[24px] tw:flex tw:flex-wrap tw:items-center tw:justify-between tw:gap-[16px]">
        <span className="tw:text-[16px] tw:text-(--muted)">
          {filtered.length} заданий
        </span>
        {canEdit && (
          <Button primary onClick={onCreate}>
            Создать задание <span aria-hidden="true">＋</span>
          </Button>
        )}
      </div>
      <div className="tw:mb-[24px] tw:grid tw:grid-cols-[repeat(auto-fit,minmax(min(100%,240px),1fr))] tw:gap-[16px] tw:max-760:grid-cols-1">
        <Field label="Поиск">
          <input
            className={field}
            placeholder="Название задания"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
          />
        </Field>
        <Select
          label="Раздел"
          value={section}
          onChange={(e) => {
            setSection(e.target.value);
            setPage(1);
          }}
        >
          <option value="">Все разделы</option>
          {sections.map((s) => (
            <option key={s}>{s}</option>
          ))}
        </Select>
        <Select
          label="Тип"
          value={kind}
          onChange={(e) => {
            setKind(e.target.value);
            setPage(1);
          }}
        >
          <option value="">Все типы</option>
          {Object.entries(kindLabels).map(([v, label]) => (
            <option key={v} value={v}>
              {label}
            </option>
          ))}
        </Select>
        <Select
          label="Статус"
          value={status}
          onChange={(e) => {
            setStatus(e.target.value);
            setPage(1);
          }}
        >
          <option value="">Все статусы</option>
          {Object.entries(statusLabels).map(([v, label]) => (
            <option key={v} value={v}>
              {label}
            </option>
          ))}
        </Select>
        <Select
          label="Источник"
          value={source}
          onChange={(e) => {
            setSource(e.target.value);
            setPage(1);
          }}
        >
          <option value="">Все источники</option>
          <option value="teacher">Учитель</option>
          <option value="ai">ИИ</option>
        </Select>
      </div>
      {filtered.some((a) => a.courseVersion !== 3) && (
        <div className="tw:mb-[24px]">
          <Notice warning>
            <strong className="tw:block">Есть задание другой версии</strong>
            Версия задания не совпадает с текущей версией курса 3. Такое задание
            не выдаётся в новых попытках.
          </Notice>
        </div>
      )}
      {!filtered.length ? (
        <Empty title="Задания не найдены">
          <Button
            onClick={() => {
              setSearch('');
              setSection('');
              setKind('');
              setStatus('');
              setSource('');
            }}
          >
            Сбросить фильтры
          </Button>
        </Empty>
      ) : (
        <div className="tw:overflow-x-auto tw:rounded-[20px] tw:border tw:border-solid tw:border-(--line) tw:bg-(--panel-bg)">
          <table className="tw:w-full tw:min-w-[800px] tw:border-collapse tw:text-left tw:text-[16px]">
            <thead className="tw:text-[14px] tw:text-(--muted)">
              <tr>
                {[
                  'Название',
                  'Тип',
                  'Раздел',
                  'Статус',
                  'Источник',
                  'Версия',
                  'Дедлайн',
                ].map((label) => (
                  <th
                    className="tw:border-0 tw:border-b tw:border-solid tw:border-(--line) tw:p-[20px_16px] tw:font-medium"
                    key={label}
                    scope="col"
                  >
                    {label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {filtered
                .slice((currentPage - 1) * 5, currentPage * 5)
                .map((a) => (
                  <tr
                    key={a.id}
                    className="tw:border-0 tw:border-b tw:border-solid tw:border-(--line) tw:last:border-b-0 tw:hover:bg-(--surface)"
                  >
                    <th
                      scope="row"
                      className="tw:p-[20px_16px] tw:font-semibold"
                    >
                      <button
                        className="tw:border-0 tw:bg-transparent tw:p-0 tw:text-left tw:[font:inherit] tw:text-(--text) tw:cursor-pointer tw:underline-offset-4 tw:hover:underline tw:focus-visible:outline-2 tw:focus-visible:outline-(--eyebrow)"
                        onClick={() => onOpen(a)}
                      >
                        {a.title}
                      </button>
                    </th>
                    <td className="tw:p-[16px]">{kindLabels[a.kind]}</td>
                    <td className="tw:max-w-[170px] tw:p-[16px] tw:text-(--muted)">
                      {a.section}
                    </td>
                    <td className="tw:p-[16px]">
                      <Badge
                        tone={
                          a.status === 'published'
                            ? 'green'
                            : a.status === 'draft'
                              ? 'purple'
                              : 'default'
                        }
                      >
                        {statusLabels[a.status]}
                      </Badge>
                    </td>
                    <td className="tw:p-[16px] tw:text-(--muted)">
                      {a.source === 'ai' ? 'ИИ' : 'Учитель'}
                    </td>
                    <td className="tw:p-[16px]">
                      {a.courseVersion}
                      {a.courseVersion !== 3 && ' ⚠'}
                    </td>
                    <td className="tw:p-[16px] tw:text-(--muted)">
                      {formatDate(a.dueAt)}
                    </td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
      )}
      <Pagination
        page={currentPage}
        total={filtered.length}
        size={5}
        onPage={setPage}
      />
      <p className="tw:mt-[28px] tw:text-[14px] tw:text-(--muted)">
        Даты показаны в вашем часовом поясе:{' '}
        {Intl.DateTimeFormat().resolvedOptions().timeZone}.
      </p>
    </>
  );
}
