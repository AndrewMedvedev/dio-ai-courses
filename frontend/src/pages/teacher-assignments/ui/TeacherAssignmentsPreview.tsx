import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { CourseCatalog } from '@/widgets/course-catalog';
import { ConfirmDialog } from '@/shared/ui/confirm-dialog';
import { resolveTheme, useThemeStore } from '@/shared/lib/theme';
import { Header } from '@/widgets/header';
import { CourseManagementNav } from '@/widgets/course-management';
import { TooltipLayer } from '@/shared/ui/tooltip-layer';
import { newAssignment } from '../model/demo';
import { useTeacherDemo } from '../model/store';
import { sections, type Assignment } from '../model/types';
import { AssignmentBank } from './AssignmentBank';
import { AssignmentEditor } from './AssignmentEditor';
import { StudentWorks } from './StudentWorks';
import { AttemptReview } from './AttemptReview';
import { AssignmentSettings } from './AssignmentSettings';
import { Button, Heading, Notice, panel } from './controls';

type Screen =
  | 'catalog'
  | 'bank'
  | 'works'
  | 'settings'
  | 'assignment'
  | 'attempt'
  | 'overview'
  | 'contents';
const screenLabels: Record<Screen, string> = {
  catalog: 'Каталог',
  bank: 'Банк заданий',
  works: 'Работы учащихся',
  settings: 'Настройки заданий',
  assignment: 'Задание',
  attempt: 'Проверка работы',
  overview: 'Обзор курса',
  contents: 'Содержание',
};

export function TeacherAssignmentsPreview() {
  const [, setSearchParams] = useSearchParams();
  const [screen, setActiveScreen] = useState<Screen>(() => {
    const saved = new URLSearchParams(window.location.search).get('screen');
    return ['overview', 'bank', 'works', 'settings', 'contents'].includes(
      saved || '',
    )
      ? (saved as Screen)
      : 'catalog';
  });
  function setScreen(next: Screen) {
    setActiveScreen(next);
    setSearchParams(
      (previous) => {
        const updated = new URLSearchParams(previous);
        updated.set(
          'screen',
          next === 'assignment' ? 'bank' : next === 'attempt' ? 'works' : next,
        );
        return updated;
      },
      { replace: true },
    );
  }
  const [selected, setSelected] = useState<Assignment | null>(null);
  const [attemptId, setAttemptId] = useState('');
  const [creating, setCreating] = useState(false);
  const [scope, setScope] = useState('');
  const [role, setRole] = useState('teacher');
  const [navOpen, setNavOpen] = useState(false);
  const [resetOpen, setResetOpen] = useState(false);
  const [leaveFor, setLeaveFor] = useState<Screen | null>(null);
  const [formDirty, setFormDirty] = useState(false);
  const [navigationCollapsed, setNavigationCollapsed] = useState(true);
  const [feedbackOpen, setFeedbackOpen] = useState(false);
  const draft = useTeacherDemo((s) => s.draft);
  const reset = useTeacherDemo((s) => s.reset);
  const theme = useThemeStore((s) => s.theme);
  const toggleTheme = useThemeStore((s) => s.toggleTheme);
  const canEdit = role === 'teacher';
  const canReview = role !== 'observer';
  useEffect(() => {
    const apply = () => {
      document.documentElement.dataset.theme = resolveTheme(theme);
    };
    apply();
    const media = window.matchMedia('(prefers-color-scheme: dark)');
    media.addEventListener('change', apply);
    return () => media.removeEventListener('change', apply);
  }, [theme]);
  useEffect(() => {
    const guard = (event: BeforeUnloadEvent) => {
      if (draft || formDirty) {
        event.preventDefault();
        event.returnValue = '';
      }
    };
    window.addEventListener('beforeunload', guard);
    return () => window.removeEventListener('beforeunload', guard);
  }, [draft, formDirty]);
  function navigate(next: Screen) {
    if ((screen === 'assignment' && draft) || formDirty) {
      setLeaveFor(next);
      return;
    }
    setScreen(next);
    setNavOpen(false);
  }
  function openAssignment(assignment: Assignment) {
    setSelected(assignment);
    setCreating(false);
    setScreen('assignment');
  }
  const nav = [
    ['overview', 'Обзор курса', 'book'],
    ['contents', 'Содержание', 'file'],
    ['bank', 'Банк заданий', 'grid'],
    ['works', 'Работы учащихся', 'file'],
    ...(canEdit ? [['settings', 'Настройки заданий', 'edit']] : []),
  ];
  return (
    <div
      className={`tw:min-h-screen tw:bg-(--canvas-bg) tw:text-(--text) tw:pl-(--app-navigation-width) tw:max-980:[--app-navigation-width:76px] ${navigationCollapsed ? 'tw:[--app-navigation-width:76px]' : 'tw:[--app-navigation-width:272px]'}`}
      onClickCapture={(event) => {
        const anchor =
          event.target instanceof Element
            ? event.target.closest<HTMLAnchorElement>('a[href]')
            : null;
        if (
          !anchor ||
          event.button !== 0 ||
          event.ctrlKey ||
          event.metaKey ||
          event.shiftKey ||
          event.altKey ||
          anchor.target === '_blank'
        )
          return;
        event.preventDefault();
        event.stopPropagation();
        if (
          ['/', '/courses', '/my-courses'].includes(
            new URL(anchor.href).pathname,
          )
        ) {
          navigate('catalog');
          return;
        }
        window.location.assign(anchor.href);
      }}
    >
      <Header
        theme={resolveTheme(theme)}
        toggleTheme={toggleTheme}
        collapsed={navigationCollapsed}
        onToggleNavigation={() => setNavigationCollapsed((value) => !value)}
        canReadCourse
        canCreateCourse={canEdit}
        notificationsHref="/notifications"
        demoNotifications={[]}
        unreadNotifications={0}
        onFeedback={() => setFeedbackOpen(true)}
      />
      <TooltipLayer scope=".main-navigation" />
      <div className="tw:mx-auto tw:max-w-[1760px] tw:p-[24px] tw:max-760:p-[14px]">
        <div className="tw:mb-[24px] tw:flex tw:flex-wrap tw:items-center tw:justify-between tw:gap-[16px] tw:rounded-[12px] tw:border tw:border-solid tw:border-(--line) tw:bg-(--surface) tw:p-[12px_18px]">
          <p className="tw:m-0 tw:text-[15px] tw:leading-[1.6]">
            <strong>Демо учительского раздела</strong> · Без бэкенда. Изменения
            хранятся только в этой вкладке.
          </p>
          <div className="tw:flex tw:flex-wrap tw:items-center tw:gap-[12px]">
            <label className="tw:flex tw:items-center tw:gap-[8px] tw:text-[14px]">
              Демо-права
              <select
                className="tw:rounded-[8px] tw:border tw:border-solid tw:border-(--line) tw:bg-(--canvas-bg) tw:p-[8px] tw:text-(--text)"
                value={role}
                onChange={(e) => {
                  if (draft || formDirty) {
                    setLeaveFor('bank');
                    return;
                  }
                  setRole(e.target.value);
                  setScreen('bank');
                }}
              >
                <option value="teacher">Автор и проверяющий</option>
                <option value="reviewer">Только проверяющий</option>
                <option value="observer">Только просмотр</option>
              </select>
            </label>
            <Button onClick={() => setResetOpen(true)}>Сбросить демо</Button>
          </div>
        </div>
        <nav
          aria-label="Хлебные крошки"
          className="tw:mb-[22px] tw:flex tw:flex-wrap tw:gap-[8px] tw:text-[15px] tw:text-(--muted)"
        >
          <button
            type="button"
            className="tw:border-0 tw:bg-transparent tw:p-0 tw:[font:inherit] tw:text-(--muted) tw:cursor-pointer tw:underline-offset-4 tw:hover:underline"
            onClick={() => navigate('catalog')}
          >
            Каталог
          </button>
          <span aria-hidden="true">›</span>
          <span>Основы работы с API</span>
          <span aria-hidden="true">›</span>
          <span>{screenLabels[screen]}</span>
        </nav>
        {screen !== 'catalog' && (
          <div className="tw:mb-[16px] tw:hidden tw:max-980:block">
            <Button
              onClick={() => setNavOpen(!navOpen)}
              aria-expanded={navOpen}
              aria-controls="teacher-course-navigation"
            >
              Меню курса
            </Button>
          </div>
        )}
        {screen === 'catalog' ? (
          <main>
            <CourseCatalog
              title="Каталог"
              intro="Выберите тестовый курс, чтобы открыть его страницу, задания и работы учащихся. Все действия в этом режиме выполняются локально."
              coursesData={[
                {
                  id: 'teacher-demo-course',
                  title: 'Основы работы с API',
                  difficulty: 'beginner',
                  tags: ['HTTP', 'API', 'backend'],
                },
              ]}
              canReadCourse
              showCreateCta={false}
              totalItems={1}
              openCourse={() => {
                setScope('');
                navigate('overview');
              }}
              openCreator={() => {}}
            />
          </main>
        ) : (
          <div className="tw:grid tw:grid-cols-[280px_minmax(0,1fr)] tw:items-start tw:gap-[24px] tw:max-1300:grid-cols-[260px_minmax(0,1fr)] tw:max-980:grid-cols-1">
            <aside
              id="teacher-course-navigation"
              className={`${panel} tw:sticky tw:top-[90px] tw:p-[24px] tw:max-980:static ${navOpen ? '' : 'tw:max-980:hidden'}`}
            >
              <p className="tw:mt-0 tw:mb-[16px] tw:text-[13px] tw:font-bold tw:tracking-[0.04em] tw:text-(--muted)">
                УПРАВЛЕНИЕ КУРСОМ
              </p>
              <h2 className="tw:mb-[20px] tw:text-[26px] tw:leading-[1.4]">
                Основы работы
                <br />с API
              </h2>
              <p className="tw:mb-[24px] tw:rounded-[7px] tw:bg-(--surface) tw:p-[7px_10px] tw:text-[14px] tw:text-(--muted)">
                Версия курса · 3
              </p>
              <div className="tw:border-0 tw:border-y tw:border-solid tw:border-(--line) tw:py-[20px]">
                <CourseManagementNav
                  items={nav.map(([key, label]) => ({
                    id: key,
                    label,
                    current:
                      screen === key ||
                      (screen === 'assignment' && key === 'bank') ||
                      (screen === 'attempt' && key === 'works'),
                    onSelect: () => navigate(key as Screen),
                  }))}
                />
              </div>
              <p className="tw:mt-[24px] tw:mb-[12px] tw:text-[13px] tw:font-bold tw:text-(--muted)">
                СТРУКТУРА КУРСА
              </p>
              <div className="tw:grid tw:gap-[5px]">
                {['', ...sections.slice(1)].map((s, i) => (
                  <button
                    key={s}
                    onClick={() => {
                      if ((screen === 'assignment' && draft) || formDirty) {
                        setLeaveFor('bank');
                        return;
                      }
                      setScope(s);
                      setScreen('bank');
                      setNavOpen(false);
                    }}
                    aria-pressed={scope === s}
                    className={`tw:rounded-[8px] tw:border-0 tw:bg-transparent tw:p-[10px_8px] tw:text-left tw:[font-family:inherit] tw:text-[15px] tw:leading-[1.6] tw:text-(--text) tw:cursor-pointer tw:aria-pressed:bg-(--surface) tw:focus-visible:outline-2 tw:focus-visible:outline-(--eyebrow) ${i > 1 ? 'tw:ml-[12px] tw:border-0 tw:border-l tw:border-solid tw:border-(--line)' : ''}`}
                  >
                    {s || 'Весь курс'}
                  </button>
                ))}
              </div>
              <p className="tw:mt-[40px] tw:mb-0 tw:text-[14px] tw:leading-[1.7] tw:text-(--muted)">
                Задание можно привязать к курсу, модулю или уроку.
              </p>
            </aside>
            <main className="tw:min-w-0 tw:pb-[48px]">
              {draft && screen !== 'assignment' && canEdit && (
                <div className="tw:mb-[24px]">
                  <Notice>
                    Есть незавершённый черновик «{draft.title || 'Без названия'}
                    ».{' '}
                    <Button
                      onClick={() => {
                        setSelected(draft);
                        setCreating(
                          !useTeacherDemo
                            .getState()
                            .assignments.some((a) => a.id === draft.id),
                        );
                        setScreen('assignment');
                      }}
                    >
                      Продолжить
                    </Button>
                  </Notice>
                </div>
              )}
              {screen === 'bank' && (
                <AssignmentBank
                  scope={scope}
                  canEdit={canEdit}
                  onOpen={openAssignment}
                  onCreate={() => {
                    const assignment =
                      draft || newAssignment(scope || sections[0]);
                    useTeacherDemo.getState().setDraft(assignment);
                    setSelected(assignment);
                    setCreating(
                      !useTeacherDemo
                        .getState()
                        .assignments.some((a) => a.id === assignment.id),
                    );
                    setScreen('assignment');
                  }}
                />
              )}
              {screen === 'assignment' && selected && (
                <AssignmentEditor
                  key={selected.id}
                  initial={selected}
                  creating={creating}
                  canEdit={canEdit}
                  onBack={() => setScreen('bank')}
                />
              )}
              {screen === 'works' && (
                <StudentWorks
                  scope={scope}
                  onOpen={(attempt) => {
                    setAttemptId(attempt.id);
                    setScreen('attempt');
                  }}
                />
              )}
              {screen === 'attempt' && (
                <AttemptReview
                  key={attemptId}
                  id={attemptId}
                  canReview={canReview}
                  onDirty={setFormDirty}
                  onBack={() => setScreen('works')}
                />
              )}
              {screen === 'settings' && (
                <AssignmentSettings canEdit={canEdit} onDirty={setFormDirty} />
              )}
              {screen === 'overview' && (
                <>
                  <section className={panel}>
                    <p className="tw:mt-0 tw:mb-[20px] tw:text-[14px] tw:text-(--eyebrow) tw:font-semibold">
                      КУРС · НАЧАЛЬНЫЙ УРОВЕНЬ
                    </p>
                    <Heading
                      title="Основы работы с API"
                      description="От первого запроса к собственной интеграции."
                    />
                    <p className="tw:text-[18px] tw:leading-[1.8] tw:text-(--muted)">
                      Разберитесь с клиент-серверным взаимодействием, методами
                      HTTP и структурой запросов. Закрепите знания в тестах и
                      практике.
                    </p>
                    <div className="tw:my-[28px] tw:flex tw:flex-wrap tw:gap-[12px] tw:text-[15px] tw:text-(--muted)">
                      {['3 модуля', '12 уроков', 'Теория и практика'].map(
                        (label) => (
                          <span
                            key={label}
                            className="tw:rounded-[10px] tw:bg-(--surface) tw:p-[10px_14px]"
                          >
                            {label}
                          </span>
                        ),
                      )}
                    </div>
                    <div className="tw:mt-[24px] tw:flex tw:flex-wrap tw:gap-[12px]">
                      <Button primary onClick={() => navigate('contents')}>
                        Посмотреть программу
                      </Button>
                    </div>
                  </section>
                  <section className={`${panel} tw:mt-[24px]`}>
                    <h2 className="tw:text-[26px]">После курса вы сможете</h2>
                    <ul className="tw:mt-[24px] tw:mb-0 tw:grid tw:gap-[18px] tw:pl-[24px] tw:text-[17px] tw:leading-[1.7]">
                      <li>
                        Понимать, как клиент и сервер обмениваются данными.
                      </li>
                      <li>Выбирать HTTP-методы и разбирать коды ответа.</li>
                      <li>Собирать запросы к API и проверять результат.</li>
                    </ul>
                  </section>
                  <div className="tw:mt-[24px]">
                    <Notice>
                      Редактор самого курса, метрики, сессии теории и
                      приглашения в этот прототип не подключены. Здесь
                      реализуется только учительская работа с заданиями.
                    </Notice>
                  </div>
                </>
              )}
              {screen === 'contents' && (
                <>
                  <Heading
                    title="Содержание курса"
                    description="Выберите раздел, чтобы посмотреть связанные задания."
                  />
                  <section className={`${panel} tw:grid tw:gap-[12px]`}>
                    {sections.map((s) => (
                      <Button
                        key={s}
                        onClick={() => {
                          setScope(s === 'Весь курс' ? '' : s);
                          setScreen('bank');
                        }}
                      >
                        {s}
                      </Button>
                    ))}
                  </section>
                </>
              )}
            </main>
          </div>
        )}
      </div>
      <ConfirmDialog
        open={feedbackOpen}
        title="Обратная связь"
        description="В демонстрации заданий отправка обратной связи на сервер отключена. Остальные разделы платформы можно открыть через основное меню слева."
        confirmLabel="Понятно"
        onCancel={() => setFeedbackOpen(false)}
        onConfirm={() => setFeedbackOpen(false)}
      />
      <ConfirmDialog
        open={resetOpen}
        title="Сбросить демонстрационные данные?"
        description="Созданные в демо задания, черновики и проверки в этой вкладке будут заменены исходными примерами. Реальные данные не затрагиваются."
        onCancel={() => setResetOpen(false)}
        onConfirm={() => {
          reset();
          setScreen('bank');
          setScope('');
          setResetOpen(false);
        }}
      />
      <ConfirmDialog
        open={leaveFor !== null}
        title="Есть несохранённые изменения"
        description={
          formDirty
            ? 'Несохранённые изменения проверки или настроек будут потеряны.'
            : 'Черновик задания останется в этой вкладке. Его можно продолжить из банка заданий.'
        }
        confirmLabel={
          formDirty ? 'Перейти без сохранения' : 'Перейти, сохранив черновик'
        }
        onCancel={() => setLeaveFor(null)}
        onConfirm={() => {
          if (leaveFor) setScreen(leaveFor);
          setFormDirty(false);
          setLeaveFor(null);
          setNavOpen(false);
        }}
      />
    </div>
  );
}
