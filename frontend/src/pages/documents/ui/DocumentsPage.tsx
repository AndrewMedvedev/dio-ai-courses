import { useRef, useState } from 'react';
import { usePersistenceScope } from '@/entities/session';
import {
  formControl,
  formSelect,
  primaryActionClass,
  secondaryActionClass,
} from '@/shared/ui/form-controls';
import { type DocumentPurpose } from '@/shared/api';
import { useLibrary } from '../model/useLibrary';

const labels: Record<DocumentPurpose, string> = {
  general: 'Общие материалы',
  theory: 'Теория',
  practice: 'Практика',
  requirements: 'Требования',
  curriculum: 'Учебная программа',
  assessment: 'Оценивание',
  reference: 'Справочные материалы',
};
const size = 15;
function Library() {
  const input = useRef<HTMLInputElement>(null);
  const { items, loading, error, notice, uploading, upload, refresh } =
    useLibrary();
  const [query, search] = useState('');
  const [purpose, filter] = useState('');
  const [required, requirement] = useState('');
  const [order, sort] = useState('default');
  const [page, go] = useState(1);
  const filtered = items.filter(
    (d) =>
      (d.title || 'Без названия')
        .toLowerCase()
        .includes(query.trim().toLowerCase()) &&
      (!purpose || purpose === d.purpose) &&
      (!required || required === String(d.isRequired)),
  );
  if (order === 'title')
    filtered.sort((a, b) => (a.title || '').localeCompare(b.title || '', 'ru'));
  if (order === 'priority') filtered.sort((a, b) => a.priority - b.priority);
  const pages = Math.max(1, Math.ceil(filtered.length / size));
  const current = Math.min(page, pages);
  const hasFilters = Boolean(query || purpose || required);
  return (
    <section className="container section tw:grid tw:min-w-0 tw:gap-6 tw:text-(--heading)">
      <header className="tw:flex tw:flex-wrap tw:items-center tw:justify-between tw:gap-4">
        <div>
          <h1 className="tw:text-[clamp(28px,2.4vw,40px)]">Мои документы</h1>
          <p className="tw:mt-3 tw:text-(--muted)">
            Личная библиотека{' '}
            {loading
              ? ''
              : hasFilters
                ? '· Найдено ' + filtered.length + ' из ' + items.length
                : '· Документов ' + items.length}
          </p>
        </div>
        <input
          hidden
          ref={input}
          type="file"
          accept=".pdf,.docx,.pptx,.xlsx,.md,.html,.txt,.json"
          onChange={(e) => {
            const f = e.currentTarget.files?.[0];
            e.currentTarget.value = '';
            if (f) {
              go(1);
              void upload(f);
            }
          }}
        />
        <button
          className={primaryActionClass}
          disabled={uploading}
          onClick={() => input.current?.click()}
        >
          {uploading ? 'Загружаем…' : '＋ Загрузить документ'}
        </button>
      </header>
      <div
        className="tw:grid tw:grid-cols-[minmax(240px,1fr)_250px_210px_188px] tw:max-1100:grid-cols-2 tw:gap-3"
        onChange={() => go(1)}
      >
        <input
          type="search"
          aria-label="Поиск по названию"
          className={formControl}
          placeholder="Поиск по названию документа"
          value={query}
          onChange={(e) => search(e.target.value)}
        />
        <select
          className={formSelect}
          aria-label="Назначение"
          value={purpose}
          onChange={(e) => filter(e.target.value)}
        >
          <option value="">Все назначения</option>
          {Object.entries(labels).map(([v, s]) => (
            <option key={v} value={v}>
              {s}
            </option>
          ))}
        </select>
        <select
          aria-label="Обязательность"
          className={formSelect}
          value={required}
          onChange={(e) => requirement(e.target.value)}
        >
          <option value="">Обязательность</option>
          <option value="true">Обязательные</option>
          <option value="false">Необязательные</option>
        </select>
        <select
          aria-label="Сортировка"
          className={formSelect}
          value={order}
          onChange={(e) => sort(e.target.value)}
        >
          <option value="default">По умолчанию</option>
          <option value="title">По названию</option>
          <option value="priority">По приоритету</option>
        </select>
      </div>
      {notice && <p role="status">{notice}</p>}
      {error && (
        <div role="alert">
          {error}{' '}
          <button className={secondaryActionClass} onClick={refresh}>
            Обновить список
          </button>
        </div>
      )}
      <div className="tw:overflow-x-auto tw:rounded-[22px] tw:border tw:border-solid tw:border-(--line) tw:bg-(--panel-bg) tw:px-7 tw:py-2">
        {loading ? (
          <p className="tw:py-8" role="status">
            Загружаем документы…
          </p>
        ) : filtered.length ? (
          <table className="tw:w-full tw:border-collapse tw:text-left tw:[&_th]:py-5 tw:[&_th]:text-(--muted) tw:[&_th]:font-semibold tw:[&_td]:py-5 tw:[&_td]:pr-5 tw:[&_td]:border-0 tw:[&_td]:border-t tw:[&_td]:border-solid tw:[&_td]:border-(--line)">
            <thead>
              <tr>
                <th className="tw:w-[45%]">Документ</th>
                <th>Назначение</th>
                <th>Приоритет</th>
                <th>Обязательный</th>
              </tr>
            </thead>
            <tbody>
              {filtered.slice((current - 1) * size, current * size).map((d) => {
                const ext = d.title
                  ?.match(/\.([a-z0-9]{1,6})$/i)?.[1]
                  .toUpperCase();
                return (
                  <tr key={d.documentId} className="tw:hover:bg-(--surface)">
                    <td>
                      <div className="tw:flex tw:items-center tw:gap-4">
                        <span
                          className={
                            'tw:w-[72px] tw:shrink-0 tw:rounded-full tw:py-2 tw:text-center tw:text-xs tw:font-bold ' +
                            (ext === 'PDF'
                              ? 'tw:bg-(--navigation-active)'
                              : ext === 'DOCX'
                                ? 'tw:bg-blue-400/15 tw:text-blue-800 tw:dark:text-blue-200'
                                : ext === 'XLSX'
                                  ? 'tw:bg-emerald-500/15 tw:text-emerald-800 tw:dark:text-emerald-200'
                                  : 'tw:bg-(--surface)')
                          }
                        >
                          {ext || 'Файл'}
                        </span>
                        <strong className="tw:wrap-anywhere">
                          {d.title || 'Без названия'}
                        </strong>
                      </div>
                    </td>
                    <td>{labels[d.purpose] ?? d.purpose}</td>
                    <td>{d.priority}</td>
                    <td>
                      {d.isRequired ? (
                        <strong className="tw:text-emerald-800 tw:dark:text-emerald-200">
                          Да
                        </strong>
                      ) : (
                        'Нет'
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        ) : (
          !error && (
            <div className="tw:py-12 tw:text-center">
              <h2>
                {hasFilters
                  ? 'Ничего не найдено'
                  : 'В библиотеке пока нет документов'}
              </h2>
              {hasFilters && (
                <button
                  className={secondaryActionClass + ' tw:mt-4'}
                  onClick={() => {
                    search('');
                    filter('');
                    requirement('');
                    go(1);
                  }}
                >
                  Сбросить фильтры
                </button>
              )}
            </div>
          )
        )}
      </div>
      {pages > 1 && (
        <div className="tw:flex tw:items-center tw:justify-center tw:gap-4">
          <button
            className={secondaryActionClass}
            disabled={current === 1}
            onClick={() => go(current - 1)}
          >
            Назад
          </button>
          {current} из {pages}
          <button
            className={secondaryActionClass}
            disabled={current === pages}
            onClick={() => go(current + 1)}
          >
            Дальше
          </button>
        </div>
      )}
    </section>
  );
}
export function DocumentsPage() {
  const scope = usePersistenceScope();
  return <Library key={scope} />;
}
