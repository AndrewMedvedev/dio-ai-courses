import { Link } from 'react-router-dom';

const action =
  'btn tw:inline-flex tw:min-h-[48px] tw:items-center tw:justify-center tw:rounded-full tw:border tw:border-solid tw:px-[20px] tw:py-[10px] tw:text-center tw:font-semibold tw:[font-family:inherit] tw:no-underline tw:cursor-pointer tw:focus-visible:outline-2 tw:focus-visible:outline-offset-2 tw:focus-visible:outline-(--accent)';
const primary = `${action} btn-solid tw:border-(--cta) tw:bg-(--cta) tw:text-(--text-solid)`;
const secondary = `${action} btn-flat tw:border-(--line) tw:bg-(--surface) tw:text-(--text) tw:hover:border-(--accent)`;

export interface HomePageProps {
  openCreator: () => void;
  openCourses: () => void;
  isAuthenticated: boolean;
  canCreateCourse?: boolean;
  canReadCourse?: boolean;
}

export function HomePage({
  openCreator,
  openCourses,
  isAuthenticated,
  canCreateCourse = false,
  canReadCourse = false,
}: HomePageProps) {
  return (
    <section
      aria-labelledby="home-heading"
      className="container hero tw:relative tw:z-[1] tw:mx-auto tw:my-[clamp(20px,_6vh,_76px)] tw:w-[min(1120px,_calc(100%_-_32px))] tw:rounded-[24px] tw:border tw:border-solid tw:border-(--glass-border) tw:bg-(--panel-bg) tw:p-[clamp(22px,_5vw,_72px)]"
    >
      <p className="kicker tw:m-0 tw:text-[0.9rem] tw:font-bold tw:tracking-[0.08em] tw:text-(--eyebrow)">
        Ai Course Lab
      </p>
      <h1
        id="home-heading"
        className="tw:mt-[14px] tw:mb-0 tw:max-w-[26ch] tw:text-balance tw:text-[clamp(1.75rem,_4.4vw,_3rem)] tw:leading-[1.15] tw:[font-family:Unbounded,sans-serif]"
      >
        Найдите курс или создайте свой
      </h1>
      <p className="lead tw:mt-[16px] tw:mb-0 tw:max-w-[58ch] tw:text-[1.0625rem] tw:leading-[1.65] tw:text-(--muted)">
        Выберите готовую программу по теме или уровню. Свою можно подготовить с
        ИИ или собрать из документов в конструкторе.
      </p>

      <div className="hero-actions tw:mt-[28px] tw:flex tw:flex-wrap tw:gap-[10px]">
        {isAuthenticated && (
          <Link to="/my-courses" className={primary}>
            Мои курсы
          </Link>
        )}
        {canReadCourse && (
          <button
            type="button"
            className={isAuthenticated ? secondary : primary}
            onClick={openCourses}
          >
            Открыть каталог
          </button>
        )}
        {!isAuthenticated && (
          <Link to="/login" className={canReadCourse ? secondary : primary}>
            Войти
          </Link>
        )}
        {canCreateCourse && (
          <>
            <button type="button" className={secondary} onClick={openCreator}>
              Создать с ИИ
            </button>
            <Link to="/drag-and-drop-course" className={secondary}>
              Открыть конструктор
            </Link>
          </>
        )}
      </div>

      <p className="tw:mt-[28px] tw:mb-0 tw:flex tw:flex-wrap tw:items-baseline tw:gap-x-[8px] tw:gap-y-[4px] tw:border-0 tw:border-t tw:border-solid tw:border-(--line) tw:pt-[20px] tw:text-(--muted)">
        <span>Впервые здесь?</span>
        <Link
          to="/quick-start/training?training=creator&lesson=1&start=1"
          className="tw:font-semibold tw:text-(--ink-accent) tw:underline tw:underline-offset-[3px] tw:focus-visible:outline-2 tw:focus-visible:outline-offset-2 tw:focus-visible:outline-(--accent)"
        >
          Посмотреть пробный урок
        </Link>
      </p>
    </section>
  );
}
