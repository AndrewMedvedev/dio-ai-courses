import { useEffect, useRef, useState } from 'react';
import { EMAIL_RE } from '@/entities/invitation';
import {
  searchUsers,
  type UserProfile,
  type UserSearchFilters,
} from '@/entities/user';
import type { EmailRows } from '../model/use-email-rows';

type Criterion = 'email' | 'username' | 'fullName';
type SearchRequest = UserSearchFilters & { page: number };
const labels: Record<Criterion, string> = {
  email: 'Email',
  username: 'Никнейм',
  fullName: 'ФИО',
};

export function UserSearchField({
  emails,
  disabled = false,
  contextKey,
}: {
  emails: EmailRows;
  disabled?: boolean;
  contextKey: string;
}) {
  const [criterion, setCriterion] = useState<Criterion>('email');
  const [value, setValue] = useState('');
  const [items, setItems] = useState<UserProfile[]>([]);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [searched, setSearched] = useState(false);
  const controller = useRef<AbortController | null>(null);
  const sequence = useRef(0);
  const retryRequest = useRef<SearchRequest | null>(null);
  const normalized = value.trim();
  const invalidEmail =
    criterion === 'email' &&
    normalized.length > 0 &&
    !EMAIL_RE.test(normalized);

  const clearResults = () => {
    controller.current?.abort();
    sequence.current += 1;
    retryRequest.current = null;
    setItems([]);
    setPage(1);
    setTotalPages(1);
    setLoading(false);
    setError('');
    setSearched(false);
  };

  useEffect(() => {
    clearResults();
    setValue('');
    setCriterion('email');
    return () => controller.current?.abort();
  }, [contextKey]);

  const search = async (request?: SearchRequest) => {
    const requestFilters: SearchRequest = request ?? {
      [criterion]: normalized,
      page: 1,
      size: 10,
    };
    const queryValue =
      requestFilters.email ??
      requestFilters.username ??
      requestFilters.fullName;
    if (
      !queryValue?.trim() ||
      (requestFilters.email && !EMAIL_RE.test(requestFilters.email)) ||
      disabled
    )
      return;

    controller.current?.abort();
    const requestId = ++sequence.current;
    const nextController = new AbortController();
    controller.current = nextController;
    retryRequest.current = requestFilters;
    setLoading(true);
    setError('');
    setItems([]);
    setSearched(false);
    try {
      const result = await searchUsers(requestFilters, {
        signal: nextController.signal,
      });
      if (requestId !== sequence.current) return;
      setItems(result.items);
      setPage(result.page);
      setTotalPages(result.total_pages);
      setSearched(true);
      retryRequest.current = null;
    } catch (requestError) {
      if (nextController.signal.aborted || requestId !== sequence.current)
        return;
      setItems([]);
      setError(
        requestError instanceof Error
          ? requestError.message
          : 'Не удалось найти пользователей.',
      );
    } finally {
      if (requestId === sequence.current) setLoading(false);
    }
  };

  const changeCriterion = (nextCriterion: Criterion) => {
    clearResults();
    setCriterion(nextCriterion);
  };
  const changeValue = (nextValue: string) => {
    clearResults();
    setValue(nextValue);
  };

  return (
    <section className="tw:grid tw:gap-[8px]" aria-label="Поиск пользователя">
      <strong className="tw:text-(--text) tw:text-[1rem] tw:font-[800]">
        Найти пользователя
      </strong>
      <form
        className="tw:flex tw:flex-wrap tw:items-center tw:gap-[8px]"
        onSubmit={(event) => {
          event.preventDefault();
          void search();
        }}
      >
        <select
          aria-label="Критерий поиска"
          className="tw:min-h-[40px] tw:rounded-[12px] tw:border-solid tw:border-(--invite-border) tw:p-[8px_12px] tw:text-(--text) tw:[border-width:1px] tw:[background:var(--invite-row)]"
          value={criterion}
          disabled={disabled}
          onChange={(event) => changeCriterion(event.target.value as Criterion)}
        >
          {Object.entries(labels).map(([key, label]) => (
            <option key={key} value={key}>
              {label}
            </option>
          ))}
        </select>
        <input
          aria-label={`Поиск: ${labels[criterion]}`}
          className="tw:min-h-[40px] tw:min-w-[180px] tw:flex-[1] tw:rounded-[12px] tw:border-solid tw:border-(--invite-border) tw:p-[8px_12px] tw:text-(--text) tw:[border-width:1px] tw:[background:var(--invite-row)]"
          value={value}
          disabled={disabled}
          onChange={(event) => changeValue(event.target.value)}
        />
        <button
          type="submit"
          className="course-invite-add tw:rounded-[999px] tw:p-[10px_18px] tw:text-(--ink-accent) tw:text-[0.98rem] tw:font-[700] tw:cursor-pointer tw:[border:1px_solid_rgba(var(--accent-rgb),_0.7)] tw:[background:rgba(var(--accent-rgb),_0.16)] tw:disabled:cursor-default tw:disabled:opacity-[0.45]"
          disabled={disabled || loading || !normalized || invalidEmail}
        >
          Найти
        </button>
      </form>
      {invalidEmail ? (
        <p role="alert">Введите полный корректный email.</p>
      ) : null}
      {loading ? <p role="status">Ищем пользователей…</p> : null}
      {error ? (
        <p role="alert">
          {error}{' '}
          <button
            type="button"
            onClick={() =>
              retryRequest.current && void search(retryRequest.current)
            }
          >
            Повторить
          </button>
        </p>
      ) : null}
      {searched && !loading && !error && items.length === 0 ? (
        <p>Пользователи не найдены.</p>
      ) : null}
      {items.map((user) => {
        const alreadyAdded = emails.rows.some(
          (row) => row.email.toLowerCase() === user.email.toLowerCase(),
        );
        const name = user.fullName || user.username || user.email;
        return (
          <div
            key={user.id}
            className="course-invite-row tw:flex tw:items-center tw:gap-[12px] tw:rounded-[16px] tw:border-solid tw:border-(--invite-border) tw:p-[10px_12px] tw:[border-width:1px] tw:[background:var(--invite-row)]"
          >
            {user.avatarUrl ? (
              <img
                src={user.avatarUrl}
                alt=""
                className="tw:w-[36px] tw:h-[36px] tw:rounded-[999px]"
              />
            ) : null}
            <span className="tw:min-w-[0] tw:flex-[1]">
              <strong className="tw:block tw:overflow-hidden tw:text-ellipsis tw:whitespace-nowrap">
                {name}
              </strong>
              {user.fullName && user.username ? (
                <small className="tw:block tw:text-(--muted)">
                  @{user.username}
                </small>
              ) : null}
              <small className="tw:block tw:text-(--muted)">{user.email}</small>
            </span>
            <button
              type="button"
              className="course-invite-add tw:rounded-[999px] tw:p-[8px_14px] tw:text-(--ink-accent) tw:font-[700] tw:cursor-pointer tw:[border:1px_solid_rgba(var(--accent-rgb),_0.7)] tw:[background:rgba(var(--accent-rgb),_0.16)] tw:disabled:cursor-default tw:disabled:opacity-[0.55]"
              disabled={!user.isActive || alreadyAdded || disabled}
              onClick={() => {
                emails.addFoundUser(user);
              }}
            >
              {!user.isActive
                ? 'Неактивен'
                : alreadyAdded
                  ? 'Добавлен'
                  : 'Добавить'}
            </button>
          </div>
        );
      })}
      {totalPages > 1 ? (
        <nav
          className="tw:flex tw:items-center tw:gap-[8px]"
          aria-label="Страницы результатов"
        >
          <button
            type="button"
            disabled={loading || page <= 1}
            onClick={() =>
              void search({
                ...(retryRequest.current ?? { [criterion]: normalized }),
                page: page - 1,
              })
            }
          >
            Назад
          </button>
          <span>
            {page} / {totalPages}
          </span>
          <button
            type="button"
            disabled={loading || page >= totalPages}
            onClick={() =>
              void search({
                ...(retryRequest.current ?? { [criterion]: normalized }),
                page: page + 1,
              })
            }
          >
            Дальше
          </button>
        </nav>
      ) : null}
    </section>
  );
}
