import { useState } from 'react';
import learning from '../assets/course-preview.png';
import creator from '../assets/creator-demo.png';
import builder from '../assets/builder-demo.png';

const examples = [
  {
    label: '01 · ОБУЧЕНИЕ',
    title: 'Учитесь в своём темпе',
    body: 'Выберите готовый курс. Разбирайте теорию, отвечайте на вопросы и применяйте изученное в практических заданиях.',
    note: 'Если что-то непонятно, спросите ИИ-помощника прямо в уроке.',
    image: learning,
    caption: 'Программа курса',
    alt: 'Пример страницы курса с описанием и программой',
  },
  {
    label: '02 · СОЗДАНИЕ С ИИ',
    title: 'Начните с разговора',
    body: 'Опишите тему, цель и аудиторию. ИИ уточнит детали и поможет подготовить курс. Генерация начнётся после вашего подтверждения.',
    note: 'Результат сохранится черновиком: его можно проверить и отредактировать.',
    image: creator,
    caption: 'Тема и аудитория',
    alt: 'Пример чата создания курса: помощник уточняет цель обучения',
  },
  {
    label: '03 · КОНСТРУКТОР',
    title: 'Соберите из материалов',
    body: 'Загрузите документы, объедините их в уроки и соберите модули на холсте. Порядок и содержание курса остаются под вашим контролем.',
    note: 'Начните с готовых материалов или создайте урок с нуля.',
    image: builder,
    caption: 'Из документа в урок',
    alt: 'Пример конструктора: документ добавлен в урок, урок входит в модуль',
  },
];
export function HomeCarousel() {
  const [index, setIndex] = useState(0);
  const current = examples[index];
  const go = (direction: number) =>
    setIndex(
      (value) => (value + direction + examples.length) % examples.length,
    );
  return (
    <div
      role="region"
      aria-roledescription="карусель"
      aria-label="Примеры возможностей платформы"
      className="tw:grid tw:grid-cols-[minmax(0,0.85fr)_minmax(0,1.7fr)] tw:gap-[36px] tw:rounded-[30px] tw:border tw:border-solid tw:border-(--home-line) tw:bg-(--home-panel) tw:p-[clamp(20px,2.6vw,40px)] tw:max-980:grid-cols-1 tw:max-980:gap-[24px]"
    >
      <div
        className="tw:flex tw:min-w-0 tw:flex-col"
        aria-live="polite"
        aria-atomic="true"
      >
        <p className="tw:mt-0 tw:mb-[28px] tw:text-[13px] tw:font-bold tw:text-(--eyebrow)">
          {current.label}
        </p>
        <h3 className="tw:mt-0 tw:mb-[28px] tw:text-[clamp(26px,2.7vw,38px)] tw:leading-[1.3] tw:tracking-[-0.025em] tw:[font-family:Unbounded,sans-serif]">
          {current.title}
        </h3>
        <p className="tw:mt-0 tw:mb-[36px] tw:text-[18px] tw:leading-[1.7] tw:text-(--muted)">
          {current.body}
        </p>
        <p className="tw:mt-auto tw:mb-[32px] tw:pt-[16px] tw:text-[16px] tw:leading-[1.65] tw:text-(--muted)">
          {current.note}
        </p>
        <div className="tw:flex tw:gap-[10px]" aria-label="Выбрать пример">
          {examples.map((example, i) => (
            <button
              key={example.label}
              type="button"
              aria-label={example.title}
              aria-pressed={i === index}
              onClick={() => setIndex(i)}
              className="tw:group tw:flex tw:h-[32px] tw:w-[34px] tw:cursor-pointer tw:items-center tw:border-0 tw:bg-transparent tw:p-0 tw:focus-visible:outline-2 tw:focus-visible:outline-(--eyebrow)"
            >
              <span
                className={`tw:h-[4px] tw:w-full tw:rounded-full ${i === index ? 'tw:bg-(--home-marker)' : 'tw:bg-(--line-strong) tw:group-hover:bg-(--eyebrow)'}`}
              />
            </button>
          ))}
        </div>
      </div>
      <figure className="tw:m-0 tw:min-w-0">
        <div className="tw:relative tw:overflow-hidden tw:rounded-[20px] tw:bg-(--home-demo-bg)">
          <img
            src={current.image}
            alt={current.alt}
            width="1192"
            height="590"
            className="tw:block tw:aspect-[1192/590] tw:h-auto tw:w-full tw:object-contain"
            loading="lazy"
          />
          <button
            type="button"
            aria-label="Предыдущий пример"
            onClick={() => go(-1)}
            className="tw:absolute tw:left-0 tw:top-1/2 tw:flex tw:h-[52px] tw:w-[38px] tw:-translate-y-1/2 tw:cursor-pointer tw:items-center tw:justify-center tw:rounded-r-[12px] tw:border-0 tw:bg-(--home-demo-bg) tw:text-[32px] tw:text-(--home-demo-text) tw:hover:brightness-125 tw:focus-visible:outline-2 tw:focus-visible:outline-(--cta)"
          >
            ‹
          </button>
          <button
            type="button"
            aria-label="Следующий пример"
            onClick={() => go(1)}
            className="tw:absolute tw:right-0 tw:top-1/2 tw:flex tw:h-[52px] tw:w-[38px] tw:-translate-y-1/2 tw:cursor-pointer tw:items-center tw:justify-center tw:rounded-l-[12px] tw:border-0 tw:bg-(--home-demo-bg) tw:text-[32px] tw:text-(--home-demo-text) tw:hover:brightness-125 tw:focus-visible:outline-2 tw:focus-visible:outline-(--cta)"
          >
            ›
          </button>
        </div>
        <figcaption className="tw:flex tw:flex-wrap tw:items-center tw:justify-between tw:gap-[12px] tw:px-[8px] tw:pt-[20px] tw:text-[16px] tw:text-(--heading)">
          <span>{current.caption}</span>
          <span className="tw:text-[13px] tw:text-(--muted)">
            {index + 1} / {examples.length}
          </span>
        </figcaption>
      </figure>
    </div>
  );
}
