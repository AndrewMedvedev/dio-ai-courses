import { useEffect, useState } from 'react';
import {
  type CourseVersionResponse,
  getProgramSnapshot,
  type ProgramSnapshot,
} from '@/entities/course';
import { formSelect, secondaryActionClass } from '@/shared/ui/form-controls';
import { row, subtle } from './workspaceStyles';

export function VersionComparison({
  versions,
}: {
  versions: CourseVersionResponse[];
}) {
  const [first, setFirst] = useState(
    versions.find((v) => v.status === 'published' && v.id !== versions[0].id)
      ?.id ?? versions[1].id,
  );
  const [second, setSecond] = useState(versions[0].id);
  const [pair, setPair] = useState<ProgramSnapshot[]>([]);
  const [error, setError] = useState(false);
  const [retry, again] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    setPair([]);
    setError(false);
    void Promise.all(
      [first, second].map((id) => getProgramSnapshot(id, signal)),
    )
      .then((values) => {
        if (!signal.aborted) setPair(values);
      })
      .catch(() => {
        if (!signal.aborted) setError(true);
      });
    return () => controller.abort();
  }, [first, second, retry]);
  const [a, b] = pair;
  const rows =
    a && b
      ? [
          ...a.fields.map(([label, value], i) => [
            label,
            value,
            b.fields[i][1],
          ]),
          ...Array.from(
            { length: Math.max(a.modules.length, b.modules.length) },
            (_, i) => [
              'Модуль ' + (i + 1),
              a.modules[i] ?? '—',
              b.modules[i] ?? '—',
            ],
          ),
        ]
      : [];
  return (
    <section className="tw:my-7 tw:grid tw:gap-4">
      <div className={row}>
        {[first, second].map((id, i) => (
          <label className="tw:flex-1" key={i}>
            {i ? 'Сравнить с' : 'Исходная версия'}
            <select
              className={formSelect + ' tw:w-full tw:mt-2'}
              value={id}
              onChange={(e) => (i ? setSecond : setFirst)(e.target.value)}
            >
              {versions.map((v) => (
                <option
                  disabled={v.id === (i ? first : second)}
                  key={v.id}
                  value={v.id}
                >
                  Версия {v.version}
                </option>
              ))}
            </select>
          </label>
        ))}
        <button
          className={secondaryActionClass + ' tw:mt-6'}
          onClick={() => {
            setFirst(second);
            setSecond(first);
          }}
          aria-label="Поменять версии местами"
        >
          ⇄
        </button>
      </div>
      <p className={subtle}>
        Сравнение параметров курса и названий модулей по порядку в программе.
        Тексты уроков и задания сюда не входят.
      </p>
      {error ? (
        <p role="alert">
          Не удалось сравнить версии.{' '}
          <button
            className={secondaryActionClass}
            onClick={() => again((n) => n + 1)}
          >
            Повторить
          </button>
        </p>
      ) : !a ? (
        <p role="status">Сравниваем версии…</p>
      ) : (
        <table className="tw:w-full tw:table-fixed tw:border-collapse tw:text-left tw:[&_td]:p-3 tw:[&_th]:p-3 tw:[&_td]:wrap-anywhere tw:[&_tr]:border-0 tw:[&_tr]:border-b tw:[&_tr]:border-solid tw:[&_tr]:border-(--line)">
          <thead>
            <tr>
              <th>Параметр</th>
              <th>Версия {versions.find((v) => v.id === first)?.version}</th>
              <th>Версия {versions.find((v) => v.id === second)?.version}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(([label, from, to]) => (
              <tr key={label}>
                <td>{label}</td>
                <td>{from}</td>
                <td
                  className={
                    from === to
                      ? 'tw:text-(--muted)'
                      : 'tw:bg-(--navigation-active) tw:font-bold'
                  }
                >
                  {from === to ? 'Без изменений' : to}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
