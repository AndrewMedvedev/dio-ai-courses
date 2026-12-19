import type { ReactNode } from 'react';
import { useSearchParams } from 'react-router-dom';
import { formatCourseLevel } from '@/entities/course';
import { toText } from '@/shared/lib/text';
import { Chevron } from '@/shared/ui/chevron';
import { Select } from '@/shared/ui/select';

export interface CatalogCourse {
  id: string;
  title?: string;
  difficulty?: string;
  level?: string;
  tags?: unknown;
  badge?: string;
  category?: string;
}

export interface CourseCatalogProps {
  title?: string;
  intro?: string;
  sections?: ReactNode;
  showCreateCta?: boolean;
  emptyMessage?: string;
  coursesData: CatalogCourse[];
  openCourse: (courseId: string) => void;
  openCreator: () => void;
  canCreateCourse?: boolean;
  canReadCourse?: boolean;
  isLoading?: boolean;
  error?: string;
  page?: number;
  pageSize?: number;
  totalPages?: number;
  totalItems?: number;
  onPageChange?: (page: number) => void;
}

export function CourseCatalog({
  sections,
  title = 'Каталог',
  intro = 'Найдите готовый курс по теме или уровню подготовки.',
  emptyMessage = 'В каталоге пока нет курсов.',
  showCreateCta = true,
  coursesData,
  openCourse,
  openCreator,
  canCreateCourse,
  canReadCourse,
  isLoading = false,
  error = '',
  page = 1,
  pageSize = 6,
  totalPages = 1,
  totalItems = 0,
  onPageChange,
}: CourseCatalogProps) {
  const [search, setSearch] = useSearchParams();
  const query = search.get('q') || '';
  const level = search.get('level') || '';
  const topic = search.get('topic') || '';
  const setFilter = (key: string, value: string) =>
    setSearch(
      (previous) => {
        const next = new URLSearchParams(previous);
        if (value) next.set(key, value);
        else next.delete(key);
        return next;
      },
      { replace: true },
    );
  const setQuery = (value: string) => setFilter('q', value);
  const setLevel = (value: string) => setFilter('level', value);
  const setTopic = (value: string) => setFilter('topic', value);
  const levels = [
    ...new Set(
      coursesData
        .map((course) => course.difficulty || course.level)
        .filter((value): value is string => Boolean(value)),
    ),
  ];
  const topics = [
    ...new Set(
      coursesData.flatMap((course) =>
        Array.isArray(course.tags) ? course.tags.map(toText) : [],
      ),
    ),
  ];
  const filtered = coursesData.filter(
    (course) =>
      (course.title || '')
        .toLocaleLowerCase()
        .includes(query.trim().toLocaleLowerCase()) &&
      (!level || (course.difficulty || course.level) === level) &&
      (!topic ||
        (Array.isArray(course.tags) &&
          course.tags.some((tag) => toText(tag) === topic))),
  );
  const hasFilters = Boolean(query || level || topic);
  const filterClass =
    'tw:min-w-0 tw:h-[50px] tw:rounded-[12px] tw:border tw:border-solid tw:border-(--line) tw:bg-(--surface) tw:px-[15px] tw:text-(--text) tw:[font:inherit] tw:text-[14px]';
  const panelClass =
    'tw:rounded-[22px] tw:border tw:border-solid tw:border-(--glass-border) tw:bg-(--panel-bg) tw:p-[24px]';
  const buttonClass =
    'tw:inline-flex tw:min-h-[42px] tw:items-center tw:justify-center tw:rounded-full tw:border tw:border-solid tw:border-(--line) tw:bg-(--surface) tw:px-[18px] tw:py-[10px] tw:text-(--text) tw:cursor-pointer tw:disabled:opacity-40 tw:disabled:cursor-default';
  const startItem = totalItems > 0 ? (page - 1) * pageSize + 1 : 0;
  const endItem = Math.min(page * pageSize, totalItems);
  // Keep pagination bounded for a large catalog.
  const visiblePages = Array.from(
    { length: Math.max(1, totalPages) },
    (_, index) => index + 1,
  ).filter(
    (value) =>
      value === 1 || value === totalPages || Math.abs(value - page) <= 1,
  );

  return (
    <section
      className="container section courses-tab tw:relative tw:z-[1] tw:mx-auto tw:w-full tw:max-w-[1400px] tw:px-[clamp(0px,1vw,20px)]"
      id="courses-tab"
    >
      <h1 className="tw:max-w-[1000px] tw:text-[36px]! tw:leading-[1.35] tw:[font-family:Inter,sans-serif] tw:max-760:text-[23px]!">
        {title}
      </h1>
      <p className="courses-catalog-intro tw:mt-[18px] tw:mb-0 tw:max-w-[820px] tw:text-(--muted) tw:text-[1rem] tw:leading-[1.72]">
        {intro}
      </p>
      <div
        data-help-slot="courses myCourses"
        className="tw:mt-[20px] tw:empty:hidden"
      />
      {sections}
      {canReadCourse && (
        <div className="tw:mt-[28px] tw:mb-[22px]">
          <div
            role="search"
            aria-label="Фильтры курсов на текущей странице"
            className="tw:grid tw:grid-cols-[minmax(0,1fr)_200px_200px] tw:gap-[12px] tw:max-1100:grid-cols-[1fr_1fr] tw:max-760:grid-cols-1"
          >
            <input
              type="search"
              aria-label="Поиск по названию курса на странице"
              placeholder="Поиск по названию курса..."
              className={`${filterClass} tw:max-1100:col-span-full`}
              value={query}
              onChange={(event) => setQuery(event.target.value)}
            />
            <Select
              label="Уровень курса"
              className={filterClass}
              value={level}
              onChange={setLevel}
              options={[
                { value: '', label: 'Уровень: все' },
                ...levels.map((value) => ({
                  value,
                  label: formatCourseLevel(value),
                })),
              ]}
            />
            <Select
              label="Тема курса"
              className={filterClass}
              value={topic}
              onChange={setTopic}
              options={[
                { value: '', label: 'Тема: все' },
                ...topics.map((value) => ({ value, label: value })),
              ]}
            />
          </div>
          {totalPages > 1 && (
            <p className="tw:mt-[8px] tw:mb-0 tw:text-[12px] tw:text-(--muted)">
              Фильтры применяются к текущей странице каталога.
            </p>
          )}
        </div>
      )}
      {!canReadCourse ? (
        <div className={`${panelClass} tw:mt-[28px]`}>
          <h2>Доступ к курсам ограничен</h2>
          <p>
            Обратитесь к администратору организации, чтобы получить доступ к
            просмотру курсов.
          </p>
        </div>
      ) : isLoading ? (
        <div role="status" className={panelClass}>
          Загружаем курсы...
        </div>
      ) : error ? (
        <div role="alert" className={panelClass}>
          {error}
        </div>
      ) : (
        <>
          {filtered.length === 0 ? (
            <div className={panelClass}>
              <p className="tw:mt-0">
                {hasFilters
                  ? 'Курсы не найдены. Измените запрос или сбросьте фильтры.'
                  : emptyMessage}
              </p>
              {hasFilters && (
                <button
                  type="button"
                  className={buttonClass}
                  onClick={() => {
                    setQuery('');
                    setLevel('');
                    setTopic('');
                  }}
                >
                  Сбросить фильтры
                </button>
              )}
            </div>
          ) : (
            <>
              <p className="tw:mt-0 tw:mb-[12px] tw:text-[13px] tw:font-bold tw:text-(--muted) tw:select-none tw:caret-transparent">
                Курсов на странице: {filtered.length}
              </p>
              <div className="courses-catalog-grid tw:grid tw:grid-cols-3 tw:gap-[14px] tw:max-1100:grid-cols-2 tw:max-760:grid-cols-1">
                {filtered.map((course) => (
                  <CatalogCourseCard
                    key={course.id}
                    course={course}
                    openCourse={openCourse}
                  />
                ))}
              </div>
            </>
          )}
          {totalPages > 1 && (
            <nav
              aria-label="Пагинация курсов"
              className="courses-pagination tw:mt-[22px] tw:flex tw:flex-wrap tw:items-center tw:justify-between tw:gap-[14px] tw:text-(--muted) tw:text-[14px]"
            >
              <span>
                Показаны {startItem}–{endItem} из {totalItems}
              </span>
              <div className="tw:flex tw:flex-wrap tw:gap-[8px]">
                <button
                  type="button"
                  className={buttonClass}
                  disabled={page <= 1}
                  onClick={() => onPageChange?.(page - 1)}
                >
                  Назад
                </button>
                {visiblePages.map((value, index) => (
                  <span
                    key={value}
                    className="tw:inline-flex tw:items-center tw:gap-[8px]"
                  >
                    {index > 0 && value - visiblePages[index - 1] > 1 && (
                      <span>…</span>
                    )}
                    <button
                      type="button"
                      aria-label={`Страница ${value}`}
                      aria-current={value === page ? 'page' : undefined}
                      className={`${buttonClass} ${value === page ? 'tw:border-(--contrast) tw:bg-(--contrast)! tw:text-(--text-solid)!' : ''}`}
                      onClick={() => onPageChange?.(value)}
                    >
                      {value}
                    </button>
                  </span>
                ))}
                <button
                  type="button"
                  className={buttonClass}
                  disabled={page >= totalPages}
                  onClick={() => onPageChange?.(page + 1)}
                >
                  Далее
                </button>
              </div>
            </nav>
          )}
        </>
      )}
      {canCreateCourse && showCreateCta && (
        <aside
          className={`${panelClass} courses-catalog-cta tw:mt-[28px] tw:flex tw:flex-wrap tw:items-center tw:justify-between tw:gap-[24px]`}
        >
          <div>
            <p className="tw:mt-0 tw:mb-[10px] tw:text-[12px] tw:font-bold tw:uppercase tw:text-(--eyebrow)">
              Не нашли подходящий курс?
            </p>
            <h2 className="tw:text-[22px]! tw:[font-family:Inter,sans-serif]">
              Создайте программу под свою цель
            </h2>
          </div>
          <button
            type="button"
            className={`${buttonClass} tw:border-transparent tw:bg-(--contrast)! tw:text-(--text-solid)!`}
            onClick={openCreator}
          >
            Создать курс
          </button>
        </aside>
      )}
    </section>
  );
}

function CatalogCourseCard({
  course,
  openCourse,
}: {
  course: CatalogCourse;
  openCourse: (id: string) => void;
}) {
  const tags = Array.isArray(course.tags)
    ? course.tags.map(toText).filter(Boolean)
    : [];
  const title = course.title || 'Курс без названия';
  const version = /\s*\(версия\s+([^()]+)\)\s*$/i.exec(title);
  const visibleTitle = version ? title.slice(0, version.index) : title;

  return (
    <button
      type="button"
      aria-label={`Открыть курс «${title}»`}
      onClick={() => openCourse(course.id)}
      className="course-tab-card tw:flex tw:min-h-[264px] tw:min-w-0 tw:cursor-pointer tw:flex-col tw:gap-[12px] tw:rounded-[17px] tw:border tw:border-solid tw:border-(--line) tw:bg-(--panel-bg) tw:p-[20px] tw:text-left tw:text-(--heading) tw:[font-family:inherit] tw:hover:border-(--ink-accent) tw:focus-visible:outline-2 tw:focus-visible:outline-offset-2 tw:focus-visible:outline-(--ink-accent)"
    >
      <span className="tw:flex tw:min-w-0 tw:items-center tw:gap-[10px] tw:text-[13px] tw:font-extrabold tw:text-(--muted)">
        <span className="tw:grid tw:size-[34px] tw:shrink-0 tw:place-items-center tw:rounded-[9px] tw:bg-(--surface) tw:text-(--ink-accent)">
          <svg
            width="18"
            height="18"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.5"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
          >
            <path d="M12 5C8 2 3 3 3 3v16s5-1 9 2c4-3 9-2 9-2V3s-5-1-9 2Zm0 0v16" />
          </svg>
        </span>
        {course.category && (
          <span className="tw:wrap-anywhere">{course.category}</span>
        )}
      </span>
      <span className="tw:wrap-anywhere tw:text-[18px] tw:leading-[1.35] tw:font-extrabold">
        {visibleTitle}
      </span>
      {version && (
        <span className="tw:wrap-anywhere tw:text-[12px] tw:font-bold tw:text-(--ink-accent)">
          Версия {version[1]}
        </span>
      )}
      {course.badge && (
        <span className="tw:wrap-anywhere tw:text-[12px] tw:font-bold tw:text-(--ink-accent)">
          {course.badge}
        </span>
      )}
      <span className="tw:mt-auto tw:flex tw:flex-wrap tw:gap-[6px] tw:[&>span]:max-w-full tw:[&>span]:rounded-[8px] tw:[&>span]:bg-(--surface) tw:[&>span]:px-[8px] tw:[&>span]:py-[4px] tw:[&>span]:wrap-anywhere tw:[&>span]:text-[12px] tw:[&>span]:font-bold tw:[&>span]:text-(--muted)">
        {tags.slice(0, 3).map((tag, index) => (
          <span key={`${tag}-${index}`}>{tag}</span>
        ))}
        {tags.length > 3 && (
          <span title={tags.slice(3).join(', ')}>+{tags.length - 3}</span>
        )}
      </span>
      <span className="course-tab-level tw:flex tw:flex-wrap tw:items-center tw:justify-between tw:gap-[6px] tw:border-0 tw:border-t tw:border-solid tw:border-(--line) tw:pt-[12px] tw:text-[13px] tw:font-bold tw:text-(--muted)">
        <span>{formatCourseLevel(course.difficulty || course.level)}</span>
        <span className="tw:flex tw:items-center tw:gap-[7px] tw:text-(--ink-accent)">
          Открыть
          <Chevron direction="right" />
        </span>
      </span>
    </button>
  );
}
