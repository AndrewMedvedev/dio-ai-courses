import { useState } from 'react';
import { Link, NavLink, useNavigate } from 'react-router-dom';
import { useSessionStore } from '@/entities/session';
import type { UserNotification } from '@/entities/notification';
import { useUiLayoutStore } from '@/shared/lib/ui-layout';
import { themedScrollbarClass } from '@/shared/ui/themed-scrollbar';
import { Chevron } from '@/shared/ui/chevron';
import { ConfirmDialog } from '@/shared/ui/confirm-dialog';
import brandLogo from '@/shared/assets/brand-logo.png';
import { NotificationPreview } from './NotificationPreview';

const headerIconClass =
  'tw:relative tw:grid tw:size-[36px] tw:shrink-0 tw:place-items-center tw:rounded-full tw:border-0 tw:bg-transparent tw:p-0 tw:text-(--muted) tw:cursor-pointer tw:hover:bg-(--surface) tw:focus-visible:outline-2 tw:focus-visible:outline-offset-2 tw:focus-visible:outline-(--contrast)';

export interface HeaderProps {
  onFeedback?: () => void;
  theme: string;
  toggleTheme: () => void;
  canCreateCourse?: boolean;
  canReadCourse?: boolean;
  canReadFeedback?: boolean;
  collapsed: boolean;
  onToggleNavigation: () => void;
  onLogoClick?: () => void;
  currentCourse?: { id: string; title?: string };
  notificationsHref?: string;
  unreadNotifications?: number | null;
  notificationRevision?: number;
  demoNotifications?: readonly UserNotification[];
  onNotificationRead?: (id: string) => void;
}

function NavigationIcon({ name }: { name: string }) {
  const paths: Record<string, string> = {
    profile: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM5 22v-3a7 7 0 0 1 14 0v3',
    courses: 'M12 5C8 2 3 3 3 3v16s5-1 9 2c4-3 9-2 9-2V3s-5-1-9 2Zm0 0v16',
    documents: 'M5 3h9l5 5v13H5z M14 3v6h5 M9 13h6 M9 17h6',
    saved: 'M5 3h14v18H5Zm4 0v8l3-2 3 2V3M8 17h8',
    grid: 'M3 3h7v7H3Zm11 0h7v7h-7ZM3 14h7v7H3Zm11 0h7v7h-7Z',
    plus: 'M12 3v18M3 12h18',
    bolt: 'M13 2 3 14h8l-1 8 11-13h-8Z',
    play: 'M5 4v16M10 5l11 7-11 7Z',
    exit: 'M9 3H4v18h5M9 12h12m-5-5 5 5-5 5',
    sun: 'M12 1v3m0 16v3M1 12h3m16 0h3M4 4l2 2m12 12 2 2M4 20l2-2M18 6l2-2M17 12a5 5 0 1 1-10 0 5 5 0 0 1 10 0Z',
    moon: 'M20.9 13.35A9 9 0 1 1 10.65 3.1a7 7 0 0 0 10.25 10.25Z',
  };
  return (
    <svg
      width="22"
      height="22"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className="tw:shrink-0"
    >
      <path d={paths[name] || paths.grid} />
    </svg>
  );
}

export function Header({
  onFeedback,
  theme,
  toggleTheme,
  canCreateCourse,
  canReadCourse,
  canReadFeedback,
  collapsed,
  onToggleNavigation,
  onLogoClick,
  currentCourse,
  notificationsHref,
  unreadNotifications = null,
  notificationRevision,
  demoNotifications,
  onNotificationRead,
}: HeaderProps) {
  const navigate = useNavigate();
  const accessToken = useSessionStore((state) => state.accessToken);
  const logout = useSessionStore((state) => state.logout);
  const resetHistory = useUiLayoutStore((state) => state.resetRouteHistory);
  const [logoutOpen, setLogoutOpen] = useState(false);
  const navClass = ({ isActive }: { isActive: boolean }) =>
    `nav-link tw:relative tw:flex tw:min-h-[54px] tw:items-center tw:gap-[16px] tw:rounded-[16px] tw:px-[16px] tw:text-(--muted) tw:no-underline tw:text-[17px] tw:leading-[1.45] tw:font-semibold tw:hover:bg-(--surface) tw:focus-visible:outline-2 tw:focus-visible:outline-(--contrast) ${isActive ? 'is-active tw:bg-(--surface) tw:text-(--text) tw:before:absolute tw:before:left-0 tw:before:h-[24px] tw:before:w-[3px] tw:before:rounded-full tw:before:bg-(--contrast)' : ''}`;
  const labelClass = collapsed ? 'tw:hidden' : 'tw:max-980:hidden';
  const courseTitle = currentCourse?.title?.trim();
  const resumeLabel = courseTitle
    ? `Продолжить обучение: ${courseTitle}`
    : 'Продолжить обучение';
  return (
    <>
      <aside
        aria-label="Основная навигация"
        className={`main-navigation tw:transition-[width,padding] tw:duration-200 tw:ease-in-out tw:motion-reduce:transition-none tw:border-0 tw:border-r tw:border-solid tw:border-(--line) tw:fixed tw:inset-y-0 tw:left-0 tw:z-40 tw:flex tw:w-(--app-navigation-width) tw:flex-col tw:bg-(--navigation-bg) tw:p-[16px] tw:max-980:px-[12px] ${collapsed ? 'tw:px-[12px]' : ''}`}
      >
        <span
          aria-hidden="true"
          className="tw:pointer-events-none tw:absolute tw:top-[calc(var(--app-header-height)-1px)] tw:inset-x-0 tw:border-0 tw:border-b tw:border-solid tw:border-(--line)"
        />
        <div className="tw:flex tw:h-[36px] tw:items-center tw:mb-[26px] tw:gap-[10px]">
          <Link
            to="/"
            onClick={onLogoClick}
            data-tip="На главную"
            aria-label="Ai Course Lab — главная"
            className={`tw:flex tw:w-full tw:min-w-0 tw:items-center tw:gap-[12px] tw:text-(--heading) tw:no-underline tw:transition-[padding-left] tw:duration-200 tw:ease-in-out tw:motion-reduce:transition-none tw:max-980:pl-[11px] ${collapsed ? 'tw:pl-[11px]' : 'tw:pl-0'}`}
          >
            <img
              src={brandLogo}
              width="30"
              height="36"
              alt=""
              className="tw:block tw:h-[36px] tw:w-[30px] tw:shrink-0 tw:object-contain"
            />
            <span
              className={`${labelClass} tw:min-w-0 tw:truncate tw:text-[15px] tw:font-bold tw:[font-family:Inter,sans-serif]`}
            >
              Ai Course Lab
            </span>
          </Link>
        </div>
        <button
          type="button"
          onClick={onToggleNavigation}
          data-help="toggle-navigation"
          data-tip={
            collapsed ? 'Развернуть меню платформы' : 'Свернуть меню до значков'
          }
          aria-expanded={!collapsed}
          aria-label={collapsed ? 'Развернуть меню' : 'Свернуть меню'}
          className="tw:absolute tw:top-[21px] tw:right-[-13px] tw:z-[1] tw:grid tw:size-[26px] tw:place-items-center tw:rounded-full tw:border tw:border-solid tw:border-(--line) tw:bg-(--navigation-bg) tw:p-0 tw:leading-none tw:text-(--muted) tw:shadow-[0_2px_5px_rgba(0,0,0,0.1)] tw:cursor-pointer tw:focus-visible:outline-2 tw:focus-visible:outline-(--eyebrow) tw:max-980:hidden"
        >
          <Chevron direction={collapsed ? 'right' : 'left'} />
        </button>
        <nav
          className={`${themedScrollbarClass} tw:flex tw:min-h-0 tw:flex-1 tw:flex-col tw:gap-[8px] tw:overflow-y-auto tw:overflow-x-hidden`}
        >
          <NavLink
            to="/quick-start"
            className={navClass}
            aria-label="Быстрый старт"
            data-tip="Познакомьтесь с платформой или пройдите подсказки ещё раз."
          >
            <NavigationIcon name="bolt" />
            <span className={labelClass}>Быстрый старт</span>
          </NavLink>
          <NavLink
            to={accessToken ? '/profile' : '/login'}
            className={navClass}
            aria-label={accessToken ? 'Профиль' : 'Войти'}
            data-tip={
              accessToken
                ? 'Посмотрите данные аккаунта или смените аватар.'
                : 'Войти в аккаунт Ai Course Lab.'
            }
          >
            <NavigationIcon name="profile" />
            <span className={labelClass}>
              {accessToken ? 'Профиль' : 'Войти'}
            </span>
          </NavLink>
          {currentCourse?.id && canReadCourse && (
            <NavLink
              to={`/course/${currentCourse.id}`}
              aria-label={resumeLabel}
              data-tip="Ваш активный курс"
              className={(state) =>
                `${navClass(state)} tw:my-[8px] tw:shrink-0 tw:border tw:border-solid tw:border-(--line) tw:bg-(--surface) tw:py-[10px] tw:hover:border-(--contrast)`
              }
            >
              <span className="tw:flex tw:shrink-0 tw:text-(--eyebrow)">
                <NavigationIcon name="play" />
              </span>
              <span className={`${labelClass} tw:min-w-0`}>
                <span className="tw:block tw:text-[14px] tw:font-semibold tw:text-(--text)">
                  Продолжить обучение
                </span>
                {courseTitle && (
                  <span className="tw:mt-[3px] tw:line-clamp-2 tw:text-[13px] tw:font-normal tw:text-(--muted) tw:wrap-anywhere">
                    {courseTitle}
                  </span>
                )}
              </span>
            </NavLink>
          )}
          {canReadCourse && (
            <NavLink
              to="/courses"
              className={navClass}
              aria-label="Каталог"
              data-tip="Найдите готовый курс по теме или уровню подготовки."
            >
              <NavigationIcon name="courses" />
              <span className={labelClass}>Каталог</span>
            </NavLink>
          )}
          {canReadFeedback && (
            <NavLink
              to="/feedbacks"
              className={navClass}
              aria-label="Отзывы о платформе"
              data-tip="Отзывы пользователей о платформе."
            >
              <NavigationIcon name="saved" />
              <span className={labelClass}>Отзывы о платформе</span>
            </NavLink>
          )}
          {accessToken && (
            <NavLink
              to="/documents"
              className={navClass}
              aria-label="Мои документы"
              data-tip="Личная библиотека документов"
            >
              <NavigationIcon name="documents" />
              <span className={labelClass}>Мои документы</span>
            </NavLink>
          )}
          {accessToken && (
            <NavLink
              to="/my-courses"
              className={navClass}
              aria-label="Мои курсы"
              data-tip="Откройте свои курсы и посмотрите прогресс обучения."
            >
              <NavigationIcon name="saved" />
              <span className={labelClass}>Мои курсы</span>
            </NavLink>
          )}
          {canCreateCourse && (
            <>
              <NavLink
                to="/drag-and-drop-course"
                className={navClass}
                aria-label="Конструктор"
                data-tip="Соберите курс из своих файлов на холсте."
              >
                <NavigationIcon name="grid" />
                <span className={labelClass}>Конструктор</span>
              </NavLink>
              <NavLink
                to="/creator"
                className={navClass}
                aria-label="Создать с ИИ"
                data-tip="Расскажите ИИ, чему хотите научиться."
              >
                <NavigationIcon name="plus" />
                <span className={labelClass}>Создать с ИИ</span>
              </NavLink>
            </>
          )}
        </nav>
        {accessToken && (
          <button
            type="button"
            aria-label="Выйти"
            data-tip="Выйти из аккаунта."
            onClick={() => setLogoutOpen(true)}
            className="tw:mt-[24px] tw:flex tw:min-h-[56px] tw:items-center tw:gap-[16px] tw:border-0 tw:border-t tw:border-solid tw:border-(--line) tw:bg-transparent tw:px-[16px] tw:pt-[18px] tw:text-(--muted) tw:text-[17px] tw:[font-family:inherit] tw:cursor-pointer"
          >
            <NavigationIcon name="exit" />
            <span className={labelClass}>Выйти</span>
          </button>
        )}
      </aside>
      <header className="header tw:border-0 tw:border-b tw:border-solid tw:border-(--line) tw:sticky tw:top-0 tw:z-30 tw:flex tw:h-(--app-header-height) tw:items-center tw:justify-end tw:gap-[12px] tw:bg-(--navigation-bg) tw:px-[24px] tw:max-760:gap-[8px] tw:max-760:px-[12px]">
        <button
          type="button"
          onClick={toggleTheme}
          data-help="toggle-theme"
          title={theme === 'dark' ? 'Светлая тема' : 'Тёмная тема'}
          aria-label={
            theme === 'dark' ? 'Включить светлую тему' : 'Включить тёмную тему'
          }
          className={headerIconClass}
        >
          <NavigationIcon name={theme === 'dark' ? 'sun' : 'moon'} />
        </button>
        {notificationsHref && (
          <NotificationPreview
            key={demoNotifications ? 'demo' : 'account'}
            href={notificationsHref}
            count={unreadNotifications}
            revision={notificationRevision}
            demoItems={demoNotifications}
            onRead={onNotificationRead}
            buttonClass={headerIconClass}
          />
        )}
        <button
          type="button"
          onClick={onFeedback}
          data-help="feedback"
          className="tw:min-h-[36px] tw:rounded-full tw:border-0 tw:bg-(--contrast) tw:px-[16px] tw:text-[13px] tw:text-(--text-solid) tw:font-semibold tw:whitespace-nowrap tw:cursor-pointer tw:max-760:px-[12px] tw:focus-visible:outline-2 tw:focus-visible:outline-offset-2 tw:focus-visible:outline-(--contrast)"
        >
          Обратная связь
        </button>
      </header>
      <ConfirmDialog
        open={Boolean(accessToken) && logoutOpen}
        title="Выйти из аккаунта?"
        confirmLabel="Выйти"
        busyLabel="Выходим…"
        onCancel={() => setLogoutOpen(false)}
        onConfirm={async () => {
          await logout();
          setLogoutOpen(false);
          resetHistory('/');
          void navigate('/', { replace: true });
        }}
      />
    </>
  );
}
