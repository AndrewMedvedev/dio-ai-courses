import { Link } from 'react-router-dom';
import heroDark from '../assets/hero-dark.png';
import heroLight from '../assets/hero-light.png';
import { HomeCarousel } from './HomeCarousel';

const action =
  'tw:inline-flex tw:min-h-[48px] tw:items-center tw:justify-center tw:rounded-full tw:border tw:border-solid tw:px-[24px] tw:py-[13px] tw:text-[16px] tw:font-bold tw:no-underline tw:cursor-pointer tw:[font-family:inherit] tw:transition-colors tw:focus-visible:outline-2 tw:focus-visible:outline-offset-4 tw:focus-visible:outline-(--eyebrow)';
const primary = `${action} tw:border-(--cta) tw:bg-(--cta) tw:text-(--text-solid) tw:hover:brightness-95`;
const secondary = `${action} tw:border-(--home-line) tw:bg-(--home-panel) tw:text-(--heading) tw:hover:border-(--eyebrow)`;
const heading =
  'tw:tracking-[-0.025em] tw:leading-[1.25] tw:[font-family:Inter,sans-serif]';
export interface HomePageProps {
  openCreator: () => void;
  openCourses: () => void;
  canCreateCourse?: boolean;
  canReadCourse?: boolean;
}
export function HomePage({
  openCreator,
  openCourses,
  canCreateCourse = false,
  canReadCourse = false,
}: HomePageProps) {
  return (
    <section
      aria-labelledby="home-heading"
      className="home-page tw:relative tw:z-[1] tw:bg-(--home-bg) tw:px-[clamp(20px,4vw,64px)] tw:py-[48px] tw:max-760:py-[28px]"
    >
      <div className="tw:mx-auto tw:max-w-[1440px]">
        <header className="tw:grid tw:min-h-[470px] tw:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)] tw:items-center tw:gap-[24px] tw:pb-[56px] tw:max-980:grid-cols-1 tw:max-980:gap-0">
          <div>
            <p className="tw:mt-0 tw:mb-[28px] tw:text-[13px] tw:font-bold tw:text-(--eyebrow)">
              УЧИТЬСЯ. ПРОБОВАТЬ. СОЗДАВАТЬ.
            </p>
            <h1
              id="home-heading"
              className={`${heading} tw:m-0 tw:text-[clamp(1.7rem,3vw,3.8rem)]`}
            >
              Любопытство —<br />
              хорошее начало.
            </h1>
            <p className="tw:mt-[28px] tw:mb-0 tw:max-w-[620px] tw:text-[clamp(17px,1.5vw,22px)] tw:leading-[1.65] tw:text-(--muted)">
              Выберите тему, разберитесь в теории и проверьте себя на практике.
              Или соберите курс, которым хочется поделиться.
            </p>
          </div>
          <div className="tw:mx-auto tw:w-full tw:max-w-[500px] tw:max-980:max-w-[380px]">
            <img
              src={heroLight}
              alt="Материалы превращаются в курс: теория, вопросы и практика"
              width="1254"
              height="1254"
              className="tw:block tw:h-auto tw:w-full tw:dark:hidden"
              {...{ fetchpriority: 'high' }}
            />
            <img
              src={heroDark}
              alt="Материалы превращаются в курс: теория, вопросы и практика"
              width="1254"
              height="1254"
              className="tw:hidden tw:h-auto tw:w-full tw:dark:block"
              {...{ fetchpriority: 'high' }}
            />
          </div>
        </header>
        <section aria-labelledby="home-examples-title">
          <h2
            id="home-examples-title"
            className={`${heading} tw:m-0 tw:text-[clamp(24px,2.6vw,36px)]`}
          >
            Как вы будете учиться и создавать
          </h2>
          <p className="tw:mt-[14px] tw:mb-[36px] tw:text-[18px] tw:leading-[1.6] tw:text-(--muted)">
            Посмотрите короткие примеры и выберите свой способ начать.
          </p>
          <HomeCarousel />
        </section>
        <section aria-labelledby="home-mentor-title" className="tw:pt-[72px]">
          <p className="tw:mt-0 tw:mb-[24px] tw:text-[13px] tw:font-bold tw:text-(--eyebrow)">
            КОГДА ХОЧЕТСЯ РАЗОБРАТЬСЯ
          </p>
          <h2
            id="home-mentor-title"
            className={`${heading} tw:mt-0 tw:mb-[32px] tw:text-[clamp(26px,3vw,42px)]`}
          >
            Задавайте вопросы.
            <br />
            Пробуйте ещё раз.
          </h2>
          <div className="tw:grid tw:grid-cols-[minmax(0,2fr)_minmax(0,0.95fr)] tw:gap-[24px] tw:max-980:grid-cols-1">
            <article className="tw:flex tw:flex-col tw:rounded-[28px] tw:border tw:border-solid tw:border-(--home-line) tw:bg-(--home-panel) tw:p-[clamp(24px,3vw,40px)]">
              <p className="tw:mt-0 tw:mb-[40px] tw:text-[12px] tw:font-bold tw:text-(--eyebrow)">
                ИИ-ПОМОЩНИК В УРОКЕ
              </p>
              <h3 className="tw:mt-0 tw:mb-[24px] tw:text-[24px] tw:leading-[1.4]">
                Почему запрос уходит через Gateway?
              </h3>
              <p className="tw:m-0 tw:rounded-[20px] tw:bg-(--home-raised) tw:p-[24px] tw:text-[18px] tw:leading-[1.65] tw:text-(--muted)">
                Gateway — общая точка входа для запросов. Через него удобнее
                управлять доступом, ограничениями и направлением запросов.
              </p>
              <p className="tw:mt-[40px] tw:mb-0 tw:border-0 tw:border-t tw:border-solid tw:border-(--home-line) tw:pt-[20px] tw:text-[13px] tw:text-(--muted)">
                Пример диалога с ИИ-помощником
              </p>
            </article>
            <article className="tw:rounded-[28px] tw:bg-(--home-practice-bg) tw:p-[clamp(24px,3vw,40px)] tw:text-(--home-practice-text)">
              <p className="tw:mt-0 tw:mb-[48px] tw:text-[12px] tw:font-bold">
                ДАЛЬШЕ — ВАША ПОПЫТКА
              </p>
              <h3
                className={`${heading} tw:mt-0 tw:mb-[24px] tw:text-[clamp(24px,2.4vw,34px)] tw:text-inherit`}
              >
                Проверьте понимание.
              </h3>
              <p className="tw:mt-0 tw:mb-[32px] tw:text-[18px] tw:leading-[1.65]">
                Ответьте на вопросы к уроку и закрепите материал практическим
                заданием.
              </p>
              <p className="tw:mb-0 tw:text-[16px] tw:leading-[1.6]">
                Можно вернуться к теории, если что-то не получается.
              </p>
            </article>
          </div>
        </section>
        <footer className="tw:mt-[60px] tw:border-0 tw:border-t tw:border-solid tw:border-(--home-line) tw:pt-[36px] tw:pb-[20px]">
          <h2 className="tw:mt-0 tw:mb-[14px] tw:text-[26px]">
            Теперь — ваша очередь.
          </h2>
          <p className="tw:mt-0 tw:mb-[28px] tw:text-[17px] tw:leading-[1.6] tw:text-(--muted)">
            Выберите курс, опишите идею или начните со своих материалов.
          </p>
          <div className="hero-actions tw:flex tw:flex-wrap tw:gap-[14px]">
            {canReadCourse ? (
              <button type="button" className={primary} onClick={openCourses}>
                Посмотреть курс
              </button>
            ) : (
              <Link to="/login" className={primary}>
                Войти и выбрать курс
              </Link>
            )}
            {canCreateCourse && (
              <button type="button" className={secondary} onClick={openCreator}>
                Создать свой
              </button>
            )}
          </div>
        </footer>
      </div>
    </section>
  );
}
