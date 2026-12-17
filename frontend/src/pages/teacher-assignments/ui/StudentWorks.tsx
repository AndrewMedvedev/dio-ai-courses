import { useState } from 'react';
import { needsReview } from '../model/rules';
import { useTeacherDemo } from '../model/store';
import { sections, type Attempt } from '../model/types';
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

const attemptLabels: Record<Attempt['status'], string> = {
  submitted: 'Сдано',
  in_progress: 'Выполняется',
  expired: 'Срок истёк',
};
export function StudentWorks({
  onOpen,
  scope,
}: {
  onOpen: (attempt: Attempt) => void;
  scope: string;
}) {
  const attempts = useTeacherDemo((s) => s.attempts);
  const assignments = useTeacherDemo((s) => s.assignments);
  const settings = useTeacherDemo((s) => s.settings);
  const [queue, setQueue] = useState(true);
  const [search, setSearch] = useState('');
  const [section, setSection] = useState('');
  const [status, setStatus] = useState('');
  const [page, setPage] = useState(1);
  const filtered = attempts.filter((a) => {
    const assignment = assignments.find((item) => item.id === a.assignmentId);
    return (
      (!queue || needsReview(a, settings)) &&
      (!status || a.status === status) &&
      (!section || assignment?.section === section) &&
      (!scope || assignment?.section === scope) &&
      `${a.student} ${assignment?.title ?? ''}`
        .toLocaleLowerCase()
        .includes(search.trim().toLocaleLowerCase())
    );
  });
  const currentPage = Math.min(
    page,
    Math.max(1, Math.ceil(filtered.length / 5)),
  );
  return (
    <>
      <Heading
        title="Работы учащихся"
        description="Общая очередь курса. Проверяющие не назначаются."
      />
      <div className="tw:mb-[24px] tw:flex tw:flex-wrap tw:gap-[10px]">
        <Button
          primary={queue}
          onClick={() => {
            setQueue(true);
            setPage(1);
          }}
        >
          Требуют проверки ·{' '}
          {attempts.filter((a) => needsReview(a, settings)).length}
        </Button>
        <Button
          primary={!queue}
          onClick={() => {
            setQueue(false);
            setPage(1);
          }}
        >
          Все попытки · {attempts.length}
        </Button>
      </div>
      <div className="tw:mb-[24px] tw:grid tw:grid-cols-[1.4fr_1fr_1fr] tw:gap-[16px] tw:max-760:grid-cols-1">
        <Field label="Учащийся или задание">
          <input
            className={field}
            placeholder="Поиск по имени или названию"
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
          label="Состояние попытки"
          value={status}
          onChange={(e) => {
            setStatus(e.target.value);
            setPage(1);
          }}
        >
          <option value="">Все состояния</option>
          {Object.entries(attemptLabels).map(([v, label]) => (
            <option key={v} value={v}>
              {label}
            </option>
          ))}
        </Select>
      </div>
      <div className="tw:mb-[24px]">
        <Notice>
          {queue
            ? settings.policy === 'ai'
              ? 'Выбрана проверка только ИИ. Ручная очередь пуста; работы доступны во «Всех попытках».'
              : 'Сданные работы без преподавательской проверки. При политике «ИИ + преподаватель» сначала ожидаем готовое ИИ-ревью.'
            : 'Здесь есть выполняемые, сданные и просроченные попытки — с ревью и без него, включая сохранённые версии заданий.'}
        </Notice>
      </div>
      {!filtered.length ? (
        <Empty
          title={
            queue && !search && !section && !status
              ? 'Сейчас нет работ для проверки'
              : 'Работы не найдены'
          }
        />
      ) : (
        <div className="tw:overflow-x-auto tw:rounded-[20px] tw:border tw:border-solid tw:border-(--line) tw:bg-(--panel-bg)">
          <table className="tw:w-full tw:min-w-[800px] tw:border-collapse tw:text-left tw:text-[16px]">
            <thead className="tw:text-[14px] tw:text-(--muted)">
              <tr>
                {[
                  'Учащийся',
                  'Задание / раздел',
                  'Попытка',
                  'Состояние',
                  'ИИ-ревью',
                  'Преподаватель',
                ].map((label) => (
                  <th
                    scope="col"
                    key={label}
                    className="tw:border-0 tw:border-b tw:border-solid tw:border-(--line) tw:p-[20px_16px] tw:font-medium"
                  >
                    {label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {filtered
                .slice((currentPage - 1) * 5, currentPage * 5)
                .map((a) => {
                  const assignment = assignments.find(
                    (item) => item.id === a.assignmentId,
                  );
                  return (
                    <tr key={a.id} className="tw:hover:bg-(--surface)">
                      <th
                        scope="row"
                        className="tw:p-[22px_16px] tw:font-semibold"
                      >
                        <button
                          className="tw:border-0 tw:bg-transparent tw:p-0 tw:text-left tw:[font:inherit] tw:text-(--text) tw:cursor-pointer tw:underline-offset-4 tw:hover:underline tw:focus-visible:outline-2 tw:focus-visible:outline-(--eyebrow)"
                          onClick={() => onOpen(a)}
                        >
                          {a.student}
                        </button>
                      </th>
                      <td className="tw:p-[16px]">
                        {assignment?.title}
                        <small className="tw:mt-[7px] tw:block tw:text-(--muted)">
                          {assignment?.section}
                        </small>
                      </td>
                      <td className="tw:p-[16px]">{a.number}</td>
                      <td className="tw:p-[16px]">
                        <Badge
                          tone={a.status === 'submitted' ? 'green' : 'default'}
                        >
                          {attemptLabels[a.status]}
                        </Badge>
                      </td>
                      <td className="tw:p-[16px]">
                        {a.aiFeedback ? 'Готово' : 'Нет'}
                      </td>
                      <td className="tw:p-[16px]">
                        {a.reviews.length
                          ? `Есть · ${a.reviews.length}`
                          : 'Нет'}
                      </td>
                    </tr>
                  );
                })}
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
    </>
  );
}
