import { secondaryActionClass } from '@/shared/ui/form-controls';
import { useCourseAccess } from '@/entities/session';
import { useChatDockSpace } from '@/shared/ui/ai-chat';
import { lazy, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { usePersistenceScope } from '@/entities/session';
import { useUnreadCount } from '@/entities/notification';
import { notificationExamples } from './notification-examples';
import { useLocalState, hasLocalStorageError } from '@/shared/lib/storage';
import {
  BrowserRouter,
  matchPath,
  Navigate,
  Route,
  Routes,
  useLocation,
  useNavigate,
} from 'react-router-dom';
import { Header } from '@/widgets/header';
import { TooltipLayer } from '@/shared/ui/tooltip-layer';
import { FeedbackDialog } from '@/features/send-feedback';
import { ContextualHelp } from '@/features/contextual-help';
import { Breadcrumbs } from '@/widgets/breadcrumbs';
import { Toaster, notify } from '@/shared/ui/toast';
import { PageLoadBoundary, ProtectedRoute } from '@/app/router';
import { HomePage } from '@/pages/home';
import { getErrorMessage } from '@/shared/lib/errors';
import {
  getRouteState,
  archiveCourse as archiveCourseApi,
  createLesson as createLessonApi,
  createModule as createModuleApi,
  deleteLesson as deleteLessonApi,
  deleteModule as deleteModuleApi,
  fetchCoursesPage,
  getCachedCourseBasicInfo,
  getLessonBasicInfo,
  getModuleBasicInfo,
  publishCourse as publishCourseApi,
  setCourseInviteOnly as setCourseInviteOnlyApi,
  updateCourse as updateCourseApi,
  updateLesson as updateLessonApi,
  updateLessonContentBlocks,
  updateModule as updateModuleApi,
  createEmptyCourseBlock,
  getSelectedBlock,
  getSelectedCourse,
  getSelectedLesson,
  getSelectedPractice,
  mergeCourse,
  mergeCoursePage,
  applyEntityFields,
  mergeLesson,
  mergeModule,
  moveItem,
  upsertLesson,
  upsertModule,
  forgetLessonTheory,
  type BlockNode,
  type CourseNode,
  type LearningBlock,
  type LessonNode,
  type PracticeNode,
} from '@/entities/course';
import type { CourseStatusAction } from '@/pages/course-edit';
import type { LessonChanges, UpdateLessonOptions } from '@/pages/lesson-edit';
import type { DraftEdit } from '@/features/edit-course-draft';
import {
  useRouteHistoryTracker,
  useRouteScrollRestoration,
  useUiLayoutStore,
} from '@/shared/lib/ui-layout';
import {
  COURSE_PERMISSIONS,
  FEEDBACK_PERMISSIONS,
  INVITATION_PERMISSIONS,
  ORGANIZATION_PERMISSIONS,
  usePermissionStore,
  useSessionStore,
  useAppPermissions,
} from '@/entities/session';
import { resolveTheme, useThemeStore } from '@/shared/lib/theme';
import { isUuid } from '@/shared/lib/uuid';
import {
  EditorSaveBar,
  useEditorDraftStore,
} from '@/features/edit-course-draft';
import { useGenerationJobsWatcher } from '@/features/track-generation';

const CoursesPage = lazy(() =>
  import('@/pages/catalog').then((module) => ({ default: module.CoursesPage })),
);
const DocumentsPage = lazy(() =>
  import('@/pages/documents').then((m) => ({ default: m.DocumentsPage })),
);
const MyCoursesPage = lazy(() =>
  import('@/pages/my-courses').then((module) => ({
    default: module.MyCoursesPage,
  })),
);
const QuickStartPage = lazy(() =>
  import('@/pages/quick-start').then((module) => ({
    default: module.QuickStartPage,
  })),
);
const CoursePage = lazy(() =>
  import('@/pages/course-edit').then((module) => ({
    default: module.CoursePage,
  })),
);
const InvitationAcceptPage = lazy(() =>
  import('@/pages/invitation-accept').then((module) => ({
    default: module.InvitationAcceptPage,
  })),
);
const InvitationLinkRedirect = lazy(() =>
  import('@/pages/invitation-accept').then((module) => ({
    default: module.InvitationLinkRedirect,
  })),
);
const CourseViewer = lazy(() =>
  import('@/pages/course-view').then((module) => ({
    default: module.CourseViewer,
  })),
);
const BlockPage = lazy(() =>
  import('@/pages/module-edit').then((module) => ({
    default: module.BlockPage,
  })),
);
const LessonPage = lazy(() =>
  import('@/pages/lesson-edit').then((module) => ({
    default: module.LessonPage,
  })),
);
const PracticePage = lazy(() =>
  import('@/pages/practice').then((module) => ({
    default: module.PracticePage,
  })),
);
const CreatorPage = lazy(() =>
  import('@/pages/creator').then((module) => ({ default: module.CreatorPage })),
);
const DragAndDropCoursePage = lazy(() =>
  import('@/pages/dnd-course').then((module) => ({
    default: module.DragAndDropCoursePage,
  })),
);
const DragAndDropCoursePreviewPage = lazy(() =>
  import('@/pages/dnd-course').then((module) => ({
    default: module.DragAndDropCoursePreviewPage,
  })),
);
const ProfilePage = lazy(() =>
  import('@/pages/profile').then((module) => ({ default: module.ProfilePage })),
);
const FeedbackPage = lazy(() =>
  import('@/pages/feedback').then((module) => ({
    default: module.FeedbackPage,
  })),
);
const NotificationsPage = lazy(() =>
  import('@/pages/notifications').then((module) => ({
    default: module.NotificationsPage,
  })),
);
const OrganizationsPage = lazy(() =>
  import('@/pages/organizations').then((module) => ({
    default: module.OrganizationsPage,
  })),
);
const ModelsPage = lazy(() =>
  import('@/pages/models').then((module) => ({ default: module.ModelsPage })),
);
const AuthPage = lazy(() =>
  import('@/pages/auth').then((module) => ({ default: module.AuthPage })),
);

type CompletedMap = Record<string, boolean | undefined>;
const glassIdentityMatrix = '1 0 0 0 0 0 1 0 0 0 0 0 1 0 0 0 0 0 1 0';

const errorText = (error: unknown, fallback: string): string =>
  getErrorMessage(error, fallback) ?? fallback;

function getCourseRouteTarget(pathname: string): { type: string; id: string } {
  const segments = pathname.split('/').filter(Boolean);
  if (segments[0] !== 'course') return { type: '', id: '' };

  const routeModeOffset =
    segments[2] === 'edit' ||
    segments[2] === 'metrics' ||
    segments[2] === 'assignments'
      ? 1
      : 0;
  const contentTypeIndex = 2 + routeModeOffset;
  const contentIdIndex = 3 + routeModeOffset;
  return {
    type:
      segments[contentTypeIndex] === 'lessons'
        ? 'lesson'
        : segments[contentTypeIndex] || 'course',
    id: segments[contentIdIndex] || '',
  };
}

function AppContent() {
  const scope = usePersistenceScope();
  const { workspaceRef, reservedWidth } = useChatDockSpace();
  const [feedbackOpen, setFeedbackOpen] = useState(false);
  const openFeedback = useCallback(() => setFeedbackOpen(true), []);
  const closeFeedback = useCallback(() => setFeedbackOpen(false), []);
  const navigate = useNavigate();
  const [navigationCollapsed, setNavigationCollapsed] = useLocalState(
    `navigation-collapsed:${scope}`,
    () => window.location.pathname === '/',
  );
  const [lastViewedCourse, setLastViewedCourse] = useLocalState<{
    id: string;
    title?: string;
  } | null>(`last-viewed-course:${scope}`, null);
  useEffect(() => {
    const onStorageError = () =>
      notify(
        'Не удалось сохранить данные в браузере. До закрытия страницы они доступны, но после обновления могут потеряться.',
        { tone: 'error', duration: 10_000 },
      );
    window.addEventListener('local-state-save-error', onStorageError);
    if (hasLocalStorageError()) onStorageError();
    return () =>
      window.removeEventListener('local-state-save-error', onStorageError);
  }, []);
  const location = useLocation();
  const needsCourseCatalog = location.pathname === '/courses';
  const isLanding = location.pathname === '/';
  const glassDisplacementRef = useRef<SVGFEColorMatrixElement>(null);
  useEffect(() => {
    const displacement = glassDisplacementRef.current;
    if (!isLanding || !displacement) return;

    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
    let frame = 0;
    let previousMatrix = glassIdentityMatrix;

    const update = () => {
      frame = 0;
      const scroll = reducedMotion.matches ? 0 : Math.max(0, window.scrollY);
      const travel = scroll / (scroll + 100);
      // Red and green shift the backdrop sample on the horizontal and vertical axes.
      const x = (0.24 * travel).toFixed(3);
      const y = (0.12 * travel).toFixed(3);
      const matrix = scroll
        ? `1 0 0 0 ${x} 0 1 0 0 ${y} 0 0 1 0 0 0 0 0 1 0`
        : glassIdentityMatrix;
      if (matrix !== previousMatrix) {
        displacement.setAttribute('values', matrix);
        previousMatrix = matrix;
      }
    };

    const scheduleUpdate = () => {
      if (!frame) {
        frame = window.requestAnimationFrame(update);
      }
    };

    update();
    window.addEventListener('scroll', scheduleUpdate, { passive: true });
    reducedMotion.addEventListener('change', scheduleUpdate);
    return () => {
      window.cancelAnimationFrame(frame);
      window.removeEventListener('scroll', scheduleUpdate);
      reducedMotion.removeEventListener('change', scheduleUpdate);
      displacement.setAttribute('values', glassIdentityMatrix);
    };
  }, [isLanding]);
  const isDndEditor =
    matchPath('/drag-and-drop-course', location.pathname) !== null;
  const hasStrongerGrid =
    matchPath('/profile', location.pathname) !== null ||
    matchPath('/drag-and-drop-course/*', location.pathname) !== null;
  const gridLineClass = `tw:[--grid-line-alpha-y:calc(var(--grid-line-base-alpha-y)_*_var(--grid-line-strength)_*_var(--grid-line-context-strength,1))] tw:[--grid-line-alpha-x:calc(var(--grid-line-base-alpha-x)_*_var(--grid-line-strength)_*_var(--grid-line-context-strength,1))] ${hasStrongerGrid ? 'tw:[--grid-line-context-strength:2]' : ''}`;
  useEffect(() => {
    if (isLanding) setNavigationCollapsed(true);
  }, [isLanding, setNavigationCollapsed]);
  const setPermissionsFromIdentity = usePermissionStore(
    (state) => state.setPermissionsFromIdentity,
  );
  const resetPermissions = usePermissionStore(
    (state) => state.resetPermissions,
  );
  const {
    accessToken,
    arePermissionsLoaded,
    canCreateCourse,
    canReadFeedback,
    canOpenCourse,
    canBrowseCourses,
    canViewCourseInfo,
    canUpdateCourse: globalUpdate,
    canDeleteCourse: globalDelete,
    canCreateOrganization,
    canReadOrganization,
    canReadOwnOrganization,
    canUpdateOrganization,
    canDeleteOrganization,
    canInviteToOrganization,
    canCreateModel,
    canDeleteModel,
  } = useAppPermissions();
  const demoNotifications =
    import.meta.env.DEV &&
    new URLSearchParams(location.search).get('notifications-demo') === '1';
  const [demoReadIds, setDemoReadIds] = useState<string[]>([]);
  const [notificationRevision, setNotificationRevision] = useState(0);
  const [notificationPreviewRevision, setNotificationPreviewRevision] =
    useState(0);
  const onNotificationEvent = useCallback(() => {
    setNotificationRevision((value) => value + 1);
    setNotificationPreviewRevision((value) => value + 1);
  }, []);
  const unreadNotifications = useUnreadCount(
    Boolean(accessToken) && !demoNotifications,
    notificationRevision,
    scope,
    onNotificationEvent,
  );
  const refreshUnreadNotifications = useCallback(() => {
    setNotificationRevision((value) => value + 1);
  }, []);
  const demoItems = demoNotifications
    ? notificationExamples.map((item) =>
        demoReadIds.includes(item.id) ? { ...item, read: true } : item,
      )
    : undefined;
  function notificationRead(id: string) {
    if (demoNotifications) {
      setDemoReadIds((ids) => [...ids, id]);
    } else {
      refreshUnreadNotifications();
    }
  }
  const notificationsPage = (
    <NotificationsPage
      key={demoNotifications ? 'demo' : 'account'}
      demoItems={demoItems}
      previewRevision={notificationPreviewRevision}
      onRead={notificationRead}
      onRefresh={refreshUnreadNotifications}
    />
  );
  const loadIdentity = useSessionStore((state) => state.loadIdentity);
  const loadCurrentUser = useSessionStore((state) => state.loadCurrentUser);
  const theme = useThemeStore((state) => state.theme);
  const themeHasHydrated = useThemeStore((state) => state.hasHydrated);
  const toggleTheme = useThemeStore((state) => state.toggleTheme);
  const coursesPage = useUiLayoutStore((state) => state.coursesPage);
  const setCoursesPage = useUiLayoutStore((state) => state.setCoursesPage);
  const [initialRouteState] = useState(() =>
    getRouteState(window.location.pathname),
  );

  const resolvedTheme = resolveTheme(theme);
  const appliedTheme = themeHasHydrated
    ? resolvedTheme
    : document.documentElement.dataset.theme || resolvedTheme;
  const [serverCourses, setEditableCourses] = useState<CourseNode[]>([]);
  const edits = useEditorDraftStore((state) => state.edits);
  const editableCourses = useMemo(
    () =>
      serverCourses.map((course) =>
        Object.values(edits)
          .filter(
            (edit) =>
              edit.courseId === course.id && edit.key.startsWith(`${scope}:`),
          )
          .reduce(
            (current, edit) =>
              applyEntityFields(
                current,
                edit.kind,
                edit.entityId,
                edit.changes,
              ),
            course,
          ),
      ),
    [serverCourses, edits, scope],
  );
  const [coursesLoading, setCoursesLoading] = useState(false);
  const [coursesError, setCoursesError] = useState('');
  const [coursesPageSize] = useState(6);
  const [coursesTotalPages, setCoursesTotalPages] = useState(1);
  const [coursesTotal, setCoursesTotal] = useState(0);
  const coursesPageRequestRef = useRef(0);
  const courseRequestRef = useRef(0);
  const loadedCourseDetailsRef = useRef(new Set<string>());
  const moduleRequestRef = useRef(0);
  const loadedModuleDetailsRef = useRef(new Set<string>());
  const lessonRequestRef = useRef(0);
  const loadedLessonDetailsRef = useRef(new Set<string>());
  const [isCourseEditMode, setIsCourseEditMode] = useState(false);
  const [storedSelectedCourseId, setSelectedCourseId] = useState<
    string | null | undefined
  >(initialRouteState.courseId);
  // The editor must follow the URL in this render, before selection effects run.
  const selectedCourseId = location.pathname.startsWith('/course/')
    ? getRouteState(location.pathname).courseId
    : storedSelectedCourseId;
  const editingRemote =
    !!selectedCourseId &&
    isUuid(selectedCourseId) &&
    location.pathname.startsWith('/course/' + selectedCourseId + '/edit');
  const access = useCourseAccess(
    editingRemote && accessToken && arePermissionsLoaded
      ? selectedCourseId
      : null,
  );
  const canUpdateCourse = editingRemote ? access.canEdit : globalUpdate;
  const canDeleteCourse = editingRemote ? access.canDelete : globalDelete;
  const [selectedBlockId, setSelectedBlockId] = useState<
    string | null | undefined
  >(initialRouteState.blockId);
  const [selectedLessonId, setSelectedLessonId] = useState<
    string | null | undefined
  >(initialRouteState.lessonId);
  const [selectedPracticeId, setSelectedPracticeId] = useState<
    string | null | undefined
  >(initialRouteState.practiceId);
  const [completedLessons] = useState<CompletedMap>({});
  const [completedPractices, setCompletedPractices] = useState<CompletedMap>(
    {},
  );

  useRouteHistoryTracker();
  useRouteScrollRestoration();

  useEffect(() => {
    document.documentElement.dataset.theme = appliedTheme;
  }, [appliedTheme]);

  const [identityError, setIdentityError] = useState(false);
  const [retrying, setRetrying] = useState(false);
  const [retryIdentity, setRetryIdentity] = useState(0);
  useEffect(() => {
    if (!accessToken) {
      setRetrying(false);
      setIdentityError(false);
      resetPermissions();
      return;
    }

    let active = true;
    void loadIdentity().then((identity) => {
      if (!active) return;
      setRetrying(false);
      setIdentityError(!identity);
      setPermissionsFromIdentity(identity);
    });
    void loadCurrentUser();
    return () => {
      active = false;
    };
  }, [
    retryIdentity,
    accessToken,
    loadIdentity,
    loadCurrentUser,
    resetPermissions,
    setPermissionsFromIdentity,
  ]);

  useEffect(() => {
    if (!canBrowseCourses) {
      setEditableCourses([]);
      setCoursesError('');
      return undefined;
    }
    if (!needsCourseCatalog) return undefined;

    const requestId = coursesPageRequestRef.current + 1;
    coursesPageRequestRef.current = requestId;
    const controller = new AbortController();
    setCoursesLoading(true);
    setCoursesError('');

    fetchCoursesPage(
      { page: coursesPage, size: coursesPageSize },
      { signal: controller.signal },
    )
      .then((response) => {
        if (coursesPageRequestRef.current !== requestId) return;
        setEditableCourses((prev) => mergeCoursePage(prev, response.items));
        setCoursesTotalPages(response.total_pages || 1);
        setCoursesTotal(response.total || response.items.length);
        setSelectedCourseId((current) => current || response.items[0]?.id);
      })
      .catch((error) => {
        if (
          controller.signal.aborted ||
          coursesPageRequestRef.current !== requestId
        ) {
          return;
        }
        setCoursesError(errorText(error, 'Не удалось загрузить курсы.'));
        setEditableCourses([]);
        setCoursesTotalPages(1);
        setCoursesTotal(0);
      })
      .finally(() => {
        if (coursesPageRequestRef.current === requestId) {
          setCoursesLoading(false);
        }
      });

    return () => controller.abort();
  }, [canBrowseCourses, coursesPage, coursesPageSize, needsCourseCatalog]);

  useEffect(() => {
    if (!location.pathname.startsWith('/course')) {
      return;
    }

    const routeState = getRouteState(location.pathname, editableCourses);
    setSelectedCourseId(routeState.courseId);
    setSelectedBlockId(routeState.blockId);
    setSelectedLessonId(routeState.lessonId);
    setSelectedPracticeId(routeState.practiceId);
  }, [editableCourses, location.pathname]);

  useEffect(() => {
    const courseFromState = editableCourses.find(
      (course) => course.id === selectedCourseId,
    );
    const hasLoadedBlocks = Boolean(courseFromState?.blocks?.length);

    if (
      !canViewCourseInfo ||
      !canUpdateCourse ||
      !/^\/course\/[^/]+\/edit(?:\/|$)/.test(location.pathname) ||
      !selectedCourseId ||
      hasLoadedBlocks ||
      (courseFromState && loadedCourseDetailsRef.current.has(selectedCourseId))
    ) {
      return;
    }

    loadedCourseDetailsRef.current.add(selectedCourseId);
    const requestId = courseRequestRef.current + 1;
    courseRequestRef.current = requestId;
    setCoursesLoading(true);
    setCoursesError('');

    getCachedCourseBasicInfo(selectedCourseId, true)
      .then((nextCourse) => {
        // Keep successfully loaded entities even if another course request
        // became active. Otherwise the loaded marker hides a missing course.
        setEditableCourses((prev) => mergeCourse(prev, nextCourse));
      })
      .catch((error) => {
        loadedCourseDetailsRef.current.delete(selectedCourseId);
        if (courseRequestRef.current === requestId) {
          setCoursesError(errorText(error, 'Не удалось загрузить курс.'));
        }
      })
      .finally(() => {
        if (courseRequestRef.current === requestId) {
          setCoursesLoading(false);
        }
      });
  }, [
    canViewCourseInfo,
    canUpdateCourse,
    editableCourses,
    selectedCourseId,
    location.pathname,
  ]);

  const selectedCourse = getSelectedCourse(editableCourses, selectedCourseId);
  const isEditorCourseLoading =
    canUpdateCourse &&
    canViewCourseInfo &&
    /^\/course\/[^/]+\/edit(?:\/|$)/.test(location.pathname) &&
    !selectedCourse.id;
  useEffect(() => {
    if (
      !selectedCourse.id ||
      !location.pathname.startsWith(`/course/${selectedCourse.id}`)
    )
      return;
    setLastViewedCourse((previous) =>
      previous?.id === selectedCourse.id &&
      previous.title === selectedCourse.title
        ? previous
        : { id: selectedCourse.id, title: selectedCourse.title },
    );
  }, [
    location.pathname,
    selectedCourse.id,
    selectedCourse.title,
    setLastViewedCourse,
  ]);
  const selectedBlock = getSelectedBlock(selectedCourse, selectedBlockId);
  const selectedLesson = getSelectedLesson(selectedBlock, selectedLessonId);
  const selectedPractice = getSelectedPractice(
    selectedBlock,
    selectedPracticeId,
  );

  useEffect(() => {
    if (
      !canViewCourseInfo ||
      !selectedCourse.id ||
      !location.pathname.startsWith(`/course/${selectedCourse.id}/edit`)
    ) {
      return;
    }

    const target = getCourseRouteTarget(location.pathname);

    if (target.type === 'block' && target.id) {
      const block = selectedCourse.blocks.find((item) => item.id === target.id);
      const shouldLoadBlock =
        block &&
        isUuid(block.id) &&
        !block.lessons?.length &&
        !loadedModuleDetailsRef.current.has(block.id);

      if (!shouldLoadBlock) return;

      loadedModuleDetailsRef.current.add(block.id);
      const requestId = moduleRequestRef.current + 1;
      moduleRequestRef.current = requestId;
      setCoursesError('');

      getModuleBasicInfo(block.id)
        .then((loadedBlock) => {
          if (moduleRequestRef.current !== requestId) return;
          setEditableCourses((prev) =>
            prev.map((course) =>
              course.id === selectedCourse.id
                ? mergeModule(course, loadedBlock)
                : course,
            ),
          );
          setSelectedBlockId(loadedBlock.id);
          setSelectedLessonId(loadedBlock.lessons?.[0]?.id ?? null);
          setSelectedPracticeId(loadedBlock.practice?.[0]?.id ?? null);
        })
        .catch((error) => {
          if (moduleRequestRef.current === requestId) {
            setCoursesError(
              errorText(error, 'Не удалось загрузить уроки модуля.'),
            );
          }
        });
    }

    if (target.type === 'lesson' && target.id) {
      const blockWithLesson = selectedCourse.blocks.find((block) =>
        (block.lessons || []).some((lesson) => lesson.id === target.id),
      );

      if (blockWithLesson) {
        if (selectedBlockId !== blockWithLesson.id) {
          setSelectedBlockId(blockWithLesson.id);
        }
        if (selectedLessonId !== target.id) {
          setSelectedLessonId(target.id);
        }
        return;
      }

      const modulesToLoad = selectedCourse.blocks.filter(
        (block) =>
          isUuid(block.id) &&
          !block.lessons?.length &&
          !loadedModuleDetailsRef.current.has(block.id),
      );

      if (modulesToLoad.length === 0) return;

      modulesToLoad.forEach((block) =>
        loadedModuleDetailsRef.current.add(block.id),
      );
      const requestId = moduleRequestRef.current + 1;
      moduleRequestRef.current = requestId;
      setCoursesError('');

      Promise.all(modulesToLoad.map((block) => getModuleBasicInfo(block.id)))
        .then((loadedBlocks) => {
          if (moduleRequestRef.current !== requestId) return;
          setEditableCourses((prev) =>
            prev.map((course) => {
              if (course.id !== selectedCourse.id) return course;
              return loadedBlocks.reduce(
                (nextCourse, loadedBlock) =>
                  mergeModule(nextCourse, loadedBlock),
                course,
              );
            }),
          );

          const parentBlock = loadedBlocks.find((block) =>
            (block.lessons || []).some((lesson) => lesson.id === target.id),
          );
          if (parentBlock) {
            setSelectedBlockId(parentBlock.id);
            setSelectedLessonId(target.id);
            setSelectedPracticeId(parentBlock.practice?.[0]?.id ?? null);
          }
        })
        .catch((error) => {
          if (moduleRequestRef.current === requestId) {
            setCoursesError(
              errorText(error, 'Не удалось загрузить уроки модулей.'),
            );
          }
        });
    }
  }, [
    canViewCourseInfo,
    location.pathname,
    selectedBlockId,
    selectedCourse,
    selectedLessonId,
  ]);

  // В редакторе дерево курса слева показывает уроки всех модулей, как в обучении:
  // догружаем уроки модулей, которые ещё не открывали. Уже загруженные модули
  // (и правки в них) не трогаем.
  useEffect(() => {
    if (
      !canViewCourseInfo ||
      !selectedCourse.id ||
      !location.pathname.startsWith(`/course/${selectedCourse.id}/edit`)
    ) {
      return;
    }

    const modulesToLoad = selectedCourse.blocks.filter(
      (block) =>
        isUuid(block.id) &&
        !block.lessons?.length &&
        !loadedModuleDetailsRef.current.has(block.id),
    );
    if (modulesToLoad.length === 0) return;

    modulesToLoad.forEach((block) =>
      loadedModuleDetailsRef.current.add(block.id),
    );
    const courseId = selectedCourse.id;

    void Promise.allSettled(
      modulesToLoad.map((block) => getModuleBasicInfo(block.id)),
    ).then((results) => {
      const loadedBlocks = results
        .filter(
          (result): result is PromiseFulfilledResult<LearningBlock> =>
            result.status === 'fulfilled' && Boolean(result.value),
        )
        .map((result) => result.value);
      if (!loadedBlocks.length) return;
      setEditableCourses((prev) =>
        prev.map((course) =>
          course.id !== courseId
            ? course
            : {
                ...course,
                blocks: course.blocks.map((block) => {
                  const loaded = loadedBlocks.find(
                    (item) => item.id === block.id,
                  );
                  if (!loaded || block.lessons?.length) return block;
                  return {
                    ...block,
                    lessons: loaded.lessons || [],
                    practice: block.practice?.length
                      ? block.practice
                      : loaded.practice || [],
                  };
                }),
              },
        ),
      );
    });
  }, [canViewCourseInfo, location.pathname, selectedCourse]);

  useEffect(() => {
    if (
      !canViewCourseInfo ||
      !selectedCourse.id ||
      !selectedLessonId ||
      !location.pathname.startsWith(`/course/${selectedCourse.id}/edit`)
    ) {
      return;
    }

    const lesson = selectedCourse.blocks
      .flatMap((block) => block.lessons || [])
      .find((item) => item.id === selectedLessonId);
    const shouldLoadLesson =
      lesson &&
      isUuid(lesson.id) &&
      !loadedLessonDetailsRef.current.has(lesson.id) &&
      !lesson.contentBlocks?.length &&
      !lesson.content_blocks?.length &&
      !lesson.markdown &&
      !lesson.content;

    if (!shouldLoadLesson) return;

    loadedLessonDetailsRef.current.add(lesson.id);
    const requestId = lessonRequestRef.current + 1;
    lessonRequestRef.current = requestId;
    setCoursesError('');

    getLessonBasicInfo(lesson.id)
      .then((loadedLesson) => {
        if (lessonRequestRef.current !== requestId || !loadedLesson) return;
        setEditableCourses((prev) =>
          prev.map((course) =>
            course.id === selectedCourse.id
              ? mergeLesson(course, loadedLesson)
              : course,
          ),
        );
      })
      .catch((error) => {
        if (lessonRequestRef.current === requestId) {
          setCoursesError(errorText(error, 'Не удалось загрузить урок.'));
        }
      });
  }, [canViewCourseInfo, location.pathname, selectedCourse, selectedLessonId]);

  useEffect(() => {
    if (location.pathname.includes('/edit') && canUpdateCourse) {
      setIsCourseEditMode(true);
    }
    if (!location.pathname.includes('/edit') && isCourseEditMode) {
      setIsCourseEditMode(false);
    }
  }, [canUpdateCourse, isCourseEditMode, location.pathname]);

  useEffect(() => {
    if (!canUpdateCourse && isCourseEditMode) {
      setIsCourseEditMode(false);
    }
  }, [canUpdateCourse, isCourseEditMode]);
  const openCourses = () => {
    void navigate('/courses');
  };

  const changeCoursesPage = (page: number) => {
    const nextPage = Math.min(Math.max(1, page), coursesTotalPages || 1);
    setCoursesPage(nextPage);
  };

  const openCreator = () => {
    if (!canCreateCourse) {
      return;
    }

    void navigate('/creator');
  };

  const openCourse = (courseId: string | null | undefined) => {
    if (!canBrowseCourses || !courseId) return;
    // The viewer resolves the public, pinned or editable version using the course ID.
    void navigate('/course/' + encodeURIComponent(courseId));
  };

  const updateCourseStatus = async (
    courseId: string,
    action: CourseStatusAction,
  ) => {
    if (!courseId) {
      return null;
    }
    if (action !== 'archive' && !canUpdateCourse) {
      return null;
    }
    if (action === 'archive' && !canDeleteCourse) {
      return null;
    }

    const statusAction = {
      publish: publishCourseApi,
      invite_only: setCourseInviteOnlyApi,
      archive: archiveCourseApi,
    }[action];

    if (!statusAction) {
      return null;
    }

    try {
      const result = await statusAction(courseId);
      const nextStatus =
        result?.status ||
        (action === 'publish'
          ? 'published'
          : action === 'invite_only'
            ? 'invite_only'
            : 'archived');
      setEditableCourses((prev) =>
        prev.map((course) =>
          course.id === courseId
            ? action === 'invite_only'
              ? { ...course, enrollmentMode: 'invite_only' }
              : { ...course, status: nextStatus }
            : course,
        ),
      );
      return nextStatus;
    } catch (error) {
      setCoursesError(errorText(error, 'Не удалось изменить статус курса.'));
      throw error;
    }
  };

  const deleteCourse = async (courseId: string) => {
    if (!canDeleteCourse) {
      return;
    }

    await updateCourseStatus(courseId, 'archive');

    if (selectedCourse?.id === courseId) {
      setIsCourseEditMode(false);
      void navigate('/courses', { replace: true });
    }
  };

  const loadBlockDetails = async (
    blockId: string | null | undefined,
  ): Promise<BlockNode | null> => {
    if (!canOpenCourse || !blockId || !selectedCourse.id) return null;
    const requestId = moduleRequestRef.current + 1;
    moduleRequestRef.current = requestId;
    setCoursesError('');

    const fallbackBlock = selectedCourse.blocks.find(
      (block) => block.id === blockId,
    ) || {
      id: blockId,
      title: 'Модуль не выбран',
      lessons: [],
      practice: [],
    };
    setSelectedBlockId(blockId);

    try {
      const loadedBlock = isUuid(blockId)
        ? await getModuleBasicInfo(blockId)
        : fallbackBlock;
      if (moduleRequestRef.current !== requestId) return null;
      const nextBlock = loadedBlock || fallbackBlock;
      setEditableCourses((prev) =>
        prev.map((course) =>
          course.id === selectedCourse.id
            ? mergeModule(course, nextBlock)
            : course,
        ),
      );
      setSelectedBlockId(nextBlock.id || blockId);
      setSelectedLessonId(nextBlock.lessons?.[0]?.id ?? null);
      setSelectedPracticeId(nextBlock.practice?.[0]?.id ?? null);
      return nextBlock;
    } catch (error) {
      if (moduleRequestRef.current === requestId) {
        setCoursesError(errorText(error, 'Не удалось загрузить модуль.'));
      }
      return null;
    }
  };

  const openBlockInEditMode = async (blockId: string) => {
    if (!canUpdateCourse) {
      return;
    }

    const nextBlock = await loadBlockDetails(blockId);
    if (!nextBlock) return;
    void navigate(
      `/course/${selectedCourse.id}/edit/block/${nextBlock.id || blockId}`,
    );
  };

  const openBlockPageInEditMode = async (blockId: string) => {
    await openBlockInEditMode(blockId);
  };

  const loadLessonDetails = async (
    lessonId: string,
  ): Promise<LessonNode | null> => {
    if (!canOpenCourse || !lessonId || !selectedCourse.id) return null;
    const requestId = lessonRequestRef.current + 1;
    lessonRequestRef.current = requestId;
    setCoursesError('');

    const nextBlock = selectedCourse.blocks.find((block) =>
      (block.lessons || []).some((lesson) => lesson.id === lessonId),
    );
    if (nextBlock) {
      setSelectedBlockId(nextBlock.id);
      setSelectedPracticeId(nextBlock.practice?.[0]?.id ?? null);
    }
    setSelectedLessonId(lessonId);

    try {
      const loadedLesson = isUuid(lessonId)
        ? await getLessonBasicInfo(lessonId)
        : nextBlock?.lessons.find((lesson) => lesson.id === lessonId);
      if (lessonRequestRef.current !== requestId || !loadedLesson) return null;
      setEditableCourses((prev) =>
        prev.map((course) =>
          course.id === selectedCourse.id
            ? mergeLesson(course, loadedLesson)
            : course,
        ),
      );
      return loadedLesson;
    } catch (error) {
      if (lessonRequestRef.current === requestId) {
        setCoursesError(errorText(error, 'Не удалось загрузить урок.'));
      }
      return null;
    }
  };

  const openLessonInEditMode = async (lessonId: string) => {
    if (!canUpdateCourse) {
      return;
    }

    const loadedLesson = await loadLessonDetails(lessonId);
    if (!loadedLesson) return;
    void navigate(`/course/${selectedCourse.id}/edit/lesson/${lessonId}`);
  };

  const openPracticeInEditMode = (practiceId: string) => {
    if (!canUpdateCourse) {
      return;
    }

    const nextBlock = selectedCourse.blocks.find((block) =>
      (block.practice || []).some((practice) => practice.id === practiceId),
    );
    if (nextBlock) {
      setSelectedBlockId(nextBlock.id);
      setSelectedLessonId(nextBlock.lessons[0]?.id ?? null);
    }
    setSelectedPracticeId(practiceId);
    void navigate(`/course/${selectedCourse.id}/edit/practice/${practiceId}`);
  };

  const openCourseInEditMode = (courseId: string = selectedCourse.id) => {
    if (!canUpdateCourse || !courseId) {
      return;
    }

    setIsCourseEditMode(true);
    void navigate(`/course/${courseId}/edit`);
  };

  const togglePracticeComplete = (practiceId: string) => {
    setCompletedPractices((prev) => ({
      ...prev,
      [practiceId]: !prev[practiceId],
    }));
  };

  const updateCourse = (changes: Partial<CourseNode>) => {
    if (!canUpdateCourse) {
      return;
    }

    setEditableCourses((prev) =>
      prev.map((course) =>
        course.id === selectedCourse.id ? { ...course, ...changes } : course,
      ),
    );

    if (isUuid(selectedCourse.id)) {
      updateCourseApi(selectedCourse.id, changes)
        .then((savedCourse) => {
          if (savedCourse) {
            setEditableCourses((prev) => mergeCourse(prev, savedCourse));
          }
        })
        .catch((error) => {
          setCoursesError(errorText(error, 'Не удалось сохранить курс.'));
        });
    }
  };

  const updateCourseBlock = (blockId: string, changes: Partial<BlockNode>) => {
    if (!canUpdateCourse) {
      return;
    }

    setEditableCourses((prev) =>
      prev.map((course) =>
        course.id === selectedCourse.id
          ? {
              ...course,
              blocks: course.blocks.map((block) =>
                block.id === blockId ? { ...block, ...changes } : block,
              ),
            }
          : course,
      ),
    );

    // Правки существующего модуля копятся локально и уходят на backend только
    // после подтверждения в окне «Сохранить изменения» (EditorSaveBar).
    if (isUuid(selectedCourse.id) && isUuid(blockId)) {
      const block = selectedCourse.blocks.find((item) => item.id === blockId);
      useEditorDraftStore.getState().recordEdit({
        kind: 'module',
        courseId: selectedCourse.id,
        entityId: blockId,
        label: changes.title || block?.title || '',
        entity: block,
        changes,
      });
    }
  };

  const insertCourseBlock = async (index: number) => {
    if (!canUpdateCourse) {
      return null;
    }

    const insertLocalBlock = (newBlock: BlockNode) => {
      setEditableCourses((prev) =>
        prev.map((course) => {
          if (course.id !== selectedCourse.id) {
            return course;
          }

          const safeIndex = Math.min(Math.max(index, 0), course.blocks.length);
          const blocks = [
            ...course.blocks.slice(0, safeIndex),
            newBlock,
            ...course.blocks.slice(safeIndex),
          ].map((block, blockIndex) => ({ ...block, order: blockIndex + 1 }));

          return {
            ...course,
            blocks,
          };
        }),
      );
    };

    if (!isUuid(selectedCourse.id)) {
      const { id: blockId, block: newBlock } = createEmptyCourseBlock(
        selectedCourse.id,
      );
      insertLocalBlock(newBlock);
      return blockId;
    }

    const safeIndex = Math.min(
      Math.max(index, 0),
      selectedCourse.blocks?.length || 0,
    );
    const moduleOrder = safeIndex + 1;
    try {
      const savedModule = await createModuleApi(selectedCourse.id, {
        title: 'Новый блок',
        description: '',
        order: moduleOrder,
        learningObjectives: [],
      });

      if (!savedModule?.id || !isUuid(savedModule.id)) {
        throw new Error('Backend не вернул корректный id модуля.');
      }

      const newBlock = {
        ...savedModule,
        title: savedModule.title || 'Новый блок',
        description: savedModule.description || '',
        order: savedModule.order ?? moduleOrder,
        duration: savedModule.duration || 'Модуль курса',
        lessons: [],
        practice: savedModule.practice || [],
      };

      insertLocalBlock(newBlock);

      const reorderedBlocks = [
        ...(selectedCourse.blocks || []).slice(0, safeIndex),
        newBlock,
        ...(selectedCourse.blocks || []).slice(safeIndex),
      ];
      Promise.all(
        reorderedBlocks
          .map((block, blockIndex) => ({ ...block, order: blockIndex + 1 }))
          .filter((block) => isUuid(block.id))
          .map((block) =>
            updateModuleApi(selectedCourse.id, block.id, {
              order: block.order,
            }),
          ),
      ).catch((error) => {
        setCoursesError(
          errorText(error, 'Модуль создан, но порядок не удалось сохранить.'),
        );
      });

      return savedModule.id;
    } catch (error) {
      setCoursesError(
        errorText(error, 'Не удалось создать модуль на backend.'),
      );
      return null;
    }
  };

  const addLessonToBlock = async (blockId: string) => {
    if (!canUpdateCourse || !selectedCourse.id || !blockId) {
      return null;
    }

    const targetBlock = selectedCourse.blocks.find(
      (block) => block.id === blockId,
    );
    if (!targetBlock) {
      return null;
    }

    const lessonOrder = (targetBlock.lessons?.length || 0) + 1;
    const defaultMarkdown = 'Новый текстовый блок.';
    const defaultContentBlocks = [
      {
        content_type: 'text',
        ai_generated: false,
        md_content: defaultMarkdown,
      },
    ];

    if (!isUuid(selectedCourse.id) || !isUuid(blockId)) {
      const lessonId = `${blockId}-lesson-${Date.now().toString(36)}`;
      const newLesson = {
        id: lessonId,
        title: `Урок ${lessonOrder}`,
        duration: '20 минут',
        summary: '',
        description: '',
        content: defaultMarkdown,
        markdown: defaultMarkdown,
        contentBlocks: defaultContentBlocks,
        content_blocks: defaultContentBlocks,
        order: lessonOrder,
      };
      setEditableCourses((prev) =>
        prev.map((course) =>
          course.id === selectedCourse.id
            ? {
                ...course,
                blocks: course.blocks.map((block) =>
                  block.id === blockId
                    ? {
                        ...block,
                        lessons: [...(block.lessons || []), newLesson],
                      }
                    : block,
                ),
              }
            : course,
        ),
      );
      return lessonId;
    }

    try {
      const savedLesson = await createLessonApi({
        moduleId: blockId,
        title: `Урок ${lessonOrder}`,
        description: '',
        order: lessonOrder,
        learningObjectives: [],
        estimatedTimeMinutes: 20,
      });

      const lessonWithContent = savedLesson?.id
        ? await updateLessonContentBlocks(savedLesson.id, defaultContentBlocks)
        : savedLesson;
      const newLesson = {
        ...(lessonWithContent || savedLesson),
        title:
          (lessonWithContent || savedLesson)?.title || `Урок ${lessonOrder}`,
        duration: (lessonWithContent || savedLesson)?.duration || '20 мин.',
        summary: (lessonWithContent || savedLesson)?.summary || '',
        description: (lessonWithContent || savedLesson)?.description || '',
        content: (lessonWithContent || savedLesson)?.content || defaultMarkdown,
        markdown:
          (lessonWithContent || savedLesson)?.markdown || defaultMarkdown,
        contentBlocks:
          (lessonWithContent || savedLesson)?.contentBlocks ||
          defaultContentBlocks,
        content_blocks:
          (lessonWithContent || savedLesson)?.content_blocks ||
          defaultContentBlocks,
        order: (lessonWithContent || savedLesson)?.order ?? lessonOrder,
      };

      setEditableCourses((prev) =>
        prev.map((course) =>
          course.id === selectedCourse.id
            ? {
                ...course,
                blocks: course.blocks.map((block) =>
                  block.id === blockId
                    ? {
                        ...block,
                        lessons: [...(block.lessons || []), newLesson],
                      }
                    : block,
                ),
              }
            : course,
        ),
      );

      return newLesson.id;
    } catch (error) {
      setCoursesError(errorText(error, 'Не удалось создать урок.'));
      return null;
    }
  };

  // options.originalContentBlocks — содержимое урока до правок (теория грузится
  // отдельно и в состоянии курса её может не быть), нужно для показа изменений.
  const updateLesson = (
    lessonId: string,
    changes: LessonChanges,
    options: UpdateLessonOptions = {},
  ) => {
    if (!canUpdateCourse) {
      return;
    }

    setEditableCourses((prev) =>
      prev.map((course) =>
        course.id === selectedCourse.id
          ? {
              ...course,
              blocks: course.blocks.map((block) => ({
                ...block,
                lessons: block.lessons.map((lesson) =>
                  lesson.id === lessonId ? { ...lesson, ...changes } : lesson,
                ),
              })),
            }
          : course,
      ),
    );

    // Как и для модулей: сохраняем на backend только после подтверждения.
    if (isUuid(selectedCourse.id) && isUuid(lessonId)) {
      const changeFields: Record<string, unknown> & { title?: string } = {
        ...changes,
      };
      const lesson = selectedCourse.blocks
        .flatMap((block) => block.lessons || [])
        .find((item) => item.id === lessonId);
      useEditorDraftStore.getState().recordEdit({
        kind: 'lesson',
        courseId: selectedCourse.id,
        entityId: lessonId,
        label: changeFields.title || lesson?.title || '',
        entity:
          lesson && Array.isArray(options.originalContentBlocks)
            ? { ...lesson, contentBlocks: options.originalContentBlocks }
            : lesson,
        changes: changeFields,
      });
    }
  };

  const savePendingEdits = async (edits: DraftEdit[]) => {
    const drafts = useEditorDraftStore.getState();
    let hasFailures = false;

    for (const edit of edits) {
      try {
        if (edit.kind === 'module') {
          const savedModule = await updateModuleApi(
            edit.courseId,
            edit.entityId,
            edit.changes,
          );
          if (savedModule) {
            setEditableCourses((prev) =>
              prev.map((course) =>
                course.id === edit.courseId
                  ? mergeModule(course, savedModule)
                  : course,
              ),
            );
          }
        } else {
          const {
            contentBlocks,
            content_blocks: contentBlocksSnake,
            markdown,
            content,
            ...meta
          } = edit.changes;
          const blocks = contentBlocks ?? contentBlocksSnake;
          if (Object.keys(meta).length) {
            const savedLesson = await updateLessonApi(
              edit.courseId,
              edit.entityId,
              meta,
            );
            if (savedLesson) {
              const {
                contentBlocks: _ignored,
                content_blocks: _ignoredSnake,
                ...savedMeta
              } = savedLesson;
              setEditableCourses((prev) =>
                prev.map((course) =>
                  course.id === edit.courseId
                    ? mergeLesson(course, savedMeta)
                    : course,
                ),
              );
            }
          }
          if (blocks !== undefined) {
            await updateLessonApi(edit.courseId, edit.entityId, {
              contentBlocks: blocks,
            });
            forgetLessonTheory(edit.entityId);
          }
        }
        setEditableCourses((previous) =>
          previous.map((course) =>
            course.id === edit.courseId
              ? applyEntityFields(
                  course,
                  edit.kind,
                  edit.entityId,
                  edit.changes,
                )
              : course,
          ),
        );
        // После восстановления черновика исходное дерево ещё содержит серверную версию.
        setEditableCourses((previous) =>
          previous.map((course) =>
            course.id === edit.courseId
              ? applyEntityFields(
                  course,
                  edit.kind,
                  edit.entityId,
                  edit.changes,
                )
              : course,
          ),
        );
        drafts.removeEdit(edit.key);
      } catch (error) {
        hasFailures = true;
        drafts.setEditError(
          edit.key,
          errorText(error, 'Не удалось сохранить изменения.'),
        );
      }
    }

    if (!hasFailures) {
      notify('Изменения сохранены');
    }
    return !hasFailures;
  };

  const discardPendingEdits = (edits: DraftEdit[]) => {
    const drafts = useEditorDraftStore.getState();
    setEditableCourses((prev) =>
      prev.map((course) =>
        edits.reduce(
          (current, edit) =>
            edit.courseId === course.id
              ? applyEntityFields(
                  current,
                  edit.kind,
                  edit.entityId,
                  edit.original,
                )
              : current,
          course,
        ),
      ),
    );
    edits.forEach((edit) => drafts.removeEdit(edit.key));
    drafts.bumpRevision();
  };

  const updatePractice = (
    practiceId: string,
    changes: Partial<PracticeNode>,
  ) => {
    if (!canUpdateCourse) {
      return;
    }

    setEditableCourses((prev) =>
      prev.map((course) =>
        course.id === selectedCourse.id
          ? {
              ...course,
              blocks: course.blocks.map((block) => ({
                ...block,
                practice: block.practice.map((practice) =>
                  practice.id === practiceId
                    ? { ...practice, ...changes }
                    : practice,
                ),
              })),
            }
          : course,
      ),
    );
  };

  const moveBlock = (blockId: string, direction: number) => {
    if (!canUpdateCourse) {
      return;
    }

    setEditableCourses((prev) =>
      prev.map((course) =>
        course.id === selectedCourse.id
          ? { ...course, blocks: moveItem(course.blocks, blockId, direction) }
          : course,
      ),
    );
  };

  const moveLesson = (blockId: string, lessonId: string, direction: number) => {
    if (!canUpdateCourse) {
      return;
    }

    setEditableCourses((prev) =>
      prev.map((course) =>
        course.id === selectedCourse.id
          ? {
              ...course,
              blocks: course.blocks.map((block) =>
                block.id === blockId
                  ? {
                      ...block,
                      lessons: moveItem(block.lessons, lessonId, direction),
                    }
                  : block,
              ),
            }
          : course,
      ),
    );
  };

  const movePractice = (
    blockId: string,
    practiceId: string,
    direction: number,
  ) => {
    if (!canUpdateCourse) {
      return;
    }

    setEditableCourses((prev) =>
      prev.map((course) =>
        course.id === selectedCourse.id
          ? {
              ...course,
              blocks: course.blocks.map((block) =>
                block.id === blockId
                  ? {
                      ...block,
                      practice: moveItem(block.practice, practiceId, direction),
                    }
                  : block,
              ),
            }
          : course,
      ),
    );
  };

  // Вызывается только после подтверждения в диалоге. Ошибку backend пробрасываем
  // в диалог, чтобы данные не менялись, если удалить не получилось.
  const deleteBlock = async (blockId: string) => {
    if (!canUpdateCourse) {
      return false;
    }

    const remainingBlocks = selectedCourse.blocks.filter(
      (block) => block.id !== blockId,
    );

    if (remainingBlocks.length === 0) {
      return false;
    }

    if (isUuid(selectedCourse.id) && isUuid(blockId)) {
      await deleteModuleApi(blockId);
      const removedBlock = selectedCourse.blocks.find(
        (block) => block.id === blockId,
      );
      const drafts = useEditorDraftStore.getState();
      drafts.removeEntity('module', blockId);
      (removedBlock?.lessons || []).forEach((lesson) =>
        drafts.removeEntity('lesson', lesson.id),
      );
    }

    setEditableCourses((prev) =>
      prev.map((course) =>
        course.id === selectedCourse.id
          ? { ...course, blocks: remainingBlocks }
          : course,
      ),
    );

    if (selectedBlock.id === blockId) {
      void navigate(`/course/${selectedCourse.id}`, { replace: true });
    }
    return true;
  };

  const deleteLesson = async (blockId: string, lessonId: string) => {
    if (!canUpdateCourse) {
      return false;
    }

    const block = selectedCourse.blocks.find((item) => item.id === blockId);

    if (!block || block.lessons.length <= 1) {
      return false;
    }

    if (isUuid(selectedCourse.id) && isUuid(lessonId)) {
      await deleteLessonApi(lessonId);
      useEditorDraftStore.getState().removeEntity('lesson', lessonId);
    }

    setEditableCourses((prev) =>
      prev.map((course) =>
        course.id === selectedCourse.id
          ? {
              ...course,
              blocks: course.blocks.map((item) =>
                item.id === blockId
                  ? {
                      ...item,
                      lessons: item.lessons.filter(
                        (lesson) => lesson.id !== lessonId,
                      ),
                    }
                  : item,
              ),
            }
          : course,
      ),
    );

    if (selectedLesson.id === lessonId) {
      void navigate(`/course/${selectedCourse.id}/block/${blockId}`, {
        replace: true,
      });
    }
    return true;
  };

  // Сгенерированные ИИ модули и уроки сразу появляются в редакторе.
  useGenerationJobsWatcher({
    enabled: Boolean(accessToken) && canUpdateCourse,
    onModule: (courseId, module) => {
      if (!module?.id) return;
      setEditableCourses((prev) =>
        prev.map((course) =>
          course.id === courseId ? upsertModule(course, module) : course,
        ),
      );
    },
    onLesson: (courseId, moduleId, lesson) => {
      if (!lesson?.id) return;
      const nextLesson = { ...lesson, id: lesson.id };
      setEditableCourses((prev) =>
        prev.map((course) =>
          course.id === courseId
            ? upsertLesson(course, moduleId, nextLesson)
            : course,
        ),
      );
    },
    onDone: (job) => {
      if (job.status === 'done') {
        notify(
          job.kind === 'module'
            ? `Модуль «${job.resultTitle || 'без названия'}» сгенерирован`
            : `Урок «${job.resultTitle || 'без названия'}» сгенерирован`,
        );
      } else if (job.error) {
        notify(job.error, { tone: 'error', duration: 8000 });
      }
    },
  });

  const deletePractice = (blockId: string, practiceId: string) => {
    if (!canUpdateCourse) {
      return;
    }

    const block = selectedCourse.blocks.find((item) => item.id === blockId);

    if (!block || (block.practice || []).length <= 1) {
      return;
    }

    setEditableCourses((prev) =>
      prev.map((course) =>
        course.id === selectedCourse.id
          ? {
              ...course,
              blocks: course.blocks.map((item) =>
                item.id === blockId
                  ? {
                      ...item,
                      practice: (item.practice || []).filter(
                        (practice) => practice.id !== practiceId,
                      ),
                    }
                  : item,
              ),
            }
          : course,
      ),
    );

    if (selectedPractice?.id === practiceId) {
      void navigate(`/course/${selectedCourse.id}/block/${blockId}`, {
        replace: true,
      });
    }
  };

  return (
    <div
      className={`page ${gridLineClass} tw:transition-[padding-left] tw:duration-200 tw:ease-in-out tw:motion-reduce:transition-none tw:pl-(--app-navigation-width) tw:max-980:[--app-navigation-width:76px] ${navigationCollapsed ? 'tw:[--app-navigation-width:76px]' : 'tw:[--app-navigation-width:272px]'} tw:relative tw:isolate tw:min-h-[100vh] tw:[--progress-done:#2f7d4f] tw:[--progress-done-bg:rgba(47,_125,_79,_0.14)] tw:[--progress-active:#a86a00] tw:[--progress-active-bg:rgba(212,_150,_30,_0.18)] tw:[--progress-idle:rgba(114,_121,_156,_0.38)] tw:[--progress-idle-bg:rgba(114,_121,_156,_0.1)] tw:[--progress-track:rgba(var(--accent-rgb),_0.2)] tw:[background:linear-gradient(180deg,_var(--bg)_0%,_var(--bg-dark)_100%)] tw:dark:[&[data-theme=dark]]:[--progress-done:#7fd19b] tw:dark:[&[data-theme=dark]]:[--progress-done-bg:rgba(127,_209,_155,_0.16)] tw:dark:[&[data-theme=dark]]:[--progress-active:#f0c060] tw:dark:[&[data-theme=dark]]:[--progress-active-bg:rgba(240,_192,_96,_0.16)] tw:dark:[&[data-theme=dark]]:[--progress-idle:rgba(255,_255,_255,_0.26)] tw:dark:[&[data-theme=dark]]:[--progress-idle-bg:rgba(255,_255,_255,_0.06)] tw:dark:[&[data-theme=dark]]:[--progress-track:rgba(255,_255,_255,_0.12)] tw:dark:[&[data-theme=dark]]:[--bg:#2b2b2b] tw:dark:[&[data-theme=dark]]:[--bg-dark:#1f1f1f] tw:dark:[&[data-theme=dark]]:[--surface:#333333] tw:dark:[&[data-theme=dark]]:[--line:#4f4f4f] tw:dark:[&[data-theme=dark]]:[--line-strong:#626262] tw:dark:[&[data-theme=dark]]:[--text:#e9decb] tw:dark:[&[data-theme=dark]]:[--muted:#c4b9a7] tw:dark:[&[data-theme=dark]]:[--accent:#b4a48f] tw:dark:[&[data-theme=dark]]:[--accent-soft:#7f7f7f] tw:dark:[&[data-theme=dark]]:[--eyebrow:#a0c4ff] tw:dark:[&[data-theme=dark]]:[--contrast:#cbaacb] tw:dark:[&[data-theme=dark]]:[--cta:var(--contrast)] tw:dark:[&[data-theme=dark]]:[--accent-rgb:180,_164,_143] tw:dark:[&[data-theme=dark]]:[--accent-soft-rgb:120,_120,_120] tw:dark:[&[data-theme=dark]]:[--success-rgb:203,_170,_203] tw:dark:[&[data-theme=dark]]:[--ink-accent:#dfd2bf] tw:dark:[&[data-theme=dark]]:[--ink-muted-strong:#dccfba] tw:dark:[&[data-theme=dark]]:[--ink-info:#c8bcaa] tw:dark:[&[data-theme=dark]]:[--info-text:#b7ab99] tw:dark:[&[data-theme=dark]]:[--success-text:#ead9ea] tw:dark:[&[data-theme=dark]]:[--footer-text:#baae9c] tw:dark:[&[data-theme=dark]]:[--text-solid:#1f1d1a] tw:dark:[&[data-theme=dark]]:[--heading:#f2e7d4] tw:dark:[&[data-theme=dark]]:[--glass-highlight:rgba(255,_255,_255,_0.03)] tw:dark:[&[data-theme=dark]]:[--glass-glow:rgba(233,_222,_203,_0.14)] tw:dark:[&[data-theme=dark]]:[--glass-top-shine:rgba(255,_255,_255,_0.12)] tw:dark:[&[data-theme=dark]]:[--glass-border:rgba(233,_222,_203,_0.24)] tw:dark:[&[data-theme=dark]]:[--glass-shadow:0_10px_24px_rgba(0,_0,_0,_0.34)] tw:dark:[&[data-theme=dark]]:[--glass-inset:inset_0_1px_0_rgba(255,_255,_255,_0.09),_inset_0_-1px_0_rgba(255,_255,_255,_0.05)] tw:[&.is-home-page_.glass-card]:[background:transparent] tw:[&.is-home-page_.glass-card]:[backdrop-filter:none] tw:[&.is-home-page_.glass-card]:[-webkit-backdrop-filter:none] tw:[&.is-home-page_.glass-card::after]:[content:''] tw:[&.is-home-page_.glass-card::after]:absolute tw:[&.is-home-page_.glass-card::after]:inset-[0] tw:[&.is-home-page_.glass-card::after]:z-[-1] tw:[&.is-home-page_.glass-card::after]:rounded-[inherit] tw:[--landing-glass-blur:0.8px] tw:[&.is-home-page_.glass-card::after]:[backdrop-filter:blur(var(--landing-glass-blur))] tw:[&.is-home-page_.glass-card::after]:[-webkit-backdrop-filter:blur(var(--landing-glass-blur))] tw:[&.is-home-page_.glass-card::after]:[filter:url(#glass-distortion)] tw:[&.is-home-page_.glass-card::after]:[-webkit-filter:url('#glass-distortion')] tw:[&.is-home-page_.glass-card::after]:pointer-events-none tw:[&.is-inner-page_.course-category]:text-[0.88rem] tw:[&.is-inner-page_.course-category]:tracking-[0.09em] tw:[&.is-inner-page_.course-category]:text-(--info-text) ${location.pathname === '/' ? 'is-home-page' : 'is-inner-page'}`}
      data-theme={appliedTheme}
    >
      <div
        className={`aim-grid tw:fixed tw:inset-[0] tw:pointer-events-none tw:overflow-hidden tw:z-[0] ${isLanding ? 'tw:[background:var(--grid-overlay)]' : 'tw:bg-(--canvas-bg)'} ${isDndEditor ? 'tw:dark:bg-(--bg-dark)' : ''}`}
        aria-hidden="true"
      >
        <div
          className={`aim-grid-plane tw:absolute tw:inset-[0] ${isLanding ? 'tw:opacity-[0.8]' : 'tw:opacity-[0.5]'} tw:[background-image:linear-gradient(_rgba(var(--grid-line-rgb),_var(--grid-line-alpha-y))_1px,_transparent_1px_),_linear-gradient(_90deg,_rgba(var(--grid-line-rgb),_var(--grid-line-alpha-x))_1px,_transparent_1px_)] tw:[background-size:56px_56px]`}
        />
      </div>
      <svg
        className="liquid-filter-defs tw:absolute tw:w-[0] tw:h-[0] tw:overflow-hidden"
        xmlns="http://www.w3.org/2000/svg"
        width="0"
        height="0"
        aria-hidden="true"
      >
        <defs>
          <filter
            id="glass-distortion"
            x="0%"
            y="0%"
            width="100%"
            height="100%"
          >
            <feTurbulence
              type="fractalNoise"
              baseFrequency="0.008 0.008"
              numOctaves="2"
              seed="92"
              result="noise"
            />
            <feGaussianBlur in="noise" stdDeviation="2" result="blurred" />
            <feColorMatrix
              ref={glassDisplacementRef}
              in="blurred"
              type="matrix"
              values={glassIdentityMatrix}
              result="scroll-displacement"
            />
            <feDisplacementMap
              in="SourceGraphic"
              in2="scroll-displacement"
              scale="77"
              xChannelSelector="R"
              yChannelSelector="G"
            />
          </filter>
        </defs>
      </svg>

      <Header
        onLogoClick={() => setNavigationCollapsed(true)}
        onFeedback={openFeedback}
        collapsed={navigationCollapsed}
        onToggleNavigation={() => setNavigationCollapsed((value) => !value)}
        currentCourse={
          location.pathname.startsWith('/course/')
            ? selectedCourse
            : lastViewedCourse || undefined
        }
        theme={appliedTheme}
        canCreateCourse={canCreateCourse}
        canReadCourse={canBrowseCourses}
        canReadFeedback={canReadFeedback}
        notificationsHref={
          demoNotifications
            ? '/notifications?notifications-demo=1'
            : accessToken
              ? '/notifications'
              : undefined
        }
        notificationRevision={notificationPreviewRevision}
        unreadNotifications={
          demoItems
            ? demoItems.filter((item) => !item.read).length
            : unreadNotifications
        }
        demoNotifications={demoItems}
        onNotificationRead={(id) => {
          notificationRead(id);
          if (!demoNotifications)
            setNotificationPreviewRevision((value) => value + 1);
        }}
        toggleTheme={toggleTheme}
      />

      <main
        ref={workspaceRef}
        style={
          isLanding
            ? undefined
            : { paddingRight: `calc(${reservedWidth}px + 16px)` }
        }
        className={
          isLanding
            ? undefined
            : 'tw:relative tw:z-[1] tw:[body.is-dnd-fullscreen_&]:z-[100] tw:min-w-0 tw:[--glass-shadow:none] tw:[--glass-inset:none] tw:[--glass-highlight:transparent] tw:[--glass-blur:0px] tw:[--glass-tint:var(--panel-bg)] tw:p-[24px_16px_16px] tw:max-760:p-[16px] tw:[&_.container]:w-full tw:[&_.container]:max-w-full tw:[&_.container]:mx-0'
        }
      >
        {accessToken && identityError ? (
          <section role="alert" className="container section">
            <p>
              Не удалось загрузить права доступа. Проверьте подключение к
              серверу.
            </p>
            <button
              className={secondaryActionClass}
              type="button"
              disabled={retrying}
              onClick={() => {
                setRetrying(true);
                setRetryIdentity((n) => n + 1);
              }}
            >
              {retrying ? 'Проверяем…' : 'Повторить'}
            </button>
          </section>
        ) : !arePermissionsLoaded || access.pending || isEditorCourseLoading ? (
          <section className="container section tw:relative tw:z-[1] tw:w-[min(1360px,_96vw)] tw:max-w-[100%] tw:mt-[64px] tw:m-[0_auto] tw:min-1180:[&:has(.lesson-editor-block-row.has-ai)]:w-[min(1760px,_99vw)]">
            <article className="glass-card tw:border-solid tw:border-(--glass-border) tw:rounded-[22px] tw:relative tw:overflow-hidden tw:isolate tw:[border-width:1px] tw:hover:border-(--glass-glow) tw:[background:var(--glass-tint)] tw:[box-shadow:var(--glass-shadow),_var(--glass-inset)] tw:[backdrop-filter:blur(var(--glass-blur))] tw:[-webkit-backdrop-filter:blur(var(--glass-blur))] tw:[.page.is-home-page_&]:[background:transparent] tw:[.page.is-home-page_&]:[backdrop-filter:none] tw:[.page.is-home-page_&]:[-webkit-backdrop-filter:none] tw:[:is(.course-details-view,.block-view,.practice-view)_&]:[background:var(--glass-bg)] tw:[:is(.course-details-view,.block-view,.practice-view)_&]:[backdrop-filter:var(--glass-backdrop)] tw:[:is(.course-details-view,.block-view,.practice-view)_&]:[-webkit-backdrop-filter:var(--glass-backdrop)] tw:[&::before]:absolute tw:[&::before]:inset-[0] tw:[&::before]:z-[0] tw:[&::before]:rounded-[inherit] tw:[&::before]:bg-(--glass-highlight) tw:[&::before]:[content:''] tw:[&::before]:[box-shadow:inset_0_0_20px_-5px_var(--glass-glow),_inset_0_1px_0_var(--glass-top-shine)] tw:[.page.is-home-page_&]:[&::after]:absolute tw:[.page.is-home-page_&]:[&::after]:inset-[0] tw:[.page.is-home-page_&]:[&::after]:z-[-1] tw:[.page.is-home-page_&]:[&::after]:rounded-[inherit] tw:[.page.is-home-page_&]:[&::after]:pointer-events-none tw:[.page.is-home-page_&]:[&::after]:[content:''] tw:[.page.is-home-page_&]:[&::after]:[filter:url(#glass-distortion)] tw:[.page.is-home-page_&]:[&::after]:[-webkit-filter:url('#glass-distortion')] tw:[:is(.course-details-view,.block-view,.practice-view,.lesson-view)_&]:[&::after]:[content:none] tw:[.course-viewer_&_.glass-card]:[background:var(--glass-bg-strong)] tw:[.lesson-view_&_.glass-card:not(.lesson-main-card)]:[background:var(--glass-bg-strong)] tw:[:is(.course-details-view,.block-view,.practice-view)_&_.glass-card]:[background:var(--glass-bg-strong)] tw:[.course-viewer_&_.glass-card]:[backdrop-filter:none] tw:[.lesson-view_&_.glass-card:not(.lesson-main-card)]:[backdrop-filter:none] tw:[:is(.course-details-view,.block-view,.practice-view)_&_.glass-card]:[backdrop-filter:none] tw:[.course-viewer_&_.glass-card]:[-webkit-backdrop-filter:none] tw:[.lesson-view_&_.glass-card:not(.lesson-main-card)]:[-webkit-backdrop-filter:none] tw:[:is(.course-details-view,.block-view,.practice-view)_&_.glass-card]:[-webkit-backdrop-filter:none] tw:[&_>_*]:relative tw:[&_>_*]:z-[1]">
              <p className="course-details-text tw:m-[12px_0_0] tw:text-(--muted)">
                {!arePermissionsLoaded
                  ? 'Настраиваем доступный функционал...'
                  : coursesError || 'Загружаем выбранный курс...'}
              </p>
            </article>
          </section>
        ) : (
          <PageLoadBoundary pathname={location.pathname}>
            {(!location.pathname.startsWith('/course/') ||
              location.pathname.split('/')[3] === 'edit') && (
              <Breadcrumbs
                selectedCourse={selectedCourse}
                selectedBlock={selectedBlock}
                selectedLesson={selectedLesson}
                selectedPractice={selectedPractice}
              />
            )}
            <Routes>
              <Route
                path="/"
                element={
                  <HomePage
                    openCreator={openCreator}
                    openCourses={openCourses}
                    canCreateCourse={canCreateCourse}
                    canReadCourse={canBrowseCourses}
                  />
                }
              />
              <Route
                path="/courses"
                element={
                  <CoursesPage
                    coursesData={editableCourses}
                    openCourse={openCourse}
                    openCreator={openCreator}
                    canCreateCourse={canCreateCourse}
                    canReadCourse={canBrowseCourses}
                    isLoading={coursesLoading}
                    error={coursesError}
                    page={coursesPage}
                    pageSize={coursesPageSize}
                    totalPages={coursesTotalPages}
                    totalItems={coursesTotal}
                    onPageChange={changeCoursesPage}
                  />
                }
              />

              <Route
                element={
                  editingRemote && accessToken && !canUpdateCourse ? (
                    <p role="alert">
                      {access.failed
                        ? 'Не удалось проверить права на курс. Обновите страницу.'
                        : 'Нет прав на редактирование этого курса.'}
                    </p>
                  ) : (
                    <ProtectedRoute permission={COURSE_PERMISSIONS.UPDATE} />
                  )
                }
              >
                <Route
                  path="/course/:courseId/edit"
                  element={
                    <CoursePage
                      selectedCourse={selectedCourse}
                      selectedCourseLeaderboard={[]}
                      onSettingsSaved={(changes) =>
                        setEditableCourses((previous) =>
                          previous.map((item) =>
                            item.id === selectedCourse.id
                              ? { ...item, ...changes }
                              : item,
                          ),
                        )
                      }
                      completedLessons={completedLessons}
                      completedPractices={completedPractices}
                      openCourses={openCourses}
                      openBlock={openBlockInEditMode}
                      openLesson={openLessonInEditMode}
                      openPractice={openPracticeInEditMode}
                      isCourseEditMode={isCourseEditMode}
                      setIsCourseEditMode={setIsCourseEditMode}
                      canReadCourse={canOpenCourse}
                      canUpdateCourse={canUpdateCourse}
                      canDeleteCourse={canDeleteCourse}
                      deleteCourse={deleteCourse}
                      updateCourseStatus={updateCourseStatus}
                      updateCourse={updateCourse}
                      updateCourseBlock={updateCourseBlock}
                      insertCourseBlock={insertCourseBlock}
                      moveBlock={moveBlock}
                      deleteBlock={deleteBlock}
                    />
                  }
                />
                <Route
                  path="/course/:courseId/edit/block/:blockId"
                  element={
                    <BlockPage
                      selectedCourse={selectedCourse}
                      selectedBlock={selectedBlock}
                      completedLessons={completedLessons}
                      completedPractices={completedPractices}
                      openCourse={openCourseInEditMode}
                      openBlock={openBlockInEditMode}
                      openLesson={openLessonInEditMode}
                      openPractice={openPracticeInEditMode}
                      isCourseEditMode={isCourseEditMode}
                      updateCourseBlock={updateCourseBlock}
                      addLessonToBlock={addLessonToBlock}
                      updateLesson={updateLesson}
                      updatePractice={updatePractice}
                      moveLesson={moveLesson}
                      movePractice={movePractice}
                      deleteLesson={deleteLesson}
                      deletePractice={deletePractice}
                    />
                  }
                />
                <Route
                  path="/course/:courseId/edit/lesson/:lessonId"
                  element={
                    <LessonPage
                      selectedCourse={selectedCourse}
                      selectedBlock={selectedBlock}
                      selectedLesson={selectedLesson}
                      completedLessons={completedLessons}
                      completedPractices={completedPractices}
                      openBlock={openBlockInEditMode}
                      openBlockPage={openBlockPageInEditMode}
                      openLesson={openLessonInEditMode}
                      openPractice={openPracticeInEditMode}
                      isCourseEditMode={isCourseEditMode}
                      updateLesson={updateLesson}
                    />
                  }
                />
                <Route
                  path="/course/:courseId/assignments"
                  element={
                    <CourseViewer
                      localCourse={selectedCourse}
                      mode="assignments"
                    />
                  }
                />
                <Route
                  path="/course/:courseId/metrics"
                  element={
                    <CourseViewer localCourse={selectedCourse} mode="metrics" />
                  }
                />
                <Route
                  path="/course/:courseId/metrics/lessons/:lessonId"
                  element={
                    <CourseViewer localCourse={selectedCourse} mode="metrics" />
                  }
                />
                <Route
                  path="/course/:courseId/metrics/lesson/:lessonId"
                  element={
                    <CourseViewer localCourse={selectedCourse} mode="metrics" />
                  }
                />
                <Route
                  path="/course/:courseId/edit/practice/:practiceId"
                  element={
                    <PracticePage
                      selectedCourse={selectedCourse}
                      selectedBlock={selectedBlock}
                      selectedPractice={selectedPractice}
                      completedLessons={completedLessons}
                      completedPractices={completedPractices}
                      togglePracticeComplete={togglePracticeComplete}
                      openBlock={openBlockInEditMode}
                      openLesson={openLessonInEditMode}
                      openPractice={openPracticeInEditMode}
                      isCourseEditMode={isCourseEditMode}
                    />
                  }
                />
              </Route>
              <Route path="/login" element={<AuthPage mode="login" />} />
              <Route path="/register" element={<AuthPage mode="register" />} />
              <Route
                path="/invitations/:type/accept/:token"
                element={<InvitationAcceptPage />}
              />
              {/* /auth/invite/accept — регистрация нового пользователя;
                  /organizations/invitations/accept — приглашение существующего. */}
              <Route
                path="/courses/invitations/accept/:token"
                element={<InvitationLinkRedirect type="course" />}
              />
              <Route
                path="/organizations/invitations/accept/:token"
                element={<InvitationLinkRedirect type="organization" />}
              />
              <Route
                path="/auth/invite/accept/:token"
                element={<InvitationLinkRedirect type="organization" />}
              />
              <Route
                path="/course/:courseId"
                element={<CourseViewer localCourse={selectedCourse} />}
              />
              <Route
                path="/course/:courseId/block/:blockId"
                element={<CourseViewer localCourse={selectedCourse} />}
              />
              <Route
                path="/course/:courseId/lesson/:lessonId"
                element={<CourseViewer localCourse={selectedCourse} />}
              />
              <Route
                path="/course/:courseId/practice/:practiceId"
                element={<CourseViewer localCourse={selectedCourse} />}
              />
              <Route
                path="/course/:courseId/assessment/:unitType/:unitId/:assignmentType"
                element={<CourseViewer localCourse={selectedCourse} />}
              />
              <Route
                element={
                  <ProtectedRoute
                    permissions={[
                      ...Object.values(ORGANIZATION_PERMISSIONS),
                      ...Object.values(INVITATION_PERMISSIONS),
                    ]}
                    requireAll={false}
                  />
                }
              >
                <Route
                  path="/organizations"
                  element={
                    <OrganizationsPage
                      canCreateOrganization={canCreateOrganization}
                      canReadOrganization={canReadOrganization}
                      canReadOwnOrganization={canReadOwnOrganization}
                      canUpdateOrganization={canUpdateOrganization}
                      canDeleteOrganization={canDeleteOrganization}
                      canInviteToOrganization={canInviteToOrganization}
                    />
                  }
                />
              </Route>
              <Route element={<ProtectedRoute />}>
                <Route
                  path="/models"
                  element={
                    <ModelsPage
                      canCreateModel={canCreateModel}
                      canDeleteModel={canDeleteModel}
                    />
                  }
                />
              </Route>
              <Route
                element={
                  <ProtectedRoute permission={COURSE_PERMISSIONS.CREATE} />
                }
              >
                <Route path="/creator" element={<CreatorPage />} />
                <Route
                  path="/drag-and-drop-course"
                  element={<DragAndDropCoursePage />}
                />
                <Route
                  path="/drag-and-drop-course/:courseId/preview"
                  element={<DragAndDropCoursePreviewPage />}
                />
                <Route
                  path="/manual-course-builder"
                  element={<Navigate to="/drag-and-drop-course" replace />}
                />
              </Route>
              <Route path="/quick-start" element={<QuickStartPage />} />
              <Route path="/quick-start/training" element={<CreatorPage />} />
              <Route
                path="/feedbacks"
                element={
                  <ProtectedRoute permission={FEEDBACK_PERMISSIONS.READ}>
                    <FeedbackPage key={scope} />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/notifications"
                element={
                  demoNotifications ? (
                    notificationsPage
                  ) : (
                    <ProtectedRoute>{notificationsPage}</ProtectedRoute>
                  )
                }
              />
              <Route element={<ProtectedRoute />}>
                <Route
                  path="/my-courses"
                  element={
                    <MyCoursesPage
                      openCourse={openCourse}
                      openCreator={openCreator}
                      canCreateCourse={canCreateCourse}
                      canReadCourse={canBrowseCourses}
                    />
                  }
                />
                <Route path="/documents" element={<DocumentsPage />} />
                <Route path="/profile" element={<ProfilePage />} />
              </Route>
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </PageLoadBoundary>
        )}
      </main>

      {feedbackOpen && <FeedbackDialog onClose={closeFeedback} />}
      {isCourseEditMode && canUpdateCourse && selectedCourse?.id ? (
        <EditorSaveBar
          courseId={selectedCourse.id}
          onSave={savePendingEdits}
          onDiscard={discardPendingEdits}
        />
      ) : null}
      <TooltipLayer scope=".main-navigation, .course-nav-tree" />
      {!identityError && <ContextualHelp />}
      <Toaster />
    </div>
  );
}

export function App() {
  const scope = usePersistenceScope();
  return (
    <BrowserRouter>
      <AppContent key={scope} />
    </BrowserRouter>
  );
}
