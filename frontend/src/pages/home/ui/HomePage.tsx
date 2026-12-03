import { Link } from 'react-router-dom';

import { SectionTop } from '@/shared/ui/section-top';
import { points, startOptions, steps } from '../config/landing';

const panel =
  'tw:min-w-0 tw:rounded-[24px] tw:border tw:border-solid tw:border-(--glass-border) tw:bg-(--panel-bg) tw:p-[32px] tw:max-760:p-[22px]';
const bodyText = 'tw:text-[1.0625rem] tw:leading-[1.65] tw:text-(--muted)';
const cardHeading =
  "tw:text-[1.2rem] tw:leading-[1.35] tw:text-(--heading) tw:[font-family:'Unbounded',_sans-serif]";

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
    <>
      <section className="container hero tw:relative tw:z-[1] tw:w-[min(1760px,_calc(100%_-_32px))] tw:max-w-[100%] tw:mt-[24px] tw:max-760:mt-[16px] tw:m-[0_auto] tw:min-1180:[&:has(.lesson-editor-block-row.has-ai)]:w-[min(1760px,_99vw)]">
        <div className="hero-grid tw:grid tw:grid-cols-[1.08fr_0.92fr] tw:gap-[24px] tw:max-1100:grid-cols-[repeat(2,_minmax(0,_1fr))] tw:max-760:grid-cols-[1fr]">
          <div
            className={`hero-left ${panel} tw:min-h-[340px] tw:max-760:min-h-0`}
          >
            <p className="kicker tw:m-0 tw:text-[0.9rem] tw:font-bold tw:tracking-[0.08em] tw:text-(--eyebrow)">
              Ai Course Lab
            </p>
            <h1 className="tw:mt-[14px] tw:text-[clamp(1.9rem,_4.4vw,_3rem)] tw:leading-[1.15] tw:max-w-[26ch] tw:[font-family:'Unbounded',_sans-serif]">
              Найдите курс или создайте свой
            </h1>
            <p className={`lead ${bodyText} tw:mt-[16px] tw:max-w-[62ch]`}>
              Начните с готового курса или соберите программу под свою задачу.
              Уроки можно проходить в своём темпе и возвращаться к ним позже.
            </p>
            <div className="hero-actions tw:mt-[24px] tw:flex tw:flex-wrap tw:gap-[10px]">
              {canCreateCourse && (
                <button
                  type="button"
                  className="btn btn-solid tw:inline-flex tw:items-center tw:justify-center tw:rounded-[999px] tw:p-[12px_20px] tw:border-solid tw:border-(--cta) tw:font-[700] tw:tracking-[0.01em] tw:text-(--text-solid) tw:[text-decoration:none] tw:[border-width:1px] tw:[transition:transform_0.18s_ease,_background_0.18s_ease] tw:[background:var(--cta)] tw:hover:[transform:translateY(-1px)]"
                  onClick={openCreator}
                >
                  Создать курс с ИИ
                </button>
              )}
              {canReadCourse && (
                <button
                  type="button"
                  className="btn btn-flat tw:inline-flex tw:min-h-[48px] tw:items-center tw:justify-center tw:rounded-full tw:border tw:border-solid tw:border-(--line) tw:bg-(--surface) tw:px-[20px] tw:py-[12px] tw:font-semibold tw:text-(--text) tw:cursor-pointer"
                  onClick={openCourses}
                >
                  Открыть каталог
                </button>
              )}
            </div>
          </div>

          <div
            className={`hero-right ${panel} tw:min-h-[340px] tw:max-760:min-h-0`}
          >
            <p
              className={`panel-title ${cardHeading} tw:m-[0_0_20px] tw:font-semibold`}
            >
              С чего начать
            </p>
            {startOptions.map((option) => (
              <div
                key={option.title}
                className="line-item tw:border-t tw:border-(--line) tw:py-[14px]"
              >
                <h3 className="tw:m-0 tw:text-[1.0625rem] tw:font-bold tw:text-(--heading)">
                  {option.title}
                </h3>
                <p className={`${bodyText} tw:mt-[4px] tw:mb-0`}>
                  {option.description}
                </p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="container section home-usp tw:relative tw:z-[1] tw:mx-auto tw:mt-[64px] tw:grid tw:w-[min(1760px,_calc(100%_-_32px))] tw:gap-[20px]">
        <div className={`home-usp-copy ${panel}`}>
          <p className="kicker tw:m-0 tw:text-[0.9rem] tw:font-bold tw:tracking-[0.08em] tw:text-(--eyebrow)">
            КОНСТРУКТОР
          </p>
          <h2 className="tw:mt-[10px] tw:max-w-[28ch] tw:text-[clamp(1.45rem,_3vw,_2.25rem)] tw:leading-[1.3] tw:[font-family:'Unbounded',_sans-serif]">
            Соберите курс из своих материалов
          </h2>
          <p className={`${bodyText} tw:m-[14px_0_0] tw:max-w-[64ch]`}>
            Например, из инструкции и нескольких конспектов можно собрать курс
            для новых сотрудников. На холсте видно, из каких материалов состоит
            каждый урок и как уроки связаны с модулями.
          </p>
          {canCreateCourse && (
            <Link
              to="/drag-and-drop-course"
              className="btn btn-flat tw:mt-[14px] tw:inline-flex tw:rounded-[999px] tw:border tw:border-(--line) tw:px-[20px] tw:py-[12px] tw:font-[700] tw:text-(--ink-accent) tw:no-underline"
            >
              Открыть конструктор
            </Link>
          )}
        </div>
        <div className="home-usp-grid tw:grid tw:grid-cols-[repeat(3,_minmax(0,_1fr))] tw:gap-[16px] tw:max-980:grid-cols-[1fr]">
          <article
            className={`${panel} tw:flex tw:min-h-[176px] tw:flex-col tw:gap-[14px] tw:max-760:min-h-0`}
          >
            <strong className={cardHeading}>Материалы</strong>
            <span className={bodyText}>
              Загрузите PDF, DOCX или текстовые файлы на холст.
            </span>
          </article>
          <article
            className={`${panel} tw:flex tw:min-h-[176px] tw:flex-col tw:gap-[14px] tw:max-760:min-h-0`}
          >
            <strong className={cardHeading}>Уроки</strong>
            <span className={bodyText}>
              Объедините материалы по теме в уроки.
            </span>
          </article>
          <article
            className={`${panel} tw:flex tw:min-h-[176px] tw:flex-col tw:gap-[14px] tw:max-760:min-h-0`}
          >
            <strong className={cardHeading}>Модули</strong>
            <span className={bodyText}>
              Сгруппируйте уроки и проверьте структуру в предпросмотре.
            </span>
          </article>
        </div>
      </section>

      <section
        className="container section tw:relative tw:z-[1] tw:w-[min(1760px,_calc(100%_-_32px))] tw:max-w-[100%] tw:mt-[64px] tw:m-[0_auto] tw:min-1180:[&:has(.lesson-editor-block-row.has-ai)]:w-[min(1760px,_99vw)]"
        id="about"
      >
        <SectionTop label="01" title="Что внутри курса" />
        <div className="point-list tw:mt-[22px] tw:grid tw:gap-[14px] tw:grid-cols-[repeat(3,_minmax(0,_1fr))] tw:max-1100:grid-cols-[1fr]">
          {points.map((item) => (
            <article
              key={item}
              className={`${panel} tw:min-h-[176px] tw:max-760:min-h-0`}
            >
              <p className={`${bodyText} tw:m-0`}>{item}</p>
            </article>
          ))}
        </div>
      </section>

      <section
        className="container section tw:relative tw:z-[1] tw:w-[min(1760px,_calc(100%_-_32px))] tw:max-w-[100%] tw:mt-[64px] tw:m-[0_auto] tw:min-1180:[&:has(.lesson-editor-block-row.has-ai)]:w-[min(1760px,_99vw)]"
        id="flow"
      >
        <SectionTop label="02" title="Как создать курс с ИИ" />
        <div className="flow-grid tw:mt-[22px] tw:grid tw:gap-[14px] tw:grid-cols-[repeat(3,_minmax(0,_1fr))] tw:max-1100:grid-cols-[1fr]">
          {steps.map((step, index) => (
            <article
              key={step.title}
              className={`${panel} tw:min-h-[176px] tw:max-760:min-h-0`}
            >
              <b className="tw:block tw:text-(--accent) tw:mb-[10px]">
                {String(index + 1).padStart(2, '0')}
              </b>
              <h3 className={`tw:mb-[10px] ${cardHeading}`}>{step.title}</h3>
              <p className={`${bodyText} tw:m-0`}>{step.text}</p>
            </article>
          ))}
        </div>
      </section>

      <section
        className={`container cta ${panel} tw:relative tw:z-[1] tw:mx-auto tw:mt-[64px] tw:mb-[46px] tw:flex tw:w-[min(1760px,_calc(100%_-_32px))] tw:items-center tw:justify-between tw:gap-[24px] tw:max-760:flex-col tw:max-760:items-start`}
        id="cta"
      >
        <div>
          <h2 className="tw:text-[clamp(1.4rem,_3vw,_2.1rem)] tw:[font-family:'Unbounded',_sans-serif]">
            Хотите сначала попробовать?
          </h2>
          <p className={`${bodyText} tw:m-[10px_0_0]`}>
            В «Быстром старте» можно посмотреть пробный курс и разобраться, как
            устроены уроки и задания.
          </p>
        </div>
        <Link
          to="/quick-start"
          className="btn btn-solid tw:inline-flex tw:shrink-0 tw:items-center tw:justify-center tw:rounded-full tw:bg-(--cta) tw:px-[20px] tw:py-[12px] tw:font-bold tw:text-(--text-solid) tw:no-underline"
        >
          Открыть быстрый старт
        </Link>
      </section>
    </>
  );
}
