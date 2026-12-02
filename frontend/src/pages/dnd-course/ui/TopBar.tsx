import { useNavigate } from 'react-router-dom';
import { freeLessons } from '../lib/assembly';
import { canFinish, getGlobalSaveState } from '../model/selectors';
import { useDndCourseStore } from '../model/store';
import { ActionMenu, type MenuItem } from './common';
import { Icon, Spinner } from './icons';

const SAVE_TEXT = {
  saving: 'Сохраняем изменения…',
  error: 'Ошибка сохранения',
  dirty: 'Есть несохранённые изменения',
  saved: 'Все изменения сохранены',
};

export function TopBar({
  isMobile,
  onPreview,
}: {
  isMobile: boolean;
  onPreview: (params: { courseId: string }) => void;
}) {
  const navigate = useNavigate();
  const course = useDndCourseStore((state) => state.course);
  const hasModules = useDndCourseStore((state) => state.modules.length > 0);
  const hasItems = useDndCourseStore((state) =>
    Boolean(
      state.materials.length || state.lessons.length || state.modules.length,
    ),
  );
  const save = useDndCourseStore(getGlobalSaveState);
  const hasParked = useDndCourseStore((state) =>
    freeLessons(state.lessons, state.modules).some((lesson) =>
      Boolean(lesson.moduleId && !lesson.isLocal),
    ),
  );
  const saveText =
    save === 'saved' && hasParked
      ? 'Черновик сохранён локально'
      : SAVE_TEXT[save];
  const finishable = useDndCourseStore(canFinish);
  const finishing = useDndCourseStore((state) => Boolean(state.pending.finish));
  const paletteOpen = useDndCourseStore((state) => state.paletteOpen);
  const setPaletteOpen = useDndCourseStore((state) => state.setPaletteOpen);
  const fullscreen = useDndCourseStore((state) => state.fullscreen);
  const toggleFullscreen = useDndCourseStore((state) => state.toggleFullscreen);
  const openInspector = useDndCourseStore((state) => state.openInspector);
  const openFinish = useDndCourseStore((state) => state.openFinish);
  const view =
    useDndCourseStore((state) => state.viewMode) ||
    (isMobile ? 'list' : 'canvas');
  const setView = useDndCourseStore((state) => state.setViewMode);

  function preview() {
    if (course?.id) onPreview({ courseId: course.id });
  }

  const menu: MenuItem[] = [
    ...(isMobile
      ? [
          {
            key: 'settings',
            icon: 'settings',
            label: 'Настройки курса',
            onSelect: () => openInspector('course', 'main'),
          },
          ...(hasModules
            ? [
                {
                  key: 'preview',
                  icon: 'eye',
                  label: 'Просмотр курса',
                  onSelect: preview,
                },
              ]
            : []),
        ]
      : []),
    {
      key: 'view',
      icon: view === 'canvas' ? 'list' : 'canvas',
      label: view === 'canvas' ? 'Показать список' : 'Показать полотно',
      onSelect: () => setView(view === 'canvas' ? 'list' : 'canvas'),
    },
    {
      key: 'help',
      icon: 'help',
      label: 'Как пользоваться конструктором',
      onSelect: () => void navigate('/drag-and-drop-course?help=dnd'),
    },
    { key: 'sep', type: 'separator' },
    {
      key: 'reset',
      icon: 'restart',
      label: 'Начать заново',
      danger: true,
      onSelect: () => {
        const current = useDndCourseStore.getState();
        current.openConfirm({
          title: 'Начать заново?',
          message: 'Очистить локальный черновик конструктора?',
          consequences: [
            'Материалы, раскладка и несохранённые формы будут очищены.',
            'Сохранённые на сервере курс, уроки и модули останутся доступны.',
          ],
          confirmLabel: 'Очистить черновик',
          pendingLabel: 'Очищаем…',
          onConfirm: () => useDndCourseStore.getState().resetAll(),
        });
      },
    },
  ];

  return (
    <header className="dnd-topbar tw:z-5 tw:flex tw:min-h-[66px] tw:shrink-0 tw:flex-wrap tw:items-center tw:justify-between tw:gap-[8px_14px] tw:rounded-[16px] tw:border tw:border-solid tw:border-(--dnd-border) tw:bg-(--dnd-panel) tw:px-[16px] tw:py-[9px] tw:max-700:px-[10px] tw:[&_.dnd-btn--sm]:min-h-[38px]!">
      <div className="tw:flex tw:min-w-0 tw:items-center tw:gap-[10px]">
        <button
          type="button"
          className="dnd-icon-btn"
          aria-label="Назад"
          data-tip="Вернуться на предыдущую страницу"
          onClick={() =>
            window.history.length > 1 ? navigate(-1) : navigate('/')
          }
        >
          <Icon name="arrowLeft" size={18} />
        </button>
        <div className="tw:grid tw:min-w-0 tw:gap-[2px]">
          <h1 className="tw:m-0 tw:text-[16px]! tw:leading-snug! tw:font-bold tw:tracking-[-0.02em]! tw:text-(--dnd-heading) tw:[font-family:Unbounded,Manrope,sans-serif]! tw:max-700:text-[14px]!">
            Drag &amp; Drop курс
          </h1>
          <span
            className="tw:truncate tw:text-[13px] tw:leading-snug tw:text-(--dnd-muted)"
            title={course?.title}
          >
            {course?.title}
          </span>
        </div>
      </div>
      <div className="tw:flex tw:min-w-0 tw:flex-wrap tw:items-center tw:gap-[8px]">
        <span
          role="status"
          title={saveText}
          className={
            'tw:mr-[4px] tw:inline-flex tw:items-center tw:gap-[5px] tw:text-[13px] ' +
            (save === 'error'
              ? 'tw:text-(--dnd-error)'
              : save === 'saved'
                ? 'tw:text-(--dnd-ok)'
                : 'tw:text-(--dnd-muted)')
          }
        >
          {save === 'saving' ? (
            <Spinner size={13} />
          ) : (
            <Icon
              name={
                save === 'saved'
                  ? 'check'
                  : save === 'error'
                    ? 'alert'
                    : 'clock'
              }
              size={14}
            />
          )}
          <span className="tw:max-[1180px]:sr-only">{saveText}</span>
        </span>
        {isMobile ? (
          <button
            type="button"
            data-help="canvas-mode"
            className="dnd-btn dnd-btn--ghost dnd-btn--sm"
            aria-pressed={view === 'canvas'}
            onClick={() => setView(view === 'canvas' ? 'list' : 'canvas')}
          >
            <Icon name={view === 'canvas' ? 'list' : 'canvas'} size={15} />
            <span className="tw:max-520:sr-only">
              {view === 'canvas' ? 'Список' : 'Полотно'}
            </span>
          </button>
        ) : null}
        {hasItems ? (
          <button
            type="button"
            className="dnd-topbar-palette dnd-btn dnd-btn--ghost dnd-btn--sm"
            aria-pressed={paletteOpen}
            aria-label="Материалы курса"
            data-tip="Материалы курса"
            onClick={() => {
              if (!paletteOpen) useDndCourseStore.getState().closeInspector();
              setPaletteOpen(!paletteOpen);
            }}
          >
            <Icon name="file" size={16} />
            <span className="tw:max-700:sr-only">Материалы</span>
          </button>
        ) : null}
        {!isMobile ? (
          <>
            <button
              type="button"
              className="dnd-btn dnd-btn--ghost dnd-btn--sm"
              aria-label="Настройки курса"
              data-tip="Настройки курса"
              onClick={() => openInspector('course', 'main')}
            >
              <Icon name="settings" size={16} />
              <span className="tw:max-[1180px]:sr-only">Настройки курса</span>
            </button>
            {hasModules ? (
              <button
                type="button"
                className="dnd-btn dnd-btn--ghost dnd-btn--sm"
                aria-label="Просмотр курса"
                data-tip="Просмотр курса"
                onClick={preview}
              >
                <Icon name="eye" size={16} />
                <span className="tw:max-[1180px]:sr-only">Просмотр курса</span>
              </button>
            ) : null}
          </>
        ) : null}
        <button
          type="button"
          className="dnd-btn dnd-btn--accent dnd-btn--sm"
          aria-busy={finishing}
          disabled={!finishable || finishing}
          onClick={openFinish}
        >
          {finishing ? <Spinner size={15} /> : <Icon name="flag" size={15} />}
          {finishing ? 'Открываем курс…' : 'Завершить'}
        </button>
        {!isMobile ? (
          <button
            type="button"
            className="dnd-icon-btn dnd-icon-btn--sm"
            aria-pressed={fullscreen}
            aria-label={
              fullscreen
                ? 'Выйти из полноэкранного режима'
                : 'Развернуть конструктор на весь экран'
            }
            data-tip={fullscreen ? 'Свернуть (Esc)' : 'На весь экран'}
            onClick={toggleFullscreen}
          >
            <Icon name={fullscreen ? 'minimize' : 'maximize'} size={17} />
          </button>
        ) : null}
        <ActionMenu
          label="Дополнительные действия"
          items={menu}
          buttonClassName={
            isMobile
              ? 'dnd-icon-btn dnd-mobile-menu-trigger'
              : 'dnd-icon-btn dnd-icon-btn--sm'
          }
          align="end"
        />
      </div>
    </header>
  );
}
