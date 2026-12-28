import {
  courseActionClass,
  primaryActionClass,
} from '@/shared/ui/form-controls';
import { Breadcrumbs } from '@/widgets/breadcrumbs';
import { CollapsedCourseContents } from '@/entities/course';
import { toText } from '@/shared/lib/text';
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { CourseWorkspace } from './CourseWorkspace';
import {
  Link,
  useNavigate,
  useParams,
  useSearchParams,
} from 'react-router-dom';

import {
  ReviewQueue,
  AssessmentBank,
  usePassedAssessments,
  AssignmentSettingsPanel,
  LessonPracticeAgent,
  LessonTestAgent,
  type AssessmentUnitType,
} from '@/features/lesson-assessment';
import { LessonChatWorkspace } from '@/widgets/lesson-chat-workspace';
import {
  CourseNavigationTree,
  getStudentProgram,
  getCourseBasicInfo,
  lessonPolicy,
  lessonLocks,
  publicCourseCard,
  loadProgramModules,
  getCourseLearningStructure,
  getLessonById,
  getLessonContentBlocks,
  getModuleById,
  fetchMyCoursesPage,
  useStudentStore,
  ContentBlocks,
  LessonTheoryTitle,
  CourseBasicInfo,
  type ContentBlock,
  type CourseNode,
  type LearningCourse,
} from '@/entities/course';
import { SectionTop } from '@/shared/ui/section-top';
import { CourseInviteDialog } from '@/features/invite';
import type { AssessmentResult } from '@/features/lesson-assessment';
import {
  COURSE_PERMISSIONS,
  useCourseAccess,
  usePermissionStore,
  useSessionStore,
} from '@/entities/session';
import { useUiLayoutStore, type LessonTab } from '@/shared/lib/ui-layout';
import { useLocalState } from '@/shared/lib/storage';
import { useRefreshOnReturn } from '@/shared/lib/use-refresh-on-return';
import { usePersistenceScope } from '@/entities/session';
import { useTheorySessionTracker } from '@/features/track-theory-time';
import {
  getResumeLessonId,
  useCourseProgress,
} from '@/features/course-progress';
import { getModuleProgressSummary } from '@/entities/progress';
import { getErrorMessage } from '@/shared/lib/errors';
import { isUuid } from '@/shared/lib/uuid';
import { isTokenExpired } from '@/shared/api';
import {
  CourseMetricsSummary,
  LessonMetricsDashboard,
  useCourseMetricsStore,
} from '@/widgets/course-metrics';
import {
  NO_SELECTED_BLOCK,
  errorText,
  findBlockByLesson,
  getCourseCreatorId,
  getCourseStudents,
  mergeCourseLessons,
  toLessonBasicInfoFromLearningLesson,
  toModuleBasicInfoFromLearningBlock,
} from '../lib/course-view';
import { CourseProgressBar } from './CourseProgressBar';
import { CourseOverview, ModuleOverview } from './CourseOverviews';

interface CourseResumePosition {
  lessonId: string;
  tab: LessonTab;
}

export interface CourseViewerProps {
  /** Курс из локального черновика (не UUID), открытый без запроса к бэкенду. */
  localCourse?: CourseNode | null;
  mode?: 'view' | 'metrics' | 'assignments';
}

/** Просмотр курса учеником и метрики курса для автора. */
export function CourseViewer({
  localCourse = null,
  mode = 'view',
}: CourseViewerProps) {
  const { courseId, blockId, lessonId, unitType, unitId, assignmentType } =
    useParams();
  const navigate = useNavigate();
  const accessToken = useSessionStore((state) => state.accessToken);
  const refreshToken = useSessionStore((state) => state.refreshToken);
  const expiresAt = useSessionStore((state) => state.expiresAt);
  const identity = useSessionStore((state) => state.identity);
  const user = useSessionStore((state) => state.user);
  const isAuthenticated = Boolean(
    accessToken && expiresAt && (!isTokenExpired(expiresAt) || refreshToken),
  );
  const hasCourseInfoPermission = usePermissionStore((state) =>
    state.hasAnyPermission([
      COURSE_PERMISSIONS.READ,
      COURSE_PERMISSIONS.COURSE_READ,
    ]),
  );
  const canViewCourseInfo = !isAuthenticated || hasCourseInfoPermission;
  const canReadCourseContent = usePermissionStore((state) =>
    state.hasPermission(COURSE_PERMISSIONS.COURSE_READ),
  );

  const scope = usePersistenceScope();
  const [resumePosition, setResumePosition] = useLocalState<
    CourseResumePosition | string | null
  >(`course-resume:${scope}:${courseId}`, null);
  const lastLessonId =
    typeof resumePosition === 'string'
      ? resumePosition
      : (resumePosition?.lessonId ?? null);
  const savedLessonTab =
    typeof resumePosition === 'string' ? undefined : resumePosition?.tab;
  const [contentsCollapsed, setContentsCollapsed] = useLocalState(
    `course-tree:${scope}:${courseId}`,
    false,
  );
  const [query] = useSearchParams();
  const [programRevision, refreshProgram] = useState(0);
  const assessmentSection = query.get('section');
  const [course, setCourse] = useState<LearningCourse | null>(null);
  const loadedCourseIdRef = useRef<string | null>(null);
  const loadedRouteRef = useRef('');
  const assignmentTypeLoads = useRef(new Set<string>());
  const [selectedModuleId, setSelectedModuleId] = useState<string | null>(
    blockId ?? null,
  );
  const [selectedLessonId, setSelectedLessonId] = useState<string | null>(
    lessonId ?? null,
  );
  const selectedUnitType: AssessmentUnitType | null =
    unitType === 'COURSE_VERSION' ||
    unitType === 'MODULE' ||
    unitType === 'LESSON'
      ? unitType
      : null;
  const selectedAssessment =
    selectedUnitType &&
    (assignmentType === 'TEST' || assignmentType === 'PRACTICE') &&
    unitId
      ? { unitType: selectedUnitType, unitId, assignmentType }
      : null;
  const [contentBlocks, setContentBlocks] = useState<ContentBlock[]>([]);
  const [contentLessonId, setContentLessonId] = useState<string | null>(null);
  const [isEnrolled, setIsEnrolled] = useState(false);
  const [enrollmentError, setEnrollmentError] = useState('');
  const courseProgramRef = useRef<HTMLDivElement>(null);
  const theoryContainerRef = useRef<HTMLElement>(null);
  const theoryContentRef = useRef<HTMLElement>(null);
  const [isLoadingCourse, setIsLoadingCourse] = useState(true);
  const [isLoadingLesson, setIsLoadingLesson] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const effectiveCourseId = courseId || '';
  // Remote pages must not reload whenever App updates its separate editor tree.
  const effectiveLocalCourse = isUuid(effectiveCourseId) ? null : localCourse;
  const refreshRevision = useRefreshOnReturn(isUuid(effectiveCourseId));
  const access = useCourseAccess(
    isAuthenticated ? effectiveCourseId : null,
    refreshRevision,
  );
  const canUpdateCourse = access.canEdit;
  const requestedVersion = canUpdateCourse ? query.get('version') : null;
  const versionSearch = requestedVersion
    ? '?version=' + encodeURIComponent(requestedVersion)
    : '';
  const isMetricsMode = mode === 'metrics';
  const isAssessmentMode = mode === 'assignments';
  const isProgramPreview = query.get('program') === '1';
  const isCourseManagementMode = isMetricsMode || isAssessmentMode;
  const choosingVersion =
    canUpdateCourse &&
    !requestedVersion &&
    mode === 'view' &&
    !blockId &&
    !lessonId &&
    !unitId &&
    query.get('program') !== '1';
  const signCourse = useStudentStore((state) => state.signCourse);
  const loadMyCourses = useStudentStore((state) => state.loadMyCourses);

  const isCourseSigning = useStudentStore((state) =>
    state.isCourseSigning(course?.id || effectiveCourseId),
  );
  const rawCurrentUserId =
    identity?.id ||
    identity?.user_id ||
    identity?.userId ||
    user?.id ||
    user?.user_id;
  const currentUserId = rawCurrentUserId ? toText(rawCurrentUserId) : undefined;
  const courseCreatorId = getCourseCreatorId(course);
  const isOwnCourse = Boolean(
    currentUserId && courseCreatorId && currentUserId === courseCreatorId,
  );
  const canViewWithoutEnrollment = isOwnCourse || canUpdateCourse;
  const canInviteToCourse = access.canInvite;
  const [isInviteOpen, setIsInviteOpen] = useState(false);
  const renderInvite = (sidebar = false) =>
    canInviteToCourse ? (
      <>
        <button
          type="button"
          className={
            sidebar
              ? 'tw:flex tw:items-center tw:gap-3 tw:rounded-xl tw:bg-transparent tw:border-0 tw:py-2.5 tw:cursor-pointer tw:text-left tw:text-(--text) tw:[font:inherit] tw:hover:bg-(--surface)'
              : courseActionClass
          }
          onClick={() => setIsInviteOpen(true)}
        >
          {sidebar ? (
            <>
              <svg
                width="20"
                height="20"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.7"
                aria-hidden="true"
              >
                <path d="M3 5h18v14H3z M3 6l9 7 9-7" />
              </svg>
              Приглашения
            </>
          ) : (
            'Пригласить'
          )}
        </button>
        <CourseInviteDialog
          open={isInviteOpen}
          onClose={() => setIsInviteOpen(false)}
          courseId={course?.id || effectiveCourseId}
          courseTitle={course?.title}
          canViewMembers={canUpdateCourse}
          currentUserId={currentUserId}
        />
      </>
    ) : null;
  const canNavigateCourseContent = isCourseManagementMode
    ? canUpdateCourse
    : canReadCourseContent;

  const selectedBlock = useMemo(() => {
    if (!course) {
      return null;
    }

    return (
      course.blocks.find((block) => block.id === selectedModuleId) ??
      findBlockByLesson(course, selectedLessonId) ??
      null
    );
  }, [course, selectedLessonId, selectedModuleId]);

  const selectedLesson = useMemo(() => {
    if (!selectedBlock || !selectedLessonId) {
      return null;
    }

    return (
      selectedBlock.lessons.find((lesson) => lesson.id === selectedLessonId) ??
      null
    );
  }, [selectedBlock, selectedLessonId]);
  const lessonContentTargetId =
    selectedAssessment || access.pending || access.failed
      ? undefined
      : lessonId || selectedLesson?.id;

  const moduleBasicInfo = useMemo(
    () => toModuleBasicInfoFromLearningBlock(selectedBlock),
    [selectedBlock],
  );

  const lessonBasicInfo = useMemo(
    () => toLessonBasicInfoFromLearningLesson(selectedLesson),
    [selectedLesson],
  );
  useEffect(() => {
    if (!selectedLesson || Array.isArray(selectedLesson.assignmentTypes))
      return;
    if (
      !isUuid(selectedLesson.id) ||
      assignmentTypeLoads.current.has(selectedLesson.id)
    )
      return;
    assignmentTypeLoads.current.add(selectedLesson.id);
    void getLessonById(selectedLesson.id, true)
      .then((lesson) => {
        if (!Array.isArray(lesson.assignmentTypes)) return;
        setCourse(
          (current) =>
            current && {
              ...current,
              blocks: current.blocks.map((block) => ({
                ...block,
                lessons: block.lessons.map((item) =>
                  item.id === lesson.id ? { ...item, ...lesson } : item,
                ),
              })),
            },
        );
      })
      .catch(() => undefined);
  }, [selectedLesson]);

  const lessonTabKey = `${scope}:${selectedLesson?.id ?? ''}`;
  const preferredTab = useUiLayoutStore((state) =>
    state.getLessonActiveTab(lessonTabKey),
  );
  const policy = lessonPolicy(course, selectedLesson);
  const nextAssessment = policy.tests
    ? 'questions'
    : policy.practice
      ? 'practice'
      : null;
  const activeTab = policy.allows(preferredTab) ? preferredTab : 'theory';
  const setLessonActiveTab = useUiLayoutStore(
    (state) => state.setLessonActiveTab,
  );

  const canResumeCourse =
    !isCourseManagementMode &&
    canReadCourseContent &&
    (isEnrolled || canViewWithoutEnrollment);
  const shouldTrackTheorySession =
    !selectedAssessment &&
    isEnrolled &&
    canResumeCourse &&
    activeTab === 'theory';

  const isProgressTracked =
    mode === 'view' &&
    isEnrolled &&
    canResumeCourse &&
    isUuid(course?.id || '');
  const {
    isLoading: isProgressLoading,
    error: progressError,
    lessonProgressById,
    structure: progressStructure,
    summary: progressSummary,
    trackLesson,
    completeTheory,
    refreshLesson,
  } = useCourseProgress(course?.id, { enabled: isProgressTracked });
  const locks = useMemo(
    () =>
      lessonLocks(
        isProgressTracked && !isProgressLoading ? course : null,
        lessonProgressById,
      ),
    [course, isProgressTracked, isProgressLoading, lessonProgressById],
  );
  const currentProgressStructure =
    progressStructure?.id === course?.id ? progressStructure : null;
  const resumeLessonId =
    canResumeCourse && course?.id === effectiveCourseId
      ? getResumeLessonId(
          currentProgressStructure ?? course,
          isProgressTracked ? lessonProgressById : {},
          lastLessonId,
        )
      : null;
  const progressPending =
    isProgressTracked &&
    !resumeLessonId &&
    (isProgressLoading || (!currentProgressStructure && !progressError));

  useLayoutEffect(() => {
    if (
      canResumeCourse &&
      course?.id === effectiveCourseId &&
      lessonId &&
      selectedLesson?.id === lessonId &&
      !isLoadingCourse
    ) {
      setResumePosition((previous) =>
        typeof previous === 'object' &&
        previous?.lessonId === lessonId &&
        previous.tab === activeTab
          ? previous
          : { lessonId, tab: activeTab },
      );
    }
  }, [
    canResumeCourse,
    course?.id,
    effectiveCourseId,
    lessonId,
    selectedLesson?.id,
    isLoadingCourse,
    activeTab,
    setResumePosition,
  ]);
  const moduleProgressById = useMemo(() => {
    if (!isProgressTracked || !course) {
      return null;
    }
    return Object.fromEntries(
      course.blocks.map((block) => [
        block.id,
        getModuleProgressSummary(block, lessonProgressById),
      ]),
    );
  }, [course, isProgressTracked, lessonProgressById]);

  useTheorySessionTracker(selectedLesson?.id, {
    enabled: shouldTrackTheorySession,
    scrollContainerRef: theoryContainerRef,
    contentRef: theoryContentRef,
    // При смене адреса курс перезагружается и теория монтируется заново —
    // учитываем это, иначе трекер держит ссылку на уже снятый DOM-узел.
    isContentReady:
      !isLoadingCourse &&
      !isLoadingLesson &&
      contentLessonId === selectedLesson?.id &&
      !error,
    // Теория засчитывается автоматически, когда ученик долистал её до конца.
    onReachEnd: isProgressTracked
      ? (reachedLessonId) =>
          void completeTheory(
            findBlockByLesson(course, reachedLessonId)?.id ||
              selectedBlock?.id ||
              '',
            reachedLessonId,
          )
      : null,
    canReachEnd:
      isProgressTracked &&
      contentBlocks.length > 0 &&
      !isLoadingLesson &&
      Boolean(selectedLesson?.id) &&
      contentLessonId === selectedLesson?.id,
  });

  useEffect(() => {
    if (currentProgressStructure && course) {
      // mergeCourseLessons возвращает тот же объект, если подставлять нечего.
      setCourse((currentCourse) =>
        currentCourse?.id === currentProgressStructure.id
          ? mergeCourseLessons(currentCourse, currentProgressStructure)
          : currentCourse,
      );
    }
  }, [course, currentProgressStructure]);

  useEffect(() => {
    if (isProgressTracked && selectedBlock?.id && selectedLesson?.id) {
      void trackLesson(selectedBlock.id, selectedLesson.id);
    }
  }, [isProgressTracked, selectedBlock?.id, selectedLesson?.id, trackLesson]);

  const { markPassed, isPassed } = usePassedAssessments(
    isProgressTracked && (selectedLesson || selectedAssessment) ? course : null,
    scope,
    refreshRevision,
    selectedLesson,
  );
  const handleAssessmentChecked =
    (field: 'testCompletedAt' | 'practiceCompletedAt') =>
    (result: AssessmentResult) => {
      const target = selectedAssessment?.unitId ?? selectedLesson?.id;
      if (!isProgressTracked || !target || !result.is_passed) return;
      markPassed(target, field === 'testCompletedAt' ? 'TEST' : 'PRACTICE');
      if (!selectedAssessment || selectedAssessment.unitType === 'LESSON')
        void refreshLesson(target, field);
    };

  useEffect(() => {
    let isMounted = true;

    async function loadCourse() {
      // При переходе по урокам того же курса не показываем полноэкранную загрузку:
      // иначе дерево и теория пересоздаются, а дерево прыгает в начало.
      const loadKey = effectiveCourseId + versionSearch;
      const isSameCourse = loadedCourseIdRef.current === loadKey;
      if (!isSameCourse) {
        setCourse(null);
        setIsLoadingCourse(true);
      }
      setError(null);

      try {
        if (
          access.pending ||
          access.failed ||
          (isMetricsMode && !canUpdateCourse) ||
          (isAssessmentMode && !canUpdateCourse && !access.canReadReviews)
        )
          return;
        if (!effectiveCourseId) {
          throw new Error('Идентификатор курса не указан');
        }

        // Прямая ссылка или обновление страницы на модуле/уроке: в краткой информации
        // о курсе уроков нет, поэтому догружаем структуру, иначе урок из адреса
        // не находится и вместо него открывается обзор курса.
        const isDeepLink =
          isUuid(effectiveCourseId) && Boolean(blockId || lessonId);
        if (
          !isCourseManagementMode &&
          canReadCourseContent &&
          isUuid(effectiveCourseId)
        ) {
          await loadMyCourses({ page: 1, size: 100 }).catch(() => null);
        }
        if (!isMounted) return;
        const enrolled =
          canReadCourseContent &&
          !canUpdateCourse &&
          useStudentStore.getState().isCourseEnrolled(effectiveCourseId);
        let basicCourse: LearningCourse;
        if (effectiveLocalCourse?.id === effectiveCourseId)
          basicCourse = effectiveLocalCourse as LearningCourse;
        else if (enrolled && !isMetricsMode) {
          basicCourse = await getStudentProgram(effectiveCourseId, {
            cache: 'no-store',
          });
        } else {
          const own = canReadCourseContent
            ? await fetchMyCoursesPage({ page: 1, size: 100 }).catch(() => null)
            : null;
          const authored = own?.items.find(
            (item) => item.id === effectiveCourseId,
          );
          if (isCourseManagementMode || authored || canUpdateCourse) {
            const structure = choosingVersion
              ? await getCourseBasicInfo(effectiveCourseId, {
                  cache: 'no-store',
                })
              : requestedVersion
                ? await loadProgramModules(
                    await getCourseBasicInfo(
                      effectiveCourseId,
                      { cache: 'no-store' },
                      requestedVersion,
                    ),
                  )
                : await getCourseLearningStructure(effectiveCourseId, true);
            basicCourse = {
              ...authored,
              ...structure,
              creatorId:
                authored?.creatorId ??
                authored?.creator_id ??
                (authored ? currentUserId : undefined),
            };
          } else {
            const card = await publicCourseCard(effectiveCourseId);
            basicCourse = card;
          }
        }
        if (!isMounted) return;
        if (
          enrolled &&
          basicCourse.blocks.some(
            (block) =>
              !block.lessons?.length ||
              (isUuid(block.id) && !Array.isArray(block.assignmentTypes)),
          )
        )
          basicCourse = await loadProgramModules(basicCourse);
        if (isDeepLink && lessonId && isUuid(lessonId) && enrolled) {
          const target = findBlockByLesson(basicCourse, lessonId);
          if (target) {
            const detail = await getLessonById(lessonId, true);
            basicCourse = {
              ...basicCourse,
              blocks: basicCourse.blocks.map((block) =>
                block.id === target.id
                  ? {
                      ...block,
                      lessons: block.lessons.map((l) =>
                        l.id === lessonId ? { ...l, ...detail } : l,
                      ),
                    }
                  : block,
              ),
            };
          }
        }
        if (!isMounted) return;
        loadedCourseIdRef.current = loadKey;
        setCourse(basicCourse);
        setIsEnrolled(enrolled);
        const route = `${effectiveCourseId}:${blockId || ''}:${lessonId || ''}`;
        // A quick Back can return to the last completed route while the next
        // route is still loading. Its optimistic selection must be reset too.
        if (
          !isSameCourse ||
          loadedRouteRef.current !== route ||
          blockId ||
          lessonId
        ) {
          setSelectedModuleId(blockId ?? null);
          setSelectedLessonId(lessonId ?? null);
        }
        loadedRouteRef.current = route;
      } catch (loadError) {
        if (isMounted) {
          setError(errorText(loadError, 'Не удалось загрузить курс'));
        }
      } finally {
        if (isMounted) {
          setIsLoadingCourse(false);
        }
      }
    }

    void loadCourse();

    return () => {
      isMounted = false;
    };
  }, [
    blockId,
    programRevision,
    choosingVersion,
    requestedVersion,
    versionSearch,
    access.pending,
    access.failed,
    canUpdateCourse,
    canReadCourseContent,
    currentUserId,
    effectiveCourseId,
    isMetricsMode,
    isAssessmentMode,
    isCourseManagementMode,
    access.canReadReviews,
    lessonId,
    loadMyCourses,
    effectiveLocalCourse,
    refreshRevision,
  ]);

  useEffect(() => {
    if (
      isCourseManagementMode ||
      !canReadCourseContent ||
      !lessonContentTargetId
    ) {
      setContentBlocks([]);
      setContentLessonId(null);
      return;
    }

    let isMounted = true;
    // A direct lesson URL already identifies the theory resource. Do not wait
    // for every module, enrollment and lesson metadata before starting it.
    const contentLessonIdToLoad = lessonContentTargetId;

    async function loadLessonContent() {
      setIsLoadingLesson(true);
      setContentLessonId(null);
      setError(null);

      try {
        const lessonBlocks = await getLessonContentBlocks(
          contentLessonIdToLoad,
          true,
        );

        if (isMounted) {
          setContentBlocks(lessonBlocks);
          setContentLessonId(contentLessonIdToLoad);
        }
      } catch (loadError) {
        if (isMounted) {
          setError(errorText(loadError, 'Не удалось загрузить теорию урока'));
        }
      } finally {
        if (isMounted) {
          setIsLoadingLesson(false);
        }
      }
    }

    void loadLessonContent();

    return () => {
      isMounted = false;
    };
  }, [
    canReadCourseContent,
    isCourseManagementMode,
    lessonContentTargetId,
    refreshRevision,
  ]);

  const openCourseOverview = () => {
    if (!canNavigateCourseContent || !course) {
      return;
    }

    setSelectedModuleId(null);
    setSelectedLessonId(null);
    void navigate(
      isMetricsMode
        ? '/course/' + course.id + '/metrics'
        : '/course/' +
            course.id +
            (canUpdateCourse ? versionSearch : '?program=1'),
    );
  };

  const startLearning = () => {
    if (!canReadCourseContent || !course || progressPending) {
      return;
    }
    if (resumeLessonId) {
      if (resumeLessonId === lastLessonId && savedLessonTab) {
        setLessonActiveTab(`${scope}:${resumeLessonId}`, savedLessonTab);
      }
      void navigate(
        `/course/${course.id}/lesson/${resumeLessonId}` + versionSearch,
      );
      return;
    }
    if (isProgressTracked && progressError) {
      setError(
        'Не удалось восстановить прогресс курса. Попробуйте обновить страницу.',
      );
      return;
    }

    courseProgramRef.current?.scrollIntoView();
  };

  const openAssessment = (
    nextUnitType: AssessmentUnitType,
    nextUnitId: string,
    nextAssignmentType: 'TEST' | 'PRACTICE',
  ) => {
    if (!canNavigateCourseContent || !course) return;
    void navigate(
      `/course/${course.id}/assessment/${nextUnitType}/${encodeURIComponent(nextUnitId)}/${nextAssignmentType}`,
    );
  };

  const openBlock = async (blockId: string) => {
    if (!canNavigateCourseContent || !course) {
      return;
    }

    const fallbackBlock = course?.blocks.find((block) => block.id === blockId);
    setSelectedModuleId(blockId);
    setSelectedLessonId(null);
    setContentBlocks([]);
    setError(null);

    try {
      const nextBlock = isUuid(blockId)
        ? await getModuleById(blockId)
        : fallbackBlock;
      if (!nextBlock) {
        throw new Error('Модуль не найден');
      }
      setCourse((currentCourse) => {
        if (!currentCourse) return currentCourse;
        return {
          ...currentCourse,
          blocks: currentCourse.blocks.map((block) =>
            block.id === nextBlock.id ? { ...block, ...nextBlock } : block,
          ),
        };
      });
      void navigate(
        isMetricsMode
          ? `/course/${course.id}/metrics` + versionSearch
          : `/course/${course.id}/block/${nextBlock.id || blockId}` +
              versionSearch,
      );
    } catch (loadError) {
      setSelectedModuleId(fallbackBlock?.id ?? null);
      setError(errorText(loadError, 'Не удалось загрузить модуль'));
    }
  };

  const openLesson = async (nextLessonId: string) => {
    if (!canNavigateCourseContent || !course) {
      return;
    }

    const reason = locks.get(nextLessonId);
    if (reason) {
      setError(reason);
      return;
    }
    const fallbackBlock = findBlockByLesson(course, nextLessonId);
    setSelectedModuleId(fallbackBlock?.id ?? selectedModuleId);
    setSelectedLessonId(nextLessonId);
    setContentBlocks([]);
    setError(null);

    try {
      const fallbackLesson = fallbackBlock?.lessons.find(
        (lesson) => lesson.id === nextLessonId,
      );
      const nextLesson = isUuid(nextLessonId)
        ? await getLessonById(nextLessonId, true)
        : fallbackLesson;
      if (!nextLesson) {
        throw new Error('Урок не найден');
      }
      setCourse((currentCourse) => {
        if (!currentCourse) return currentCourse;
        return {
          ...currentCourse,
          blocks: currentCourse.blocks.map((block) => ({
            ...block,
            lessons: block.lessons.map((lesson) =>
              lesson.id === nextLesson.id
                ? { ...lesson, ...nextLesson }
                : lesson,
            ),
          })),
        };
      });
      void navigate(
        isMetricsMode
          ? `/course/${course.id}/metrics/lessons/${nextLessonId}` +
              versionSearch
          : `/course/${course.id}/lesson/${nextLessonId}` + versionSearch,
      );
    } catch (loadError) {
      setError(errorText(loadError, 'Не удалось загрузить урок'));
    }
  };

  // Из сводки: выбираем студента и открываем метрики первого урока курса.
  const openStudentMetrics = (userId: string) => {
    useCourseMetricsStore.getState().setSelectedStudent(userId);
    const firstLesson = (course?.blocks || []).flatMap(
      (block) => block.lessons || [],
    )[0];
    if (firstLesson) void openLesson(firstLesson.id);
  };

  const openCourseEditor = () => {
    if (course?.id && canUpdateCourse) {
      if (requestedVersion && course.status !== 'draft') {
        void navigate('/course/' + course.id + versionSearch);
        return;
      }
      void navigate(`/course/${course.id}/edit` + versionSearch);
    }
  };

  const openCourseMetrics = () => {
    if (course?.id && canUpdateCourse) {
      void navigate(`/course/${course.id}/metrics` + versionSearch);
    }
  };

  const openCourseAssignments = () => {
    if (course?.id && (canUpdateCourse || access.canReadReviews)) {
      void navigate(`/course/${course.id}/assignments` + versionSearch);
    }
  };

  const enrollToCourse = async () => {
    if (!course?.id || isCourseSigning) {
      return;
    }

    setEnrollmentError('');
    try {
      const student = await signCourse(course.id);
      const program = await loadProgramModules(
        await getStudentProgram(course.id),
      );
      setCourse((currentCourse) =>
        currentCourse
          ? {
              ...currentCourse,
              ...program,
              students: [...getCourseStudents(currentCourse), student],
            }
          : currentCourse,
      );
      setIsEnrolled(true);
    } catch (error) {
      setEnrollmentError(
        getErrorMessage(error, 'Не удалось записаться на курс.') ?? '',
      );
    }
  };

  const management =
    isUuid(effectiveCourseId) &&
    (canUpdateCourse || access.canReadReviews || access.canInvite);
  const autoStart =
    isProgressTracked &&
    mode === 'view' &&
    isEnrolled &&
    !management &&
    !blockId &&
    !lessonId &&
    !unitId &&
    query.get('program') !== '1' &&
    course?.id === effectiveCourseId &&
    !isLoadingCourse &&
    !access.pending &&
    !access.failed &&
    canViewCourseInfo &&
    canReadCourseContent &&
    !error;
  const available =
    autoStart &&
    currentProgressStructure &&
    !isProgressLoading &&
    !progressPending &&
    !progressError
      ? course?.blocks.flatMap((b) => b.lessons).filter((l) => !locks.has(l.id))
      : undefined;
  const target =
    available?.find((l) => l.id === resumeLessonId)?.id ?? available?.[0]?.id;
  useEffect(() => {
    if (!target) return;
    if (target === lastLessonId && savedLessonTab)
      setLessonActiveTab(scope + ':' + target, savedLessonTab);
    void navigate('/course/' + effectiveCourseId + '/lesson/' + target, {
      replace: true,
    });
  }, [
    target,
    scope,
    lastLessonId,
    savedLessonTab,
    setLessonActiveTab,
    navigate,
    effectiveCourseId,
  ]);
  if (
    autoStart &&
    (target ||
      isProgressLoading ||
      progressPending ||
      (!progressError && !currentProgressStructure && isProgressTracked))
  )
    return <p role="status">Открываем урок…</p>;
  if (access.pending) return <p role="status">Проверяем права на курс…</p>;
  if (access.failed)
    return (
      <p role="alert">Не удалось проверить права на курс. Обновите страницу.</p>
    );
  if (!canViewCourseInfo && !isCourseManagementMode) {
    return (
      <section className="container section course-viewer tw:flex tw:flex-col tw:gap-[24px] tw:relative tw:z-[1] tw:w-[min(1360px,_96vw)] tw:max-w-[100%] tw:mt-[64px] tw:m-[0_auto] tw:[--muted:#4f493f] tw:[--ink-accent:#564556] tw:[--glass-bg:rgba(250,_247,_241,_0.74)] tw:[--glass-bg-strong:rgba(252,_250,_246,_0.92)] tw:[--glass-blur:18px] tw:[--glass-backdrop:blur(var(--glass-blur))_saturate(140%)] tw:[--glass-fallback-bg:rgba(243,_239,_231,_0.94)] tw:no-backdrop-filter:[--glass-bg-strong:var(--glass-fallback-bg)] tw:transparency-reduce:[--glass-bg-strong:var(--glass-fallback-bg)] tw:max-760:[--glass-blur:12px] tw:no-backdrop-filter:[--glass-backdrop:none] tw:transparency-reduce:[--glass-backdrop:none] tw:min-1180:[&:has(.lesson-editor-block-row.has-ai)]:w-[min(1760px,_99vw)] tw:dark:[.page_&]:[--muted:#c4b9a7] tw:dark:[.page_&]:[--eyebrow:#a0c4ff] tw:dark:[.page_&]:[--ink-accent:#dfd2bf] tw:dark:[.page_&]:[--info-text:#b7ab99] tw:dark:[.page_&]:[--glass-bg:rgba(34,_34,_34,_0.74)] tw:dark:[.page_&]:[--glass-bg-strong:rgba(44,_44,_44,_0.92)] tw:dark:[.page_&]:[--glass-fallback-bg:rgba(31,_31,_31,_0.96)] tw:[&_.glass-card]:[background:var(--glass-bg)] tw:no-backdrop-filter:[&_.glass-card]:[background:var(--glass-fallback-bg)] tw:transparency-reduce:[&_.glass-card]:[background:var(--glass-fallback-bg)] tw:[&_.glass-card]:[backdrop-filter:var(--glass-backdrop)] tw:[&_.glass-card]:[-webkit-backdrop-filter:var(--glass-backdrop)] tw:[&_.glass-card::after]:[content:none]">
        <SectionTop label="Курс" title="Доступ ограничен" />
        <article className="glass-card course-viewer-error tw:border-(--glass-border) tw:border-solid tw:rounded-[22px] tw:relative tw:overflow-hidden tw:isolate tw:hover:border-(--glass-glow) tw:[background:var(--glass-tint)] tw:[border-width:1px] tw:[box-shadow:var(--glass-shadow),_var(--glass-inset)] tw:[backdrop-filter:blur(var(--glass-blur))] tw:[-webkit-backdrop-filter:blur(var(--glass-blur))] tw:[.course-viewer_&]:[background:var(--glass-bg)] tw:[.course-viewer_&]:[backdrop-filter:var(--glass-backdrop)] tw:[.course-viewer_&]:[-webkit-backdrop-filter:var(--glass-backdrop)] tw:dark:[*_&]:[background:rgba(89,_56,_16,_0.36)] tw:no-backdrop-filter:[.course-viewer_&]:[background:var(--glass-fallback-bg)] tw:transparency-reduce:[.course-viewer_&]:[background:var(--glass-fallback-bg)] tw:[:is(.course-details-view,.block-view,.practice-view)_&]:[background:var(--glass-bg)] tw:[:is(.course-details-view,.block-view,.practice-view)_&]:[backdrop-filter:var(--glass-backdrop)] tw:[:is(.course-details-view,.block-view,.practice-view)_&]:[-webkit-backdrop-filter:var(--glass-backdrop)] tw:[&::before]:absolute tw:[&::before]:inset-[0] tw:[&::before]:z-[0] tw:[&::before]:rounded-[inherit] tw:[&::before]:bg-(--glass-highlight) tw:[&::before]:[content:''] tw:[&::before]:[box-shadow:inset_0_0_20px_-5px_var(--glass-glow),_inset_0_1px_0_var(--glass-top-shine)] tw:[.course-viewer_&]:[&::after]:[content:none] tw:[:is(.course-details-view,.block-view,.practice-view,.lesson-view)_&]:[&::after]:[content:none] tw:[.course-viewer_&_.glass-card]:[background:var(--glass-bg-strong)] tw:[.lesson-view_&_.glass-card:not(.lesson-main-card)]:[background:var(--glass-bg-strong)] tw:[:is(.course-details-view,.block-view,.practice-view)_&_.glass-card]:[background:var(--glass-bg-strong)] tw:[.course-viewer_&_.glass-card]:[backdrop-filter:none] tw:[.lesson-view_&_.glass-card:not(.lesson-main-card)]:[backdrop-filter:none] tw:[:is(.course-details-view,.block-view,.practice-view)_&_.glass-card]:[backdrop-filter:none] tw:[.course-viewer_&_.glass-card]:[-webkit-backdrop-filter:none] tw:[.lesson-view_&_.glass-card:not(.lesson-main-card)]:[-webkit-backdrop-filter:none] tw:[:is(.course-details-view,.block-view,.practice-view)_&_.glass-card]:[-webkit-backdrop-filter:none] tw:[&_>_*]:relative tw:[&_>_*]:z-[1]">
          Курс недоступен для вашей роли. Обратитесь к администратору
          организации, чтобы получить доступ.
        </article>
      </section>
    );
  }

  if (isLoadingCourse) {
    return (
      <section className="container section course-viewer tw:flex tw:flex-col tw:gap-[24px] tw:relative tw:z-[1] tw:w-[min(1360px,_96vw)] tw:max-w-[100%] tw:mt-[64px] tw:m-[0_auto] tw:[--muted:#4f493f] tw:[--ink-accent:#564556] tw:[--glass-bg:rgba(250,_247,_241,_0.74)] tw:[--glass-bg-strong:rgba(252,_250,_246,_0.92)] tw:[--glass-blur:18px] tw:[--glass-backdrop:blur(var(--glass-blur))_saturate(140%)] tw:[--glass-fallback-bg:rgba(243,_239,_231,_0.94)] tw:dark:[--muted:#c4b9a7] tw:dark:[--eyebrow:#a0c4ff] tw:dark:[--ink-accent:#dfd2bf] tw:dark:[--info-text:#b7ab99] tw:dark:[--glass-bg:rgba(34,_34,_34,_0.74)] tw:no-backdrop-filter:[--glass-bg-strong:var(--glass-fallback-bg)] tw:transparency-reduce:[--glass-bg-strong:var(--glass-fallback-bg)] tw:dark:[--glass-bg-strong:rgba(44,_44,_44,_0.92)] tw:max-760:[--glass-blur:12px] tw:no-backdrop-filter:[--glass-backdrop:none] tw:transparency-reduce:[--glass-backdrop:none] tw:dark:[--glass-fallback-bg:rgba(31,_31,_31,_0.96)] tw:min-1180:[&:has(.lesson-editor-block-row.has-ai)]:w-[min(1760px,_99vw)] tw:dark:no-backdrop-filter:[--glass-bg-strong:rgba(44,_44,_44,_0.92)] tw:dark:transparency-reduce:[--glass-bg-strong:rgba(44,_44,_44,_0.92)] tw:[&_.glass-card]:[background:var(--glass-bg)] tw:no-backdrop-filter:[&_.glass-card]:[background:var(--glass-fallback-bg)] tw:transparency-reduce:[&_.glass-card]:[background:var(--glass-fallback-bg)] tw:[&_.glass-card]:[backdrop-filter:var(--glass-backdrop)] tw:[&_.glass-card]:[-webkit-backdrop-filter:var(--glass-backdrop)] tw:[&_.glass-card::after]:[content:none]">
        <article className="glass-card course-viewer-loading-card tw:border-solid tw:border-(--glass-border) tw:rounded-[22px] tw:relative tw:overflow-hidden tw:isolate tw:[border-width:1px] tw:hover:border-(--glass-glow) tw:[background:var(--glass-bg)] tw:[box-shadow:var(--glass-shadow),_var(--glass-inset)] tw:[backdrop-filter:var(--glass-backdrop)] tw:[-webkit-backdrop-filter:var(--glass-backdrop)] tw:no-backdrop-filter:[background:var(--glass-fallback-bg)] tw:transparency-reduce:[background:var(--glass-fallback-bg)] tw:[:is(.course-details-view,.block-view,.practice-view)_&]:[background:var(--glass-bg)] tw:[:is(.course-details-view,.block-view,.practice-view)_&]:[backdrop-filter:var(--glass-backdrop)] tw:[:is(.course-details-view,.block-view,.practice-view)_&]:[-webkit-backdrop-filter:var(--glass-backdrop)] tw:[&::before]:absolute tw:[&::before]:inset-[0] tw:[&::before]:z-[0] tw:[&::before]:rounded-[inherit] tw:[&::before]:bg-(--glass-highlight) tw:[&::before]:[content:''] tw:[&::before]:[box-shadow:inset_0_0_20px_-5px_var(--glass-glow),_inset_0_1px_0_var(--glass-top-shine)] tw:[&::after]:[content:none] tw:[:is(.course-details-view,.block-view,.practice-view,.lesson-view)_&]:[&::after]:[content:none] tw:[.course-viewer_&_.glass-card]:[background:var(--glass-bg-strong)] tw:[.lesson-view_&_.glass-card:not(.lesson-main-card)]:[background:var(--glass-bg-strong)] tw:[:is(.course-details-view,.block-view,.practice-view)_&_.glass-card]:[background:var(--glass-bg-strong)] tw:[.course-viewer_&_.glass-card]:[backdrop-filter:none] tw:[.lesson-view_&_.glass-card:not(.lesson-main-card)]:[backdrop-filter:none] tw:[:is(.course-details-view,.block-view,.practice-view)_&_.glass-card]:[backdrop-filter:none] tw:[.course-viewer_&_.glass-card]:[-webkit-backdrop-filter:none] tw:[.lesson-view_&_.glass-card:not(.lesson-main-card)]:[-webkit-backdrop-filter:none] tw:[:is(.course-details-view,.block-view,.practice-view)_&_.glass-card]:[-webkit-backdrop-filter:none] tw:[&_>_*]:relative tw:[&_>_*]:z-[1]">
          <p className="course-viewer-muted tw:text-(--muted) tw:leading-[1.72] tw:m-[10px_0_0] tw:text-[1rem] tw:tracking-[0.012em]">
            Загружаем курс...
          </p>
        </article>
      </section>
    );
  }

  if (error && !course) {
    return (
      <section className="container section course-viewer tw:flex tw:flex-col tw:gap-[24px] tw:relative tw:z-[1] tw:w-[min(1360px,_96vw)] tw:max-w-[100%] tw:mt-[64px] tw:m-[0_auto] tw:[--muted:#4f493f] tw:[--ink-accent:#564556] tw:[--glass-bg:rgba(250,_247,_241,_0.74)] tw:[--glass-bg-strong:rgba(252,_250,_246,_0.92)] tw:[--glass-blur:18px] tw:[--glass-backdrop:blur(var(--glass-blur))_saturate(140%)] tw:[--glass-fallback-bg:rgba(243,_239,_231,_0.94)] tw:no-backdrop-filter:[--glass-bg-strong:var(--glass-fallback-bg)] tw:transparency-reduce:[--glass-bg-strong:var(--glass-fallback-bg)] tw:max-760:[--glass-blur:12px] tw:no-backdrop-filter:[--glass-backdrop:none] tw:transparency-reduce:[--glass-backdrop:none] tw:min-1180:[&:has(.lesson-editor-block-row.has-ai)]:w-[min(1760px,_99vw)] tw:dark:[.page_&]:[--muted:#c4b9a7] tw:dark:[.page_&]:[--eyebrow:#a0c4ff] tw:dark:[.page_&]:[--ink-accent:#dfd2bf] tw:dark:[.page_&]:[--info-text:#b7ab99] tw:dark:[.page_&]:[--glass-bg:rgba(34,_34,_34,_0.74)] tw:dark:[.page_&]:[--glass-bg-strong:rgba(44,_44,_44,_0.92)] tw:dark:[.page_&]:[--glass-fallback-bg:rgba(31,_31,_31,_0.96)] tw:[&_.glass-card]:[background:var(--glass-bg)] tw:no-backdrop-filter:[&_.glass-card]:[background:var(--glass-fallback-bg)] tw:transparency-reduce:[&_.glass-card]:[background:var(--glass-fallback-bg)] tw:[&_.glass-card]:[backdrop-filter:var(--glass-backdrop)] tw:[&_.glass-card]:[-webkit-backdrop-filter:var(--glass-backdrop)] tw:[&_.glass-card::after]:[content:none]">
        <article className="glass-card course-viewer-error tw:border-(--glass-border) tw:border-solid tw:rounded-[22px] tw:relative tw:overflow-hidden tw:isolate tw:hover:border-(--glass-glow) tw:[background:var(--glass-tint)] tw:[border-width:1px] tw:[box-shadow:var(--glass-shadow),_var(--glass-inset)] tw:[backdrop-filter:blur(var(--glass-blur))] tw:[-webkit-backdrop-filter:blur(var(--glass-blur))] tw:[.course-viewer_&]:[background:var(--glass-bg)] tw:[.course-viewer_&]:[backdrop-filter:var(--glass-backdrop)] tw:[.course-viewer_&]:[-webkit-backdrop-filter:var(--glass-backdrop)] tw:dark:[*_&]:[background:rgba(89,_56,_16,_0.36)] tw:no-backdrop-filter:[.course-viewer_&]:[background:var(--glass-fallback-bg)] tw:transparency-reduce:[.course-viewer_&]:[background:var(--glass-fallback-bg)] tw:[:is(.course-details-view,.block-view,.practice-view)_&]:[background:var(--glass-bg)] tw:[:is(.course-details-view,.block-view,.practice-view)_&]:[backdrop-filter:var(--glass-backdrop)] tw:[:is(.course-details-view,.block-view,.practice-view)_&]:[-webkit-backdrop-filter:var(--glass-backdrop)] tw:[&::before]:absolute tw:[&::before]:inset-[0] tw:[&::before]:z-[0] tw:[&::before]:rounded-[inherit] tw:[&::before]:bg-(--glass-highlight) tw:[&::before]:[content:''] tw:[&::before]:[box-shadow:inset_0_0_20px_-5px_var(--glass-glow),_inset_0_1px_0_var(--glass-top-shine)] tw:[.course-viewer_&]:[&::after]:[content:none] tw:[:is(.course-details-view,.block-view,.practice-view,.lesson-view)_&]:[&::after]:[content:none] tw:[.course-viewer_&_.glass-card]:[background:var(--glass-bg-strong)] tw:[.lesson-view_&_.glass-card:not(.lesson-main-card)]:[background:var(--glass-bg-strong)] tw:[:is(.course-details-view,.block-view,.practice-view)_&_.glass-card]:[background:var(--glass-bg-strong)] tw:[.course-viewer_&_.glass-card]:[backdrop-filter:none] tw:[.lesson-view_&_.glass-card:not(.lesson-main-card)]:[backdrop-filter:none] tw:[:is(.course-details-view,.block-view,.practice-view)_&_.glass-card]:[backdrop-filter:none] tw:[.course-viewer_&_.glass-card]:[-webkit-backdrop-filter:none] tw:[.lesson-view_&_.glass-card:not(.lesson-main-card)]:[-webkit-backdrop-filter:none] tw:[:is(.course-details-view,.block-view,.practice-view)_&_.glass-card]:[-webkit-backdrop-filter:none] tw:[&_>_*]:relative tw:[&_>_*]:z-[1]">
          <h1>Не удалось открыть курс</h1>
          <p>{error}</p>
        </article>
      </section>
    );
  }

  if (
    (isMetricsMode && !canUpdateCourse) ||
    (isAssessmentMode && !canUpdateCourse && !access.canReadReviews)
  ) {
    return (
      <>
        <Breadcrumbs
          selectedCourse={course}
          selectedBlock={selectedBlock}
          selectedLesson={selectedLesson}
        />
        <section className="container section course-viewer course-enrollment-view tw:relative tw:z-[1] tw:flex tw:w-full tw:min-w-0 tw:flex-col tw:gap-[24px] tw:rounded-[24px] tw:border tw:border-solid tw:border-(--glass-border) tw:bg-(--panel-bg) tw:p-[28px] tw:max-760:p-[20px]">
          <SectionTop
            label={isMetricsMode ? 'Статистика курса' : 'Задания курса'}
            title="Доступ ограничен"
          />
          <article className="glass-card course-viewer-error tw:border-(--glass-border) tw:border-solid tw:rounded-[22px] tw:relative tw:overflow-hidden tw:isolate tw:hover:border-(--glass-glow) tw:[background:var(--glass-tint)] tw:[border-width:1px] tw:[box-shadow:var(--glass-shadow),_var(--glass-inset)] tw:[backdrop-filter:blur(var(--glass-blur))] tw:[-webkit-backdrop-filter:blur(var(--glass-blur))] tw:[.course-viewer_&]:[background:var(--glass-bg)] tw:[.course-viewer_&]:[backdrop-filter:var(--glass-backdrop)] tw:[.course-viewer_&]:[-webkit-backdrop-filter:var(--glass-backdrop)] tw:dark:[*_&]:[background:rgba(89,_56,_16,_0.36)] tw:no-backdrop-filter:[.course-viewer_&]:[background:var(--glass-fallback-bg)] tw:transparency-reduce:[.course-viewer_&]:[background:var(--glass-fallback-bg)] tw:[:is(.course-details-view,.block-view,.practice-view)_&]:[background:var(--glass-bg)] tw:[:is(.course-details-view,.block-view,.practice-view)_&]:[backdrop-filter:var(--glass-backdrop)] tw:[:is(.course-details-view,.block-view,.practice-view)_&]:[-webkit-backdrop-filter:var(--glass-backdrop)] tw:[&::before]:absolute tw:[&::before]:inset-[0] tw:[&::before]:z-[0] tw:[&::before]:rounded-[inherit] tw:[&::before]:bg-(--glass-highlight) tw:[&::before]:[content:''] tw:[&::before]:[box-shadow:inset_0_0_20px_-5px_var(--glass-glow),_inset_0_1px_0_var(--glass-top-shine)] tw:[.course-viewer_&]:[&::after]:[content:none] tw:[:is(.course-details-view,.block-view,.practice-view,.lesson-view)_&]:[&::after]:[content:none] tw:[.course-viewer_&_.glass-card]:[background:var(--glass-bg-strong)] tw:[.lesson-view_&_.glass-card:not(.lesson-main-card)]:[background:var(--glass-bg-strong)] tw:[:is(.course-details-view,.block-view,.practice-view)_&_.glass-card]:[background:var(--glass-bg-strong)] tw:[.course-viewer_&_.glass-card]:[backdrop-filter:none] tw:[.lesson-view_&_.glass-card:not(.lesson-main-card)]:[backdrop-filter:none] tw:[:is(.course-details-view,.block-view,.practice-view)_&_.glass-card]:[backdrop-filter:none] tw:[.course-viewer_&_.glass-card]:[-webkit-backdrop-filter:none] tw:[.lesson-view_&_.glass-card:not(.lesson-main-card)]:[-webkit-backdrop-filter:none] tw:[:is(.course-details-view,.block-view,.practice-view)_&_.glass-card]:[-webkit-backdrop-filter:none] tw:[&_>_*]:relative tw:[&_>_*]:z-[1]">
            Для просмотра статистики нужны права управления курсом.
          </article>
        </section>
      </>
    );
  }

  if (!course) return null;
  const workspaceProps = {
    course,
    canEdit: canUpdateCourse,
    canReview: access.canReadReviews,
    invite: renderInvite(true),
    metrics: openCourseMetrics,
    refresh: () => refreshProgram((n) => n + 1),
  };
  if (
    mode === 'view' &&
    management &&
    !blockId &&
    !lessonId &&
    !unitId &&
    query.get('program') !== '1' &&
    course.id === effectiveCourseId
  ) {
    return (
      <section className="container section tw:grid tw:gap-6">
        <Breadcrumbs selectedCourse={course} />
        {error && <p role="alert">{error}</p>}
        <CourseWorkspace key={scope + course.id} {...workspaceProps} />
      </section>
    );
  }
  if (isAssessmentMode) {
    const activeAssessmentSection =
      !canUpdateCourse ||
      (assessmentSection === 'reviews' && access.canReadReviews)
        ? 'reviews'
        : assessmentSection === 'settings'
          ? 'settings'
          : 'bank';
    const assessmentUnitNames: Record<string, string> = {};
    if (course.versionId) assessmentUnitNames[course.versionId] = 'Весь курс';
    for (const [index, block] of course.blocks.entries()) {
      assessmentUnitNames[block.id] =
        `Модуль ${String(index + 1).padStart(2, '0')} · ${block.title}`;
      for (const lesson of block.lessons)
        assessmentUnitNames[lesson.id] = `${block.title} · ${lesson.title}`;
    }
    const evaluationPolicy = toText(
      course.assignmentSettings?.evaluationPolicy ??
        course.assignmentSettings?.evaluation_policy,
    );
    return (
      <section className="container section tw:grid tw:gap-6">
        <Breadcrumbs selectedCourse={course} />
        <CourseWorkspace
          key={scope + course.id + activeAssessmentSection}
          {...workspaceProps}
        >
          <div className="tw:min-w-0">
            {activeAssessmentSection === 'bank' && canUpdateCourse && (
              <AssessmentBank course={course} />
            )}
            {activeAssessmentSection === 'reviews' && access.canReadReviews && (
              <ReviewQueue
                key={course.id}
                courseId={course.id}
                allowGrade={access.canReview}
                unitNames={assessmentUnitNames}
                evaluationPolicy={evaluationPolicy}
                evaluationPolicyVersionId={course.versionId ?? ''}
              />
            )}
            {activeAssessmentSection === 'settings' &&
              canUpdateCourse &&
              course.versionId && (
                <AssignmentSettingsPanel courseVersionId={course.versionId} />
              )}
          </div>
        </CourseWorkspace>
      </section>
    );
  }
  if (!isMetricsMode && !canReadCourseContent) {
    return (
      <>
        <Breadcrumbs
          selectedCourse={course}
          selectedBlock={selectedBlock}
          selectedLesson={selectedLesson}
        />
        <section className="container section course-viewer course-enrollment-view tw:relative tw:z-[1] tw:flex tw:w-full tw:min-w-0 tw:flex-col tw:gap-[24px] tw:rounded-[24px] tw:border tw:border-solid tw:border-(--glass-border) tw:bg-(--panel-bg) tw:p-[28px] tw:max-760:p-[20px]">
          {error && (
            <article
              className="glass-card course-viewer-error tw:border-(--glass-border) tw:border-solid tw:rounded-[22px] tw:relative tw:overflow-hidden tw:isolate tw:hover:border-(--glass-glow) tw:[background:var(--glass-tint)] tw:[border-width:1px] tw:[box-shadow:var(--glass-shadow),_var(--glass-inset)] tw:[backdrop-filter:blur(var(--glass-blur))] tw:[-webkit-backdrop-filter:blur(var(--glass-blur))] tw:[.course-viewer_&]:[background:var(--glass-bg)] tw:[.course-viewer_&]:[backdrop-filter:var(--glass-backdrop)] tw:[.course-viewer_&]:[-webkit-backdrop-filter:var(--glass-backdrop)] tw:dark:[*_&]:[background:rgba(89,_56,_16,_0.36)] tw:no-backdrop-filter:[.course-viewer_&]:[background:var(--glass-fallback-bg)] tw:transparency-reduce:[.course-viewer_&]:[background:var(--glass-fallback-bg)] tw:[:is(.course-details-view,.block-view,.practice-view)_&]:[background:var(--glass-bg)] tw:[:is(.course-details-view,.block-view,.practice-view)_&]:[backdrop-filter:var(--glass-backdrop)] tw:[:is(.course-details-view,.block-view,.practice-view)_&]:[-webkit-backdrop-filter:var(--glass-backdrop)] tw:[&::before]:absolute tw:[&::before]:inset-[0] tw:[&::before]:z-[0] tw:[&::before]:rounded-[inherit] tw:[&::before]:bg-(--glass-highlight) tw:[&::before]:[content:''] tw:[&::before]:[box-shadow:inset_0_0_20px_-5px_var(--glass-glow),_inset_0_1px_0_var(--glass-top-shine)] tw:[.course-viewer_&]:[&::after]:[content:none] tw:[:is(.course-details-view,.block-view,.practice-view,.lesson-view)_&]:[&::after]:[content:none] tw:[.course-viewer_&_.glass-card]:[background:var(--glass-bg-strong)] tw:[.lesson-view_&_.glass-card:not(.lesson-main-card)]:[background:var(--glass-bg-strong)] tw:[:is(.course-details-view,.block-view,.practice-view)_&_.glass-card]:[background:var(--glass-bg-strong)] tw:[.course-viewer_&_.glass-card]:[backdrop-filter:none] tw:[.lesson-view_&_.glass-card:not(.lesson-main-card)]:[backdrop-filter:none] tw:[:is(.course-details-view,.block-view,.practice-view)_&_.glass-card]:[backdrop-filter:none] tw:[.course-viewer_&_.glass-card]:[-webkit-backdrop-filter:none] tw:[.lesson-view_&_.glass-card:not(.lesson-main-card)]:[-webkit-backdrop-filter:none] tw:[:is(.course-details-view,.block-view,.practice-view)_&_.glass-card]:[-webkit-backdrop-filter:none] tw:[&_>_*]:relative tw:[&_>_*]:z-[1]"
              role="alert"
            >
              {error}
            </article>
          )}
          <CourseBasicInfo course={course} />
          <article className="glass-card locked-course-card generated-course-enroll-card tw:border-(--glass-border) tw:items-center tw:grid tw:grid-cols-[minmax(0,_1fr)_auto] tw:gap-[16px] tw:overflow-hidden tw:p-[18px_22px] tw:border-solid tw:rounded-[22px] tw:relative tw:isolate tw:hover:border-(--glass-glow) tw:[background:var(--glass-bg)] tw:max-980:items-stretch tw:max-980:grid-cols-[1fr] tw:max-980:flex-col tw:[border-width:1px] tw:[box-shadow:var(--glass-shadow),_var(--glass-inset)] tw:[backdrop-filter:var(--glass-backdrop)] tw:[-webkit-backdrop-filter:var(--glass-backdrop)] tw:no-backdrop-filter:[background:var(--glass-fallback-bg)] tw:transparency-reduce:[background:var(--glass-fallback-bg)] tw:[:is(.course-details-view,.block-view,.practice-view)_&]:[background:var(--glass-bg)] tw:[:is(.course-details-view,.block-view,.practice-view)_&]:[backdrop-filter:var(--glass-backdrop)] tw:[:is(.course-details-view,.block-view,.practice-view)_&]:[-webkit-backdrop-filter:var(--glass-backdrop)] tw:[&::before]:absolute tw:[&::before]:inset-[0] tw:[&::before]:z-[0] tw:[&::before]:rounded-[inherit] tw:[&::before]:bg-(--glass-highlight) tw:[&::before]:[content:''] tw:[&::before]:[box-shadow:inset_0_0_20px_-5px_var(--glass-glow),_inset_0_1px_0_var(--glass-top-shine)] tw:[&::after]:[content:none] tw:[:is(.course-details-view,.block-view,.practice-view,.lesson-view)_&]:[&::after]:[content:none] tw:[.course-viewer_&_.glass-card]:[background:var(--glass-bg-strong)] tw:[.lesson-view_&_.glass-card:not(.lesson-main-card)]:[background:var(--glass-bg-strong)] tw:[:is(.course-details-view,.block-view,.practice-view)_&_.glass-card]:[background:var(--glass-bg-strong)] tw:[.course-viewer_&_.glass-card]:[backdrop-filter:none] tw:[.lesson-view_&_.glass-card:not(.lesson-main-card)]:[backdrop-filter:none] tw:[:is(.course-details-view,.block-view,.practice-view)_&_.glass-card]:[backdrop-filter:none] tw:[.course-viewer_&_.glass-card]:[-webkit-backdrop-filter:none] tw:[.lesson-view_&_.glass-card:not(.lesson-main-card)]:[-webkit-backdrop-filter:none] tw:[:is(.course-details-view,.block-view,.practice-view)_&_.glass-card]:[-webkit-backdrop-filter:none] tw:[&_.btn]:max-w-[100%] tw:[&_.btn]:min-w-[0] tw:[&_.btn]:flex-[0_1_auto] tw:[&_.btn]:whitespace-normal tw:[&_>_*]:relative tw:[&_>_*]:z-[1]">
            <div className="tw:[&:not(.generated-course-actions)]:min-w-[0]">
              <h2 className="tw:max-w-[100%] tw:wrap-anywhere tw:text-[clamp(1.42rem,_2.4vw,_2rem)] tw:leading-[1.28] tw:tracking-[-0.016em]">
                Прохождение курса недоступно
              </h2>
              <p className="tw:mt-[8px] tw:m-[0] tw:max-w-[100%] tw:wrap-anywhere tw:text-(--muted) tw:text-[1rem] tw:leading-[1.72] tw:tracking-[0.012em]">
                {isAuthenticated
                  ? 'Вы можете смотреть информацию о курсе. Для доступа к урокам, заданиям и ИИ-помощнику нужны дополнительные права.'
                  : 'Войдите, чтобы начать обучение.'}
              </p>
            </div>
            {(!isAuthenticated || canUpdateCourse || access.canReadReviews) && (
              <div className="generated-course-actions tw:flex tw:flex-wrap tw:gap-[10px] tw:justify-end tw:max-w-[100%] tw:min-w-[0] tw:max-980:justify-start">
                {!isAuthenticated && (
                  <button
                    type="button"
                    className="btn btn-solid tw:p-[12px_20px] tw:inline-flex tw:items-center tw:justify-center tw:rounded-[999px] tw:border-solid tw:border-(--cta) tw:font-[700] tw:tracking-[0.01em] tw:text-(--text-solid) tw:[.generated-course-enroll-card_&]:whitespace-normal tw:[.generated-course-enroll-card_&]:min-w-[0] tw:[.generated-course-enroll-card_&]:flex-[0_1_auto] tw:[.generated-course-enroll-card_&]:max-w-[100%] tw:[text-decoration:none] tw:[border-width:1px] tw:[transition:transform_0.18s_ease,_background_0.18s_ease] tw:[background:var(--cta)] tw:hover:[transform:translateY(-1px)]"
                    onClick={() =>
                      navigate(
                        `/login?redirect=${encodeURIComponent(`/course/${course.id}`)}`,
                      )
                    }
                  >
                    Войти
                  </button>
                )}
                {canUpdateCourse && (
                  <>
                    <button
                      type="button"
                      className="btn btn-outline tw:p-[12px_20px] tw:inline-flex tw:items-center tw:justify-center tw:rounded-[999px] tw:border-solid tw:border-[rgba(var(--accent-rgb),_0.78)] tw:font-[700] tw:tracking-[0.01em] tw:text-(--ink-accent) tw:[.generated-course-enroll-card_&]:whitespace-normal tw:[.generated-course-enroll-card_&]:min-w-[0] tw:[.generated-course-enroll-card_&]:flex-[0_1_auto] tw:[.generated-course-enroll-card_&]:max-w-[100%] tw:[text-decoration:none] tw:[border-width:1px] tw:[transition:transform_0.18s_ease,_background_0.18s_ease] tw:[background:rgba(var(--accent-rgb),_0.14)] tw:[backdrop-filter:blur(24px)_saturate(145%)] tw:[-webkit-backdrop-filter:blur(24px)_saturate(145%)] tw:[box-shadow:var(--glass-inset),_0_8px_18px_rgba(79,_67,_48,_0.06)] tw:hover:[transform:translateY(-1px)]"
                      onClick={openCourseEditor}
                    >
                      Редактировать курс
                    </button>
                    <button
                      type="button"
                      className="btn btn-solid tw:p-[12px_20px] tw:inline-flex tw:items-center tw:justify-center tw:rounded-[999px] tw:border-solid tw:border-(--cta) tw:font-[700] tw:tracking-[0.01em] tw:text-(--text-solid) tw:[.generated-course-enroll-card_&]:whitespace-normal tw:[.generated-course-enroll-card_&]:min-w-[0] tw:[.generated-course-enroll-card_&]:flex-[0_1_auto] tw:[.generated-course-enroll-card_&]:max-w-[100%] tw:[text-decoration:none] tw:[border-width:1px] tw:[transition:transform_0.18s_ease,_background_0.18s_ease] tw:[background:var(--cta)] tw:hover:[transform:translateY(-1px)]"
                      onClick={openCourseMetrics}
                    >
                      Открыть статистику
                    </button>
                  </>
                )}
                {(canUpdateCourse || access.canReadReviews) && (
                  <button
                    type="button"
                    className="btn btn-outline tw:min-w-[0] tw:max-w-[100%] tw:whitespace-normal tw:rounded-[999px] tw:border tw:border-solid tw:border-[rgba(var(--accent-rgb),_0.78)] tw:px-[20px] tw:py-[12px] tw:font-[700] tw:text-(--ink-accent)"
                    onClick={openCourseAssignments}
                  >
                    Задания курса
                  </button>
                )}
              </div>
            )}
          </article>
        </section>
      </>
    );
  }

  if (!isMetricsMode && !isEnrolled && !canViewWithoutEnrollment) {
    return (
      <>
        <Breadcrumbs
          selectedCourse={course}
          selectedBlock={selectedBlock}
          selectedLesson={selectedLesson}
        />
        <section className="container section course-viewer course-enrollment-view tw:relative tw:z-[1] tw:flex tw:w-full tw:min-w-0 tw:flex-col tw:gap-[24px] tw:rounded-[24px] tw:border tw:border-solid tw:border-(--glass-border) tw:bg-(--panel-bg) tw:p-[28px] tw:max-760:p-[20px]">
          {error && (
            <article
              className="glass-card course-viewer-error tw:border-(--glass-border) tw:border-solid tw:rounded-[22px] tw:relative tw:overflow-hidden tw:isolate tw:hover:border-(--glass-glow) tw:[background:var(--glass-tint)] tw:[border-width:1px] tw:[box-shadow:var(--glass-shadow),_var(--glass-inset)] tw:[backdrop-filter:blur(var(--glass-blur))] tw:[-webkit-backdrop-filter:blur(var(--glass-blur))] tw:[.course-viewer_&]:[background:var(--glass-bg)] tw:[.course-viewer_&]:[backdrop-filter:var(--glass-backdrop)] tw:[.course-viewer_&]:[-webkit-backdrop-filter:var(--glass-backdrop)] tw:dark:[*_&]:[background:rgba(89,_56,_16,_0.36)] tw:no-backdrop-filter:[.course-viewer_&]:[background:var(--glass-fallback-bg)] tw:transparency-reduce:[.course-viewer_&]:[background:var(--glass-fallback-bg)] tw:[:is(.course-details-view,.block-view,.practice-view)_&]:[background:var(--glass-bg)] tw:[:is(.course-details-view,.block-view,.practice-view)_&]:[backdrop-filter:var(--glass-backdrop)] tw:[:is(.course-details-view,.block-view,.practice-view)_&]:[-webkit-backdrop-filter:var(--glass-backdrop)] tw:[&::before]:absolute tw:[&::before]:inset-[0] tw:[&::before]:z-[0] tw:[&::before]:rounded-[inherit] tw:[&::before]:bg-(--glass-highlight) tw:[&::before]:[content:''] tw:[&::before]:[box-shadow:inset_0_0_20px_-5px_var(--glass-glow),_inset_0_1px_0_var(--glass-top-shine)] tw:[.course-viewer_&]:[&::after]:[content:none] tw:[:is(.course-details-view,.block-view,.practice-view,.lesson-view)_&]:[&::after]:[content:none] tw:[.course-viewer_&_.glass-card]:[background:var(--glass-bg-strong)] tw:[.lesson-view_&_.glass-card:not(.lesson-main-card)]:[background:var(--glass-bg-strong)] tw:[:is(.course-details-view,.block-view,.practice-view)_&_.glass-card]:[background:var(--glass-bg-strong)] tw:[.course-viewer_&_.glass-card]:[backdrop-filter:none] tw:[.lesson-view_&_.glass-card:not(.lesson-main-card)]:[backdrop-filter:none] tw:[:is(.course-details-view,.block-view,.practice-view)_&_.glass-card]:[backdrop-filter:none] tw:[.course-viewer_&_.glass-card]:[-webkit-backdrop-filter:none] tw:[.lesson-view_&_.glass-card:not(.lesson-main-card)]:[-webkit-backdrop-filter:none] tw:[:is(.course-details-view,.block-view,.practice-view)_&_.glass-card]:[-webkit-backdrop-filter:none] tw:[&_>_*]:relative tw:[&_>_*]:z-[1]"
              role="alert"
            >
              {error}
            </article>
          )}
          <CourseBasicInfo course={course} />
          <article className="glass-card locked-course-card generated-course-enroll-card tw:border-(--glass-border) tw:items-center tw:grid tw:grid-cols-[minmax(0,_1fr)_auto] tw:gap-[16px] tw:overflow-hidden tw:p-[18px_22px] tw:border-solid tw:rounded-[22px] tw:relative tw:isolate tw:hover:border-(--glass-glow) tw:[background:var(--glass-bg)] tw:max-980:items-stretch tw:max-980:grid-cols-[1fr] tw:max-980:flex-col tw:[border-width:1px] tw:[box-shadow:var(--glass-shadow),_var(--glass-inset)] tw:[backdrop-filter:var(--glass-backdrop)] tw:[-webkit-backdrop-filter:var(--glass-backdrop)] tw:no-backdrop-filter:[background:var(--glass-fallback-bg)] tw:transparency-reduce:[background:var(--glass-fallback-bg)] tw:[:is(.course-details-view,.block-view,.practice-view)_&]:[background:var(--glass-bg)] tw:[:is(.course-details-view,.block-view,.practice-view)_&]:[backdrop-filter:var(--glass-backdrop)] tw:[:is(.course-details-view,.block-view,.practice-view)_&]:[-webkit-backdrop-filter:var(--glass-backdrop)] tw:[&::before]:absolute tw:[&::before]:inset-[0] tw:[&::before]:z-[0] tw:[&::before]:rounded-[inherit] tw:[&::before]:bg-(--glass-highlight) tw:[&::before]:[content:''] tw:[&::before]:[box-shadow:inset_0_0_20px_-5px_var(--glass-glow),_inset_0_1px_0_var(--glass-top-shine)] tw:[&::after]:[content:none] tw:[:is(.course-details-view,.block-view,.practice-view,.lesson-view)_&]:[&::after]:[content:none] tw:[.course-viewer_&_.glass-card]:[background:var(--glass-bg-strong)] tw:[.lesson-view_&_.glass-card:not(.lesson-main-card)]:[background:var(--glass-bg-strong)] tw:[:is(.course-details-view,.block-view,.practice-view)_&_.glass-card]:[background:var(--glass-bg-strong)] tw:[.course-viewer_&_.glass-card]:[backdrop-filter:none] tw:[.lesson-view_&_.glass-card:not(.lesson-main-card)]:[backdrop-filter:none] tw:[:is(.course-details-view,.block-view,.practice-view)_&_.glass-card]:[backdrop-filter:none] tw:[.course-viewer_&_.glass-card]:[-webkit-backdrop-filter:none] tw:[.lesson-view_&_.glass-card:not(.lesson-main-card)]:[-webkit-backdrop-filter:none] tw:[:is(.course-details-view,.block-view,.practice-view)_&_.glass-card]:[-webkit-backdrop-filter:none] tw:[&_.btn]:max-w-[100%] tw:[&_.btn]:min-w-[0] tw:[&_.btn]:flex-[0_1_auto] tw:[&_.btn]:whitespace-normal tw:[&_>_*]:relative tw:[&_>_*]:z-[1]">
            <div className="tw:[&:not(.generated-course-actions)]:min-w-[0]">
              <h2 className="tw:max-w-[100%] tw:wrap-anywhere tw:text-[clamp(1.42rem,_2.4vw,_2rem)] tw:leading-[1.28] tw:tracking-[-0.016em]">
                Содержимое курса закрыто
              </h2>
              <p className="tw:mt-[8px] tw:m-[0] tw:max-w-[100%] tw:wrap-anywhere tw:text-(--muted) tw:text-[1rem] tw:leading-[1.72] tw:tracking-[0.012em]">
                Запишитесь на курс, чтобы открыть уроки, задания и ИИ-помощника.
              </p>
            </div>
            <div className="generated-course-actions generated-course-edit-actions tw:flex tw:flex-wrap tw:gap-[10px] tw:justify-end tw:max-w-[100%] tw:min-w-[0] tw:self-center tw:max-980:justify-start tw:[&_.btn]:min-w-[190px]">
              <button
                type="button"
                className="btn btn-solid tw:min-w-[0] tw:flex-[0_1_auto] tw:max-w-[100%] tw:whitespace-normal tw:inline-flex tw:items-center tw:justify-center tw:rounded-[999px] tw:p-[12px_20px] tw:border-solid tw:border-(--cta) tw:font-[700] tw:tracking-[0.01em] tw:text-(--text-solid) tw:text-[0.96rem] tw:leading-[1.45] tw:[&&]:min-w-[0] tw:[text-decoration:none] tw:[border-width:1px] tw:[transition:transform_0.18s_ease,_background_0.18s_ease] tw:[background:var(--cta)] tw:hover:[transform:translateY(-1px)]"
                onClick={enrollToCourse}
                disabled={isCourseSigning}
              >
                {isCourseSigning ? 'Записываем...' : 'Записаться на курс'}
              </button>
              {canUpdateCourse && (
                <>
                  <button
                    type="button"
                    className="btn btn-outline tw:p-[12px_20px] tw:inline-flex tw:items-center tw:justify-center tw:rounded-[999px] tw:border-solid tw:border-[rgba(var(--accent-rgb),_0.78)] tw:font-[700] tw:tracking-[0.01em] tw:text-(--ink-accent) tw:[.generated-course-enroll-card_&]:whitespace-normal tw:[.generated-course-edit-actions_&]:min-w-[190px] tw:[.generated-course-enroll-card_&]:min-w-[0] tw:[.generated-course-enroll-card_&]:flex-[0_1_auto] tw:[.generated-course-enroll-card_&]:max-w-[100%] tw:[text-decoration:none] tw:[border-width:1px] tw:[transition:transform_0.18s_ease,_background_0.18s_ease] tw:[background:rgba(var(--accent-rgb),_0.14)] tw:[backdrop-filter:blur(24px)_saturate(145%)] tw:[-webkit-backdrop-filter:blur(24px)_saturate(145%)] tw:[box-shadow:var(--glass-inset),_0_8px_18px_rgba(79,_67,_48,_0.06)] tw:hover:[transform:translateY(-1px)]"
                    onClick={openCourseEditor}
                  >
                    Редактировать курс
                  </button>
                  <button
                    type="button"
                    className="btn btn-solid tw:p-[12px_20px] tw:inline-flex tw:items-center tw:justify-center tw:rounded-[999px] tw:border-solid tw:border-(--cta) tw:font-[700] tw:tracking-[0.01em] tw:text-(--text-solid) tw:[.generated-course-enroll-card_&]:whitespace-normal tw:[.generated-course-edit-actions_&]:min-w-[190px] tw:[.generated-course-enroll-card_&]:min-w-[0] tw:[.generated-course-enroll-card_&]:flex-[0_1_auto] tw:[.generated-course-enroll-card_&]:max-w-[100%] tw:[text-decoration:none] tw:[border-width:1px] tw:[transition:transform_0.18s_ease,_background_0.18s_ease] tw:[background:var(--cta)] tw:hover:[transform:translateY(-1px)]"
                    onClick={openCourseMetrics}
                  >
                    Открыть статистику
                  </button>
                </>
              )}
              {renderInvite()}
            </div>
            {enrollmentError && (
              <p className="lesson-ai-error" role="alert">
                {enrollmentError}
              </p>
            )}
          </article>
        </section>
      </>
    );
  }

  if (!isMetricsMode && !selectedLesson && !selectedAssessment) {
    return (
      <section className="container section generated-course-overview tw:relative tw:z-[1] tw:mx-auto tw:w-full tw:max-w-[1400px] tw:px-[clamp(0px,1vw,20px)]">
        <Breadcrumbs selectedCourse={course} selectedBlock={selectedBlock} />
        {error && (
          <article
            className="glass-card course-viewer-error tw:border-(--glass-border) tw:border-solid tw:rounded-[22px] tw:relative tw:overflow-hidden tw:isolate tw:hover:border-(--glass-glow) tw:[background:var(--glass-tint)] tw:[border-width:1px] tw:[box-shadow:var(--glass-shadow),_var(--glass-inset)] tw:[backdrop-filter:blur(var(--glass-blur))] tw:[-webkit-backdrop-filter:blur(var(--glass-blur))] tw:[.course-viewer_&]:[background:var(--glass-bg)] tw:[.course-viewer_&]:[backdrop-filter:var(--glass-backdrop)] tw:[.course-viewer_&]:[-webkit-backdrop-filter:var(--glass-backdrop)] tw:dark:[*_&]:[background:rgba(89,_56,_16,_0.36)] tw:no-backdrop-filter:[.course-viewer_&]:[background:var(--glass-fallback-bg)] tw:transparency-reduce:[.course-viewer_&]:[background:var(--glass-fallback-bg)] tw:[:is(.course-details-view,.block-view,.practice-view)_&]:[background:var(--glass-bg)] tw:[:is(.course-details-view,.block-view,.practice-view)_&]:[backdrop-filter:var(--glass-backdrop)] tw:[:is(.course-details-view,.block-view,.practice-view)_&]:[-webkit-backdrop-filter:var(--glass-backdrop)] tw:[&::before]:absolute tw:[&::before]:inset-[0] tw:[&::before]:z-[0] tw:[&::before]:rounded-[inherit] tw:[&::before]:bg-(--glass-highlight) tw:[&::before]:[content:''] tw:[&::before]:[box-shadow:inset_0_0_20px_-5px_var(--glass-glow),_inset_0_1px_0_var(--glass-top-shine)] tw:[.course-viewer_&]:[&::after]:[content:none] tw:[:is(.course-details-view,.block-view,.practice-view,.lesson-view)_&]:[&::after]:[content:none] tw:[.course-viewer_&_.glass-card]:[background:var(--glass-bg-strong)] tw:[.lesson-view_&_.glass-card:not(.lesson-main-card)]:[background:var(--glass-bg-strong)] tw:[:is(.course-details-view,.block-view,.practice-view)_&_.glass-card]:[background:var(--glass-bg-strong)] tw:[.course-viewer_&_.glass-card]:[backdrop-filter:none] tw:[.lesson-view_&_.glass-card:not(.lesson-main-card)]:[backdrop-filter:none] tw:[:is(.course-details-view,.block-view,.practice-view)_&_.glass-card]:[backdrop-filter:none] tw:[.course-viewer_&_.glass-card]:[-webkit-backdrop-filter:none] tw:[.lesson-view_&_.glass-card:not(.lesson-main-card)]:[-webkit-backdrop-filter:none] tw:[:is(.course-details-view,.block-view,.practice-view)_&_.glass-card]:[-webkit-backdrop-filter:none] tw:[&_>_*]:relative tw:[&_>_*]:z-[1]"
            role="alert"
          >
            {error}
          </article>
        )}
        {autoStart && progressError && (
          <p role="alert">Прогресс недоступен. Выберите модуль вручную.</p>
        )}
        {moduleBasicInfo ? (
          <ModuleOverview
            lessonLocks={locks}
            course={course}
            module={moduleBasicInfo}
            progress={isProgressTracked ? lessonProgressById : null}
            onBack={openCourseOverview}
            onSelectModule={openBlock}
            onSelectLesson={openLesson}
          />
        ) : (
          <>
            <CourseOverview
              course={course}
              programRef={courseProgramRef}
              onSelectModule={openBlock}
              progress={moduleProgressById}
              actions={
                <>
                  {!isProgramPreview &&
                    (!canReadCourseContent || canUpdateCourse) && (
                      <button
                        type="button"
                        className={primaryActionClass}
                        disabled={progressPending}
                        onClick={startLearning}
                      >
                        {progressPending
                          ? 'Загружаем прогресс…'
                          : resumeLessonId
                            ? 'Продолжить обучение'
                            : canViewWithoutEnrollment
                              ? 'Посмотреть теорию'
                              : 'Перейти к обучению'}
                      </button>
                    )}
                  {canUpdateCourse && !isProgramPreview && (
                    <>
                      <button
                        type="button"
                        className={courseActionClass}
                        onClick={openCourseEditor}
                      >
                        Редактировать курс
                      </button>
                      <button
                        type="button"
                        className={courseActionClass}
                        onClick={openCourseMetrics}
                      >
                        Посмотреть метрики
                      </button>
                    </>
                  )}
                  {(canUpdateCourse || access.canReadReviews) &&
                    !isProgramPreview && (
                      <button
                        type="button"
                        className={courseActionClass}
                        onClick={openCourseAssignments}
                      >
                        Задания курса
                      </button>
                    )}
                  {!isProgramPreview && renderInvite()}
                </>
              }
            />
            {isProgressTracked && progressSummary.total > 0 && (
              <div className="tw:mt-[24px] tw:flex">
                <CourseProgressBar summary={progressSummary} />
              </div>
            )}
          </>
        )}
      </section>
    );
  }

  const sectionLabel = isMetricsMode
    ? 'Статистика курса'
    : selectedLesson
      ? 'Урок'
      : selectedBlock
        ? 'Модуль'
        : 'Курс';
  const sectionTitle = isMetricsMode
    ? selectedLesson?.title || selectedBlock?.title || course.title
    : selectedLesson?.title || selectedBlock?.title || course.title;
  const showContents = Boolean(selectedLesson || course);
  const isReadingTheory =
    !isMetricsMode && !selectedAssessment && activeTab === 'theory';

  return (
    <section
      className={`container section lesson-view generated-course-learning-view tw:relative tw:z-[1] tw:w-full ${isReadingTheory ? 'tw:max-w-full! tw:[&_.generated-course-learning-grid:not(.is-contents-collapsed):not(.is-overview-layout)]:gap-[22px]! tw:min-1180:[&_.generated-course-learning-grid:not(.is-contents-collapsed):not(.is-overview-layout)]:grid-cols-[278px_minmax(0,1fr)]!' : ''}`}
    >
      {isReadingTheory ? (
        <nav aria-label="Хлебные крошки" className="tw:mb-[14px]">
          <Link
            to="/courses"
            className="tw:text-[14px] tw:font-semibold tw:text-(--eyebrow) tw:no-underline tw:hover:underline"
          >
            Курсы
          </Link>
        </nav>
      ) : (
        <Breadcrumbs
          selectedCourse={course}
          selectedBlock={selectedBlock}
          selectedLesson={selectedLesson}
        />
      )}
      {isMetricsMode && (
        <SectionTop label={sectionLabel} title={sectionTitle} />
      )}
      {error && (
        <article
          className="glass-card course-viewer-error tw:border-(--glass-border) tw:border-solid tw:rounded-[22px] tw:relative tw:overflow-hidden tw:isolate tw:hover:border-(--glass-glow) tw:[background:var(--glass-tint)] tw:[border-width:1px] tw:[box-shadow:var(--glass-shadow),_var(--glass-inset)] tw:[backdrop-filter:blur(var(--glass-blur))] tw:[-webkit-backdrop-filter:blur(var(--glass-blur))] tw:dark:[*_&]:[background:rgba(89,_56,_16,_0.36)] tw:[.lesson-view_&:not(.lesson-main-card)]:[background:var(--glass-bg)] tw:no-backdrop-filter:[.lesson-view_&]:[background:var(--glass-fallback-bg)] tw:transparency-reduce:[.lesson-view_&]:[background:var(--glass-fallback-bg)] tw:[:is(.course-details-view,.block-view,.practice-view)_&]:[background:var(--glass-bg)] tw:[.lesson-view_&:not(.lesson-main-card)]:[backdrop-filter:var(--glass-backdrop)] tw:[:is(.course-details-view,.block-view,.practice-view)_&]:[backdrop-filter:var(--glass-backdrop)] tw:[.lesson-view_&:not(.lesson-main-card)]:[-webkit-backdrop-filter:var(--glass-backdrop)] tw:[:is(.course-details-view,.block-view,.practice-view)_&]:[-webkit-backdrop-filter:var(--glass-backdrop)] tw:[&::before]:absolute tw:[&::before]:inset-[0] tw:[&::before]:z-[0] tw:[&::before]:rounded-[inherit] tw:[&::before]:bg-(--glass-highlight) tw:[&::before]:[content:''] tw:[&::before]:[box-shadow:inset_0_0_20px_-5px_var(--glass-glow),_inset_0_1px_0_var(--glass-top-shine)] tw:[.lesson-view_&]:[&::after]:[content:none] tw:[:is(.course-details-view,.block-view,.practice-view,.lesson-view)_&]:[&::after]:[content:none] tw:[.course-viewer_&_.glass-card]:[background:var(--glass-bg-strong)] tw:[.lesson-view_&_.glass-card:not(.lesson-main-card)]:[background:var(--glass-bg-strong)] tw:[:is(.course-details-view,.block-view,.practice-view)_&_.glass-card]:[background:var(--glass-bg-strong)] tw:[.course-viewer_&_.glass-card]:[backdrop-filter:none] tw:[.lesson-view_&_.glass-card:not(.lesson-main-card)]:[backdrop-filter:none] tw:[:is(.course-details-view,.block-view,.practice-view)_&_.glass-card]:[backdrop-filter:none] tw:[.course-viewer_&_.glass-card]:[-webkit-backdrop-filter:none] tw:[.lesson-view_&_.glass-card:not(.lesson-main-card)]:[-webkit-backdrop-filter:none] tw:[:is(.course-details-view,.block-view,.practice-view)_&_.glass-card]:[-webkit-backdrop-filter:none] tw:[&_>_*]:relative tw:[&_>_*]:z-[1]"
          role="alert"
        >
          {error}
        </article>
      )}
      <LessonChatWorkspace
        className={`generated-course-learning-grid ${!showContents ? 'is-overview-layout' : contentsCollapsed ? 'is-contents-collapsed' : ''}`}
        selectionRootRef={theoryContentRef}
        scrollContainerRef={theoryContainerRef}
        chatEnabled={
          isReadingTheory &&
          policy.mentor &&
          canReadCourseContent &&
          Boolean(selectedLesson)
        }
        chatKey={selectedLesson?.id || 'no-lesson'}
        chatProps={{
          courseId: course.id,
          courseVersionId: course.versionId,
          lessonId: selectedLesson?.id,
          lessonTitle: selectedLesson?.title,
          contentBlocks,
        }}
      >
        {({ askAboutDiagram }) => (
          <>
            {!showContents ? null : contentsCollapsed ? (
              <CollapsedCourseContents
                onExpand={() => setContentsCollapsed(false)}
              />
            ) : course.blocks.length > 0 ? (
              <CourseNavigationTree
                lessonLocks={locks}
                lessonTabScope={scope}
                onCollapse={() => setContentsCollapsed(true)}
                compact={isReadingTheory}
                onOpenModuleOverview={
                  isReadingTheory && selectedBlock
                    ? () => void openBlock(selectedBlock.id)
                    : undefined
                }
                selectedCourse={course}
                selectedBlock={
                  isMetricsMode && !selectedLesson
                    ? NO_SELECTED_BLOCK
                    : (selectedAssessment?.unitType === 'MODULE'
                        ? course.blocks.find(
                            (block) => block.id === selectedAssessment.unitId,
                          )
                        : selectedBlock) || course.blocks[0]
                }
                selectedLessonId={selectedLesson?.id || ''}
                summaryItem={
                  isMetricsMode
                    ? {
                        label: 'Сводка по курсу',
                        active: !selectedLesson,
                        onOpen: openCourseOverview,
                      }
                    : null
                }
                selectedPracticeId=""
                completedLessons={{}}
                completedPractices={{}}
                openBlock={openBlock}
                openLesson={openLesson}
                openPractice={() => {}}
                activeAssessment={selectedAssessment}
                isAssessmentPassed={isPassed}
                onOpenAssessment={openAssessment}
                mode={isMetricsMode ? 'metrics' : 'theory'}
                lessonProgressById={
                  isProgressTracked ? lessonProgressById : null
                }
                progressSummary={progressSummary}
              />
            ) : (
              <aside className="course-nav-tree generated-course-navigation-shell tw:grid tw:gap-[10px] tw:sticky tw:top-[72px] tw:max-h-[calc(100vh_-_88px)] tw:overflow-x-hidden tw:overflow-y-auto tw:border-solid tw:border-(--glass-border) tw:rounded-[20px] tw:p-[18px_16px] tw:text-(--text) tw:[align-self:start] tw:max-1100:static tw:max-1100:max-h-[none] tw:max-1100:overflow-y-visible tw:[overscroll-behavior-y:contain] tw:[scrollbar-gutter:stable] tw:[border-width:1px] tw:[background:linear-gradient(var(--glass-highlight),_var(--glass-highlight)),_rgba(var(--accent-rgb),_0.05),_var(--glass-bg)] tw:[box-shadow:var(--glass-shadow),_var(--glass-inset),_inset_0_0_20px_-5px_var(--glass-glow),_inset_0_1px_0_var(--glass-top-shine)] tw:[backdrop-filter:var(--glass-backdrop)] tw:[-webkit-backdrop-filter:var(--glass-backdrop)] tw:[scrollbar-width:thin] tw:[scrollbar-color:rgba(var(--accent-rgb),_0.66)_transparent] tw:max-1100:min-h-[auto] tw:dark:[.page_&]:border-[rgba(233,_222,_203,_0.24)] tw:no-backdrop-filter:[background:var(--glass-fallback-bg)] tw:transparency-reduce:[background:var(--glass-fallback-bg)] tw:dark:[.page_&]:text-[#f2e7d4] tw:dark:[.page_&]:[background:linear-gradient(var(--glass-highlight),_var(--glass-highlight)),_var(--glass-bg)] tw:[:is(.course-details-view,.block-view,.practice-view,.lesson-view)_&]:[background:var(--glass-bg)] tw:dark:[.page_:is(.course-details-view,.block-view,.practice-view,.lesson-view)_&]:[background:var(--glass-bg)]">
                <p className="course-viewer-muted tw:text-(--muted) tw:leading-[1.6] tw:m-[10px_0_0]">
                  В курсе пока нет модулей.
                </p>
              </aside>
            )}

            <article
              ref={theoryContainerRef}
              className="glass-card lesson-main-card generated-course-main-card tw:min-w-0 tw:w-full"
              onScroll={(event) => {
                event.currentTarget.classList.toggle(
                  'is-scrolled',
                  event.currentTarget.scrollTop > 8,
                );
              }}
            >
              <div
                className={`lesson-scroll-frame generated-course-scroll-frame tw:has-[>.lesson-agent-panel:not(.lesson-agent-start)]:p-0! tw:[&_.lesson-agent-start]:[background:transparent]! tw:[&_.lesson-agent-start]:border-0! tw:[&_.lesson-agent-start]:p-0! tw:[&_.lesson-agent-head_h2]:text-[22px]! tw:min-w-0 tw:rounded-[24px] tw:border tw:border-solid tw:border-(--glass-border) tw:bg-(--panel-bg) tw:[&_h2]:[font-family:Inter,sans-serif] tw:[&_h3]:[font-family:Inter,sans-serif] tw:[&_.course-category]:hidden ${isReadingTheory ? 'tw:px-[clamp(20px,2.4vw,44px)] tw:pt-[clamp(24px,2.4vw,40px)] tw:pb-[56px] tw:max-760:px-[20px] tw:max-760:pb-[100px]' : 'tw:p-[28px] tw:max-760:p-[20px]'}`}
              >
                {isMetricsMode ? (
                  selectedLesson ? (
                    <LessonMetricsDashboard
                      courseId={course.id}
                      lesson={selectedLesson}
                    />
                  ) : (
                    <CourseMetricsSummary
                      courseId={course.id}
                      onOpenStudent={openStudentMetrics}
                    />
                  )
                ) : selectedAssessment ? (
                  <>
                    {!isEnrolled && canViewWithoutEnrollment ? (
                      <section className="tw:grid tw:gap-[16px]">
                        <h2>
                          {selectedAssessment.assignmentType === 'TEST'
                            ? 'Тест'
                            : 'Практика'}
                        </h2>
                        <p>
                          Для прохождения задания нужна запись на курс в роли
                          студента.
                        </p>
                      </section>
                    ) : selectedAssessment.assignmentType === 'TEST' ? (
                      <LessonTestAgent
                        key={`${selectedAssessment.unitType}:${selectedAssessment.unitId}:TEST`}
                        courseId={course?.id}
                        courseVersionId={course?.versionId}
                        unitType={selectedAssessment.unitType}
                        onChecked={handleAssessmentChecked('testCompletedAt')}
                        unitId={selectedAssessment.unitId}
                        onBackToTheory={() =>
                          void navigate(
                            `/course/${course?.id ?? effectiveCourseId}`,
                          )
                        }
                      />
                    ) : (
                      <LessonPracticeAgent
                        key={`${selectedAssessment.unitType}:${selectedAssessment.unitId}:PRACTICE`}
                        courseId={course?.id}
                        courseVersionId={course?.versionId}
                        unitType={selectedAssessment.unitType}
                        onChecked={handleAssessmentChecked(
                          'practiceCompletedAt',
                        )}
                        unitId={selectedAssessment.unitId}
                        onBackToTheory={() =>
                          void navigate(
                            `/course/${course?.id ?? effectiveCourseId}`,
                          )
                        }
                      />
                    )}
                  </>
                ) : selectedBlock && selectedLesson ? (
                  <>
                    {activeTab !== 'theory' &&
                    !isEnrolled &&
                    canViewWithoutEnrollment ? (
                      <section className="tw:grid tw:gap-[16px] tw:justify-items-start">
                        <h2>
                          {activeTab === 'questions'
                            ? 'Проверочные вопросы'
                            : 'Практика'}
                        </h2>
                        <p>
                          Для прохождения задания нужна запись на курс в роли
                          студента.
                        </p>
                        {canUpdateCourse &&
                          (!requestedVersion || course.status === 'draft') && (
                            <Link
                              className={primaryActionClass}
                              to={
                                '/course/' +
                                course.id +
                                '/edit/lesson/' +
                                selectedLesson.id
                              }
                              onClick={() =>
                                setLessonActiveTab(selectedLesson.id, activeTab)
                              }
                            >
                              Открыть в редакторе
                            </Link>
                          )}
                      </section>
                    ) : activeTab === 'questions' ? (
                      <LessonTestAgent
                        courseId={course.id}
                        key={`${selectedBlock.id}:${selectedLesson.id}:test`}
                        moduleId={selectedBlock.id}
                        lessonId={selectedLesson.id}
                        onChecked={handleAssessmentChecked('testCompletedAt')}
                        onBackToTheory={() =>
                          setLessonActiveTab(lessonTabKey, 'theory')
                        }
                      />
                    ) : activeTab === 'practice' ? (
                      <LessonPracticeAgent
                        courseId={course.id}
                        key={`${selectedBlock.id}:${selectedLesson.id}:practice`}
                        moduleId={selectedBlock.id}
                        lessonId={selectedLesson.id}
                        onChecked={handleAssessmentChecked(
                          'practiceCompletedAt',
                        )}
                        onBackToTheory={() =>
                          setLessonActiveTab(lessonTabKey, 'theory')
                        }
                      />
                    ) : (
                      <div className="lesson-theory-content">
                        <div className="tw:w-full tw:min-w-0 tw:wrap-anywhere">
                          <header>
                            <LessonTheoryTitle title={selectedLesson.title} />
                            {!isLoadingLesson &&
                              contentLessonId === selectedLesson.id &&
                              !contentBlocks.length &&
                              lessonBasicInfo?.description && (
                                <p className="tw:mt-[18px] tw:mb-0 tw:text-[clamp(16px,1.3vw,19px)] tw:leading-[1.65] tw:text-(--muted) tw:wrap-anywhere">
                                  {lessonBasicInfo.description}
                                </p>
                              )}
                          </header>
                          {isLoadingLesson ||
                          contentLessonId !== selectedLesson.id ? (
                            <p className="course-viewer-muted tw:text-(--muted) tw:leading-[1.6] tw:m-[10px_0_0]">
                              Загружаем теорию урока...
                            </p>
                          ) : (
                            <ContentBlocks
                              documentTitle={selectedLesson.title}
                              ref={theoryContentRef}
                              blocks={contentBlocks}
                              lessonId={selectedLesson.id}
                              ownerUserId={courseCreatorId || currentUserId}
                              onAskAboutDiagram={askAboutDiagram}
                            />
                          )}
                          {nextAssessment && (
                            <footer className="tw:mt-[32px] tw:border-0 tw:border-t tw:border-solid tw:border-(--line) tw:pt-[24px]">
                              <button
                                type="button"
                                className={`${primaryActionClass} tw:gap-[32px] tw:rounded-[12px]! tw:min-h-[46px] tw:px-[18px]!`}
                                onClick={() =>
                                  setLessonActiveTab(
                                    lessonTabKey,
                                    nextAssessment,
                                  )
                                }
                              >
                                {nextAssessment === 'questions'
                                  ? 'Перейти к вопросам'
                                  : 'Перейти к практике'}
                                <span
                                  aria-hidden="true"
                                  className="tw:text-[20px]"
                                >
                                  →
                                </span>
                              </button>
                            </footer>
                          )}
                        </div>
                      </div>
                    )}
                  </>
                ) : null}
              </div>
            </article>
          </>
        )}
      </LessonChatWorkspace>
    </section>
  );
}
