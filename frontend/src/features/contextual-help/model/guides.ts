export interface HelpStep {
  title: string;
  text: string;
  target: string;
  waitForTarget?: boolean;
  action?: string;
  reveal?: string | string[];
  revealAlways?: boolean;
  anchor?: string;
  placement?: 'below-end' | 'right-start' | 'inside-bottom-end' | 'above-end';
  preferredWidth?: number;
  optional?: boolean;
  scrollTarget?: boolean;
  dragDemo?: boolean;
  /** Только эти элементы доступны для действий пользователя во время шага. */
  interactive?: string;
}
export interface HelpGuide {
  label: string;
  steps: HelpStep[];
}
export const helpGuides = {
  home: {
    label: 'Знакомство с платформой',
    steps: [
      {
        title: 'Настройте главное меню',
        text: 'Нажмите стрелку у логотипа, чтобы свернуть меню слева. Нажмите ещё раз, чтобы вернуть подписи. На телефоне меню сразу показано значками.',
        target:
          '.main-navigation [data-help="toggle-navigation"], .main-navigation',
        reveal:
          '.main-navigation [data-help="toggle-navigation"][aria-expanded="false"]',
        revealAlways: true,
        anchor: '.main-navigation [data-help="toggle-navigation"]',
        placement: 'right-start',
        interactive: '.main-navigation [data-help="toggle-navigation"]',
      },
      {
        title: 'Выберите удобную тему',
        text: 'Нажмите значок солнца, чтобы сменить тему. Платформа запомнит ваш выбор в этом браузере.',
        target: '.header [data-help="toggle-theme"]',
        interactive: '.header [data-help="toggle-theme"]',
        placement: 'below-end',
      },
      {
        title: 'Оставьте обратную связь',
        text: 'Нажмите «Обратная связь», чтобы оценить платформу, сообщить о проблеме или предложить улучшение.',
        target: '.header [data-help="feedback"]',
        interactive: '.header [data-help="feedback"], .feedback-modal',
        placement: 'below-end',
      },
      {
        title: 'Профиль',
        text: 'Откройте профиль, чтобы посмотреть данные аккаунта или изменить имя, никнейм и аватар.',
        target: '.main-navigation a[href="/profile"]',
        optional: true,
      },
      {
        title: 'Каталог',
        text: 'Выберите тему и уровень в каталоге. Откройте описание курса, чтобы начать обучение.',
        target: '.main-navigation a[href="/courses"]',
        optional: true,
      },
      {
        title: 'Мои курсы',
        text: 'Здесь собраны ваши программы и курсы, к которым вы присоединились. Откройте курс, чтобы продолжить с сохранённого места.',
        target: '.main-navigation a[href="/my-courses"]',
        optional: true,
      },
      {
        title: 'Конструктор',
        text: 'Добавьте файлы на холст и объедините их в уроки и модули. Перед сборкой проверьте структуру курса.',
        target: '.main-navigation a[href="/drag-and-drop-course"]',
        optional: true,
      },
      {
        title: 'Создать с ИИ',
        text: 'Опишите тему и цель курса в чате с ИИ. Ответьте на вопросы и подтвердите описание, чтобы запустить генерацию.',
        target: '.main-navigation a[href="/creator"]',
        optional: true,
      },
      {
        title: 'Быстрый старт',
        text: 'Откройте «Быстрый старт», чтобы повторить знакомство или попробовать теорию, учебный чат, вопросы и практику.',
        target: '.main-navigation a[href="/quick-start"]',
      },
    ],
  },
  learningTraining: {
    label: 'Обучение',
    steps: [
      {
        title: 'Содержание и теория',
        text: 'В дереве выделен текущий урок. Под ним находятся теория, вопросы и практика. Текст теории можно пролистать целиком. Дальше попробуем свернуть дерево курса.',
        target: '.training-lesson .course-nav-tree',
      },
      {
        title: 'Сверните дерево курса',
        text: 'Дерево можно свернуть стрелкой. Книжка рядом с уроком позволяет снова открыть содержание. Попробуйте свернуть дерево, затем продолжим с вопросами.',
        target: '.training-lesson .course-contents-toggle',
      },
      {
        title: 'ИИ-помощник по уроку',
        text: 'Нажмите «Спросить ИИ», чтобы разобрать сложное место, посмотреть пример или получить подсказку к заданию. Чат можно держать открытым рядом с уроком.',
        target: '.training-lesson [data-help="lesson-mentor"]',
        interactive:
          '.training-lesson [data-help="lesson-mentor"], .ai-chat-panel .ai-chat-composer, .ai-chat-close',
      },
      {
        title: 'Проверьте понимание',
        text: 'Выберите вариант и нажмите «Проверить ответ». Кнопка «К теории» возвращает к материалу. «Далее» в подсказке откроет практику.',
        target: '.training-lesson-content',
        interactive: '.training-lesson-content',
      },
      {
        title: 'Попробуйте практику',
        text: 'В учебном примере решение можно менять прямо в поле. Проверьте его кнопкой под кодом или нажмите «Далее», чтобы проверить готовый пример.',
        target: '.training-lesson textarea',
        interactive:
          '.training-lesson textarea, .training-lesson [data-training-check]',
      },
      {
        title: 'Знакомство завершено',
        text: 'Теперь вы знаете, как переходить между частями урока и пользоваться деревом. Пробный курс останется в «Моих курсах» в этом браузере.',
        target: '.training-lesson [data-training-finish]',
      },
    ],
  },
  creatorTraining: {
    label: 'Чат',
    steps: [
      {
        title: 'Здесь начинается создание курса',
        text: 'Начните с названия курса в поле внизу. «Отправить» отправляет ответ. В знакомстве используются готовые ответы. Можно написать свой ответ или нажать «Далее», чтобы ответить примером.',
        target: '.creator-training .ai-chat-input',
      },
      {
        title: 'Определите цель',
        text: 'Укажите, чему должен научиться студент. Ответьте в чате или нажмите «Далее» — учебный пример заполнит этот шаг за вас.',
        target: '.creator-training .ai-chat-input',
      },
      {
        title: 'Выберите длительность',
        text: 'Задайте срок обучения. Варианты над полем ввода помогают быстро заполнить ответ; затем нажмите «Отправить».',
        target: '.creator-training .ai-chat-input',
      },
      {
        title: 'Уточните формат',
        text: 'Выберите сочетание теории и практики. В рабочем чате эти ответы помогают ИИ подобрать структуру программы.',
        target: '.creator-training .ai-chat-input',
      },
      {
        title: 'Укажите уровень',
        text: 'Подберите сложность под будущую аудиторию. Выберите вариант над полем или введите свой ответ.',
        target: '.creator-training .ai-chat-input',
      },
      {
        title: 'Опишите аудиторию',
        text: 'Расскажите, для кого курс и где слушатели применят новые знания. В знакомстве можно использовать готовый пример.',
        target: '.creator-training .ai-chat-input',
      },
      {
        title: 'Добавьте материалы',
        text: 'Укажите, какие материалы нужно учесть. В рабочем чате кнопка «+» прикрепляет документы. Для знакомства достаточно текстового ответа.',
        target: '.creator-training .ai-chat-input',
      },
      {
        title: 'Подтвердите запуск',
        text: 'Нажмите «Проверить описание». В учебном режиме после подтверждения откроется готовый пример без обращения к ИИ.',
        target: '.creator-training [data-training-next]',
      },
      {
        title: 'Пробный курс готов',
        text: 'Откройте готовый пример: попробуйте дерево курса, теорию, проверочные вопросы и практику. Рабочая переписка остаётся в обычном разделе создания курса.',
        target: '.creator-training [data-training-next]',
      },
    ],
  },
  courses: {
    label: 'Каталог',
    steps: [
      {
        title: 'Выберите готовый курс',
        text: 'Здесь собраны готовые программы. Откройте карточку, чтобы узнать о курсе и перейти к обучению.',
        target: '.courses-catalog-grid',
      },
      {
        title: 'Найдите нужную программу',
        text: 'Ищите по названию и выбирайте уровень и тему. Фильтры помогают сузить список курсов.',
        target: '.courses-tab input[type="search"], .courses-tab input',
      },
    ],
  },
  creator: {
    label: 'Создание курса',
    steps: [
      {
        title: 'Создание курса с ИИ',
        text: 'Начните с темы и цели курса. Помощник по очереди уточнит длительность, формат, уровень, аудиторию и материалы.',
        target: '.creator-chat-main',
      },
      {
        title: 'Опишите ваш курс',
        text: 'Введите ответ здесь. Enter отправляет сообщение, Shift + Enter добавляет строку. Отправка запускает настоящий диалог с ИИ.',
        target: '.creator-chat-main textarea',
      },
      {
        title: 'Прикрепите материалы',
        text: 'Кнопка «+» добавляет документы. Перед генерацией помощник покажет описание и цели: проверьте их и подтвердите запуск. Подсказки сами ничего не отправляют.',
        target: '.creator-chat-main [aria-label="Прикрепить файлы"]',
      },
      {
        title: 'Вернитесь к результату',
        text: 'Готовый курс появится в «Моих курсах». Генерацию можно оставить работать и вернуться позже.',
        target: '.main-navigation a[href="/my-courses"]',
      },
    ],
  },
  learning: {
    label: 'Обучение',
    steps: [
      {
        title: 'Содержание курса',
        text: 'Выберите курс, откройте модуль и урок. Внутри урока появится дерево: здесь модули, текущий урок, следующие уроки и ваш прогресс.',
        target: '.course-nav-tree',
        reveal: '.course-contents-toggle',
        waitForTarget: true,
      },
      {
        title: 'Теория урока',
        text: 'Здесь находится материал урока. Нажмите «Теория» под текущим уроком, чтобы вернуться к чтению.',
        target: '.course-nav-lesson-part[aria-label="Теория"]',
        action: '.course-nav-lesson-part[aria-label="Теория"]',
      },
      {
        title: 'Проверочные вопросы',
        text: 'Вопросы проверяют понимание теории. Этот пункт переключает содержимое того же урока.',
        target: '.course-nav-lesson-part[aria-label="Проверочные вопросы"]',
        action: '.course-nav-lesson-part[aria-label="Проверочные вопросы"]',
      },
      {
        title: 'Практика',
        text: 'Практика помогает применить прочитанное. После неё следующий урок можно открыть компактной строкой ниже в дереве.',
        target: '.course-nav-lesson-part[aria-label="Практика"]',
        action: '.course-nav-lesson-part[aria-label="Практика"]',
      },
      {
        title: 'Настройте рабочее пространство',
        text: 'Дерево сворачивается этой стрелкой. Книжка рядом с уроком позволяет снова открыть его и перейти к другому материалу.',
        target: '.course-nav-tree [aria-label="Свернуть содержание"]',
        action: '.course-nav-lesson-part[aria-label="Теория"]',
      },
      {
        title: 'ИИ-помощник по уроку',
        text: 'На вкладке «Теория» нажмите «Спросить ИИ», чтобы разобрать сложное место или посмотреть пример. Во время проверочных вопросов и практики чат недоступен.',
        target: '.lesson-chat-open-button, .lesson-page-ai-chat',
      },
    ],
  },
  dnd: {
    label: 'Конструктор курса',
    steps: [
      {
        title: 'Подготовьте курс',
        text: 'Задайте название, описание и сложность курса. На полотне можно написать урок с нуля или загрузить документ. Дальше мы покажем работу на учебном примере. Когда вы закроете обучение, вернётся ваш черновик.',
        target: '.dnd-start-form, .dnd-topbar',
        action: '[data-help-dnd-end]',
        waitForTarget: true,
      },
      {
        title: 'Загрузите материал',
        text: 'В рабочем курсе нажмите «Загрузить материал» или перетащите файл с компьютера на полотно. На карточке материала видно, когда он готов к использованию в уроке.',
        target: '[data-help="dnd-upload-material"]',
        placement: 'below-end',
        action: '[data-help-dnd-action="materials"]',
        scrollTarget: true,
      },
      {
        title: 'Соберите урок',
        text: 'Перетащите готовый материал на другой и отпустите. В форме задайте название и порядок материалов. Если хотите написать урок сами, нажмите «Урок с нуля» на полотне.',
        target: '.dnd-create-lesson',
        action: '[data-help-dnd-action="lesson"]',
        interactive: '.dnd-create-lesson li[draggable="true"]',
        dragDemo: true,
        preferredWidth: 350,
      },
      {
        title: 'Соберите модуль',
        text: 'Перетащите свободный урок на другой и отпустите. В форме назовите модуль и задайте порядок уроков. Из одного урока модуль можно создать через его меню.',
        target: '.dnd-create-module',
        action: '[data-help-dnd-action="module"]',
        dragDemo: true,
        preferredWidth: 350,
      },
      {
        title: 'Как перемещать модули',
        text: 'Чтобы сдвинуть рабочую область, потяните за пустое место. Чтобы переставить модуль, потяните за его заголовок. Новый порядок сохранится автоматически.',
        target: '.dnd-canvas .dnd-module-head',
        action: '[data-help-dnd-action="workspace"]',
        interactive:
          '.dnd-canvas .react-flow__pane, .dnd-canvas .dnd-module-head',
      },
      {
        title: 'Масштаб и мини-карта',
        text: 'Кнопки «+» и «−» справа внизу меняют масштаб. Над ними находится мини-карта: она показывает, какую часть курса вы видите. Если карта скрыта, нажмите значок карты справа от кнопок масштаба.',
        target: '[data-help="dnd-zoom"]',
        anchor: '.dnd-minimap',
        placement: 'above-end',
        action: '[data-help-dnd-action="workspace"]',
        interactive: '[data-help="dnd-zoom"], .dnd-minimap',
      },
      {
        title: 'Перенесите урок',
        text: 'Перетащите урок в другой модуль или между уроками. Чтобы вынести урок из модуля, отпустите его на свободном месте полотна. Проверьте назначение и подтвердите перенос. «Отмена» вернёт карточку на прежнее место.',
        target: '.dnd-confirm-dialog',
        action: '[data-help-dnd-action="move"]',
      },
      {
        title: 'Откройте редактор урока',
        text: 'В меню карточки выберите «Редактировать урок», чтобы изменить описание или содержание, или «Посмотреть урок», чтобы открыть предпросмотр. Через «Загрузить материал» можно добавить файл прямо в конец урока. Размер редактора можно изменить, потянув за верхний или левый край либо за верхний левый угол.',
        target: '.dnd-lesson-editor',
        action: '[data-help-dnd-action="editor"]',
        interactive:
          '.dnd-lesson-editor [data-help="dnd-editor-resize"], .dnd-lesson-editor .lesson-editor-block-select',
      },
      {
        title: 'Посмотрите ИИ-редактор блока',
        text: 'На примере открыт чат для выбранного блока. В рабочем курсе откройте нужный блок, нажмите «ИИ-редактор» и опишите правку. Предложение можно применить или отклонить.',
        target:
          '.dnd-lesson-editor .lesson-ai-composer .ai-chat-composer-field',
        anchor: '.dnd-lesson-editor',
        placement: 'inside-bottom-end',
        preferredWidth: 380,
        action: '[data-help-dnd-action="ai"]',
      },
      {
        title: 'Проверьте порядок модулей',
        text: 'Откройте «Порядок модулей» и расставьте их так, как они должны идти в курсе. Затем нажмите «Проверить курс» в верхней панели. Чтобы вернуться к черновику, нажмите «Готово».',
        target: '.dnd-course-order',
        preferredWidth: 380,
        action: '[data-help-dnd-action="order"]',
      },
    ],
  },
  myCourses: {
    label: 'Мои курсы',
    steps: [
      {
        title: 'Ваши курсы',
        text: 'Здесь находятся созданные курсы и программы, к которым вы присоединились. Откройте карточку, чтобы продолжить.',
        target: '.courses-tab',
      },
      {
        title: 'Быстрый поиск',
        text: 'Ищите курс по названию и фильтруйте список по уровню и теме.',
        target: '.courses-tab input',
      },
    ],
  },
  profile: {
    label: 'Профиль',
    steps: [
      {
        title: 'Ваш профиль',
        text: 'Здесь находятся данные аккаунта. Нажмите «Редактировать профиль», чтобы изменить никнейм, ФИО или аватар.',
        target: '.profile-user-card [data-help="profile-edit"]',
        anchor: '.profile-user-card',
      },
      {
        title: 'Редактирование профиля',
        text: 'Откройте редактирование кнопкой в карточке. «Сохранить» применяет данные, «Отмена» возвращает просмотр. Подсказка не меняет ваши данные.',
        target: '.profile-edit-card form',
        interactive: '.profile-edit-card form',
        action: '.profile-user-card [data-help="profile-edit"]',
        anchor: '.profile-user-card',
        waitForTarget: true,
      },
    ],
  },
} satisfies Record<string, HelpGuide>;
export type HelpGuideId = keyof typeof helpGuides;

export function guideForPath(path: string): HelpGuideId | null {
  if (path === '/') return 'home';
  if (/^\/course\/[^/]+\/lesson\/[^/]+\/?$/.test(path)) return 'learning';
  if (path === '/courses') return 'courses';
  if (path === '/creator') return 'creator';
  if (path === '/drag-and-drop-course') return 'dnd';
  if (path === '/my-courses') return 'myCourses';
  if (path === '/profile') return 'profile';
  return null;
}
