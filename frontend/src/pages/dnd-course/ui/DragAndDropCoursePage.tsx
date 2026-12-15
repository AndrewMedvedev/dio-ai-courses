import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type CSSProperties,
} from 'react';
import { useNavigate } from 'react-router-dom';
import { usePersistenceScope, useSessionStore } from '@/entities/session';
import { ContentBlocks } from '@/entities/course';
import { AppModal } from '@/shared/ui/app-modal';
import { Canvas } from './Canvas';
import {
  CourseOrderDialog,
  FinishDialog,
  MaterialPickerDialog,
  ModuleDialog,
} from './Dialogs';
import { CourseReadyNotice } from './Extras';
import { serverLessonIds } from '../lib/assembly';
import {
  countLabel,
  getLessonBlocks,
  nodeId,
  parseNodeId,
  WORDS,
} from '../lib/helpers';
import { SettingsPanel } from './Inspector';
import { Palette } from './Palette';
import { StartScreen } from './StartScreen';
import {
  beginDndTutorial,
  DND_TUTORIAL_COURSE_ID,
  useDndCourseStore,
} from '../model/store';
import { TopBar } from './TopBar';
import { DndTooltipLayer } from './Tooltip';
import { dndThemeClass } from './theme';
import { ConfirmDialog, LiveRegion, Toasts } from './common';
import { DndActionsContext, type PickFilesOptions } from './dnd-actions';
import { requestLessonParking } from './assembly-actions';

const tutorialViews = [
  'materials',
  'lesson',
  'module',
  'workspace',
  'move',
  'editor',
  'ai',
  'order',
] as const;
type TutorialView = (typeof tutorialViews)[number];

function useMedia(query: string): boolean {
  const get = () =>
    typeof window !== 'undefined' && window.matchMedia(query).matches;
  const [matches, setMatches] = useState(get);
  useEffect(() => {
    const media = window.matchMedia(query);
    const onChange = () => setMatches(media.matches);
    media.addEventListener('change', onChange);
    onChange();
    return () => media.removeEventListener('change', onChange);
  }, [query]);
  return matches;
}

export function DragAndDropCoursePage() {
  const navigate = useNavigate();
  const openPreview = useCallback(
    async ({ courseId }: { courseId: string }) =>
      navigate(`/drag-and-drop-course/${courseId}/preview`),
    [navigate],
  );
  const hydrate = useDndCourseStore((state) => state.hydrate);
  const scope = usePersistenceScope();
  const hydrated = useDndCourseStore((state) => state.hydrated);
  const hasCourse = useDndCourseStore((state) => Boolean(state.course?.id));
  const paletteOpen = useDndCourseStore((state) => state.paletteOpen);
  const setPaletteOpen = useDndCourseStore((state) => state.setPaletteOpen);
  const closeInspector = useDndCourseStore((state) => state.closeInspector);
  const isMobile = useMedia('(max-width: 767px)');
  const isCompact = useMedia('(max-width: 1279px)');
  const fileInputRef = useRef<HTMLInputElement>(null);
  const fullscreen = useDndCourseStore((state) => state.fullscreen);
  const toggleFullscreen = useDndCourseStore((state) => state.toggleFullscreen);
  const courseIdForPreview = useDndCourseStore((state) => state.course?.id);
  const pickOptionsRef = useRef<PickFilesOptions>({});
  const rootRef = useRef<HTMLElement>(null);
  const [top, setTop] = useState(160);
  const [orderOpen, setOrderOpen] = useState(false);
  const [draftPreviewId, setDraftPreviewId] = useState<string | null>(null);
  const draftPreview = useDndCourseStore((state) =>
    state.lessons.find(
      (lesson) => lesson.id === draftPreviewId && lesson.isLocal,
    ),
  );
  const ownerUserId = useSessionStore((state) => state.user?.id);
  const [tutorialView, setTutorialView] = useState<TutorialView | null>(null);
  const tutorialCleanup = useRef<(() => void) | null>(null);

  useEffect(
    () =>
      useDndCourseStore.subscribe((state) => {
        if (
          state.paletteOpen ||
          state.inspector.open ||
          state.moduleDialog ||
          state.materialPicker
        ) {
          setOrderOpen(false);
        }
      }),
    [],
  );

  const stopTutorial = useCallback(() => {
    tutorialCleanup.current?.();
    tutorialCleanup.current = null;
  }, []);
  useEffect(() => stopTutorial, [stopTutorial]);

  useEffect(() => {
    hydrate();
  }, [hydrate, scope]);

  useEffect(() => {
    if (isCompact) setPaletteOpen(false);
  }, [isCompact, setPaletteOpen]);

  useLayoutEffect(() => {
    const measure = () => {
      const rect = rootRef.current?.getBoundingClientRect();
      if (rect) setTop(Math.max(0, Math.round(rect.top + window.scrollY)));
    };
    measure();
    window.addEventListener('resize', measure);
    return () => window.removeEventListener('resize', measure);
  }, [hasCourse, hydrated]);

  const pickFiles = useCallback((options: PickFilesOptions = {}) => {
    pickOptionsRef.current = options;
    const input = fileInputRef.current;
    if (!input) return;
    input.multiple = !options.replaceMaterialId;
    input.click();
  }, []);

  const requestDelete = useCallback((id: string) => {
    const state = useDndCourseStore.getState();
    const { type, entityId } = parseNodeId(id);
    if (!entityId) return;
    if (type === 'material') {
      const material = state.materials.find((item) => item.id === entityId);
      if (!material || material.lessonId) return;
      state.openConfirm({
        title: `Удалить материал «${material.fileName}»?`,
        message: 'Материал исчезнет с холста.',
        consequences: [
          'Распознанный текст документа будет потерян — файл придётся загрузить заново.',
          'На сервере материал не хранится, поэтому больше ничего не изменится.',
        ],
        onConfirm: () => state.deleteMaterial(entityId),
      });
    }
    if (type === 'lesson') {
      const lesson = state.lessons.find((item) => item.id === entityId);
      if (!lesson) return;
      const module = state.modules.find((item) =>
        item.lessonIds.includes(entityId),
      );
      state.openConfirm({
        title: `Удалить урок «${lesson.title}»?`,
        message:
          'Урок будет удалён на сервере вместе с контентом. Отменить это нельзя.',
        consequences: [
          'Материалы урока снова станут свободными и останутся на холсте.',
          ...(module && module.lessonIds.length === 1
            ? [
                `Модуль «${module.title}» станет пустым — сам модуль не удалится.`,
              ]
            : []),
        ],
        onConfirm: () => useDndCourseStore.getState().deleteLesson(entityId),
      });
    }
    if (type === 'module') {
      const module = state.modules.find((item) => item.id === entityId);
      if (!module) return;
      const affectedLessons = serverLessonIds(module, state.lessons);
      state.openConfirm({
        title: `Удалить модуль «${module.title}»?`,
        message: 'Модуль будет удалён на сервере. Отменить это нельзя.',
        consequences: affectedLessons.length
          ? [
              `${countLabel(affectedLessons.length, WORDS.lesson)} останутся на полотне как локальные черновики с содержанием и материалами.`,
              'Серверные версии этих уроков и прогресс по ним будут удалены.',
            ]
          : ['Модуль пустой — уроки не затронуты.'],
        onConfirm: () => useDndCourseStore.getState().deleteModule(entityId),
      });
    }
  }, []);

  const previewLesson = useCallback(
    (lessonId: string) => {
      if (!courseIdForPreview) return;
      const lesson = useDndCourseStore
        .getState()
        .lessons.find((item) => item.id === lessonId);
      if (lesson?.isLocal) {
        setDraftPreviewId(lessonId);
        return;
      }
      void navigate(
        `/drag-and-drop-course/${courseIdForPreview}/preview?lesson=${encodeURIComponent(lessonId)}`,
      );
    },
    [courseIdForPreview, navigate],
  );
  const actions = useMemo(
    () => ({ pickFiles, requestDelete, previewLesson }),
    [pickFiles, requestDelete, previewLesson],
  );

  useEffect(() => {
    if (!fullscreen) return undefined;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && !document.querySelector('.dnd-modal'))
        toggleFullscreen();
    };
    document.body.classList.add('is-dnd-fullscreen', 'tw:overflow-hidden');
    window.addEventListener('keydown', onKey);
    return () => {
      document.body.classList.remove('is-dnd-fullscreen', 'tw:overflow-hidden');
      window.removeEventListener('keydown', onKey);
    };
  }, [fullscreen, toggleFullscreen]);

  const openOrder = () => {
    closeInspector();
    setPaletteOpen(false);
    setOrderOpen(true);
  };
  const showTutorialView = (view: TutorialView) => {
    if (!tutorialCleanup.current) {
      const restore = beginDndTutorial();
      tutorialCleanup.current = () => {
        restore();
        setOrderOpen(orderOpen);
        setTutorialView(null);
      };
    }
    const state = useDndCourseStore.getState();
    if (state.course?.id !== DND_TUTORIAL_COURSE_ID) return;
    useDndCourseStore.setState({
      inspector: { open: false, tab: null },
      confirm: null,
      materialPicker: null,
      moduleDialog: null,
      paletteOpen: false,
    });
    setOrderOpen(false);
    setTutorialView(view);
    const assignedLesson = state.lessons.find((lesson) => lesson.moduleId);
    if (view === 'move' && assignedLesson)
      requestLessonParking(assignedLesson.id);
    if ((view === 'editor' || view === 'ai') && assignedLesson)
      state.openInspector(nodeId.lesson(assignedLesson.id), 'content');
    if (view === 'order') openOrder();
  };
  const workspacePanel = orderOpen ? (
    <CourseOrderDialog onClose={() => setOrderOpen(false)} />
  ) : paletteOpen ? (
    <Palette />
  ) : (
    <>
      <SettingsPanel
        key={tutorialView ?? 'workspace'}
        tutorialAiOpen={tutorialView ? tutorialView === 'ai' : undefined}
      />
      <ModuleDialog />
      <MaterialPickerDialog />
    </>
  );
  if (!hydrated) return null;

  return (
    <DndActionsContext.Provider value={actions}>
      <section
        ref={rootRef}
        data-dnd-tutorial={tutorialView ?? undefined}
        className={String.raw`dnd-builder ${dndThemeClass} tw:relative tw:z-[1] tw:min-w-0 tw:w-full tw:m-0 tw:text-(--dnd-text) tw:text-[0.9rem] tw:leading-[1.4] tw:[&.is-fullscreen]:fixed tw:[&.is-fullscreen]:z-[950] tw:[&.is-fullscreen]:w-[auto] tw:[&.is-fullscreen]:m-[0] tw:[font-family:'Manrope',_sans-serif] tw:[.page_&.has-course]:flex tw:[.page_&.has-course]:flex-col tw:[.page_&.has-course]:h-[max(360px,_calc(100dvh_-_var(--dnd-top,_160px)_-_16px))] tw:[&.is-fullscreen]:h-[auto]! tw:[.page_&.has-course]:overflow-clip tw:[&.is-fullscreen]:inset-[10px] tw:max-767:[.page_&.has-course]:h-[max(320px,_calc(100dvh_-_var(--dnd-top,_120px)_-_8px))] tw:[.page_&.has-course]:[background:transparent] tw:[&.is-fullscreen]:bg-(--dnd-canvas)! tw:[&.is-fullscreen]:[background-image:linear-gradient(rgba(var(--grid-line-rgb),_calc(var(--grid-line-alpha-y)*0.5))_1px,_transparent_1px),_linear-gradient(90deg,_rgba(var(--grid-line-rgb),_calc(var(--grid-line-alpha-x)*0.5))_1px,_transparent_1px)]! tw:[&.is-fullscreen]:[background-size:56px_56px]! tw:[.page_&_.dnd-btn--solid:hover:not(:disabled)]:border-(--dnd-text) tw:[.page_&_.dnd-btn:disabled]:cursor-not-allowed tw:[.page_&_.dnd-btn:disabled]:opacity-[0.55] tw:[.page_&_.dnd-btn:active:not(:disabled)]:[transform:translateY(1px)] tw:[.page_&_.dnd-btn--solid:hover:not(:disabled)]:[box-shadow:0_4px_12px_rgba(0,_0,_0,_0.16)] tw:[.page_&_.dnd-muted]:m-[0] tw:[.page_&_.dnd-muted]:text-(--dnd-muted) tw:[.page_&_.dnd-muted]:text-[0.84rem] tw:[.page_&_.dnd-muted]:flex tw:[.page_&_.dnd-muted]:gap-[6px] tw:[.page_&_.dnd-muted]:items-start tw:[.page_&_.dnd-btn]:inline-flex tw:[.page_&_.dnd-btn]:items-center tw:[.page_&_.dnd-btn]:justify-center tw:[.page_&_.dnd-btn]:gap-[8px] tw:[.page_&_.dnd-btn--sm]:min-h-[32px] tw:[.page_&_.dnd-btn--sm]:p-[0_12px] tw:[.page_&_.dnd-btn--sm]:rounded-[9px] tw:[.page_&_.dnd-btn]:[border-width:1px] tw:[.page_&_.dnd-btn]:border-solid tw:[.page_&_.dnd-btn]:border-(--dnd-border) tw:[.page_&_.dnd-btn:hover:not(:disabled)]:border-(--dnd-border-strong) tw:[.page_&_.dnd-btn--ghost]:[background:transparent] tw:[.page_&_.dnd-btn--ghost:hover:not(:disabled)]:[background:var(--dnd-panel-2)] tw:[.page_&_.dnd-btn]:text-(--dnd-text) tw:[.page_&_.dnd-btn]:font-[650] tw:[.page_&_.dnd-btn--sm]:text-[0.82rem]! tw:[.page_&_.dnd-btn]:cursor-pointer tw:[.page_&_.dnd-btn]:whitespace-nowrap tw:[.page_&_.dnd-btn]:[transition:background_0.15s,_border-color_0.15s,_transform_0.15s,_box-shadow_0.15s] tw:[.page_&_.dnd-btn--solid]:border-(--dnd-accent) tw:[.page_&_.dnd-btn--solid]:[background:var(--dnd-accent)] tw:[.page_&_.dnd-btn--solid]:text-(--text-solid) tw:[.page_&_.dnd-inline-error]:m-[0] tw:[.page_&_.dnd-inline-error]:flex tw:[.page_&_.dnd-inline-error]:items-start tw:[.page_&_.dnd-inline-error]:flex-wrap tw:[.page_&_.dnd-inline-error]:gap-[8px] tw:[.page_&_.dnd-inline-error]:p-[10px_12px] tw:[.page_&_.dnd-inline-error]:rounded-[10px] tw:[.page_&_.dnd-inline-error]:[background:var(--dnd-error-bg)] tw:[.page_&_.dnd-inline-error]:text-(--dnd-error) tw:[.page_&_.dnd-inline-error]:text-[0.84rem] tw:[.page_&_.dnd-inline-error]:font-[600] tw:[.page_&_.dnd-visually-hidden]:absolute! tw:[.page_&_.dnd-visually-hidden]:w-[1px]! tw:[.page_&_.dnd-visually-hidden]:h-[1px]! tw:[.page_&_.dnd-visually-hidden]:p-[0]! tw:[.page_&_.dnd-visually-hidden]:m-[-1px]! tw:[.page_&_.dnd-visually-hidden]:overflow-hidden! tw:[.page_&_.dnd-visually-hidden]:[clip:rect(0_0_0_0)]! tw:[.page_&_.dnd-visually-hidden]:whitespace-nowrap! tw:[.page_&_.dnd-visually-hidden]:[border:0]! tw:[.page_&_.dnd-field-hint]:text-(--dnd-muted) tw:[.page_&_.dnd-field-hint]:text-[0.76rem] tw:[.page_&_.dnd-stack]:grid tw:[.page_&_.dnd-stack]:gap-[14px] tw:[.page_&_.dnd-stack]:min-w-[0] tw:[.page_&_.dnd-icon-btn:hover:not(:disabled)]:border-(--dnd-border) tw:[.page_&_.dnd-icon-btn:hover:not(:disabled)]:[background:var(--dnd-panel-2)] tw:[.page_&_.dnd-icon-btn:disabled]:cursor-not-allowed tw:[.page_&_.dnd-icon-btn:disabled]:opacity-[0.4] tw:[.page_&_.dnd-node-error]:m-[0] tw:[.page_&_.dnd-node-error]:text-[1.1rem] tw:[.page_&_.dnd-node-error]:leading-[1.38] tw:[.page_&_.dnd-node-error]:text-(--dnd-error) tw:[.page_&_.dnd-node-error]:[display:-webkit-box] tw:[.page_&_.dnd-node-error]:[-webkit-line-clamp:2] tw:[.page_&_.dnd-node-error]:[-webkit-box-orient:vertical] tw:[.page_&_.dnd-node-error]:overflow-hidden tw:[.page_&_.dnd-node-error]:wrap-anywhere tw:[.page_&_.dnd-node-error]:font-[600] tw:[.page_&_.dnd-icon-btn]:inline-grid tw:[.page_&_.dnd-icon-btn]:[place-items:center] tw:[.page_&_.dnd-icon-btn--sm]:w-[30px] tw:[.page_&_.dnd-icon-btn--sm]:h-[30px] tw:[.page_&_.dnd-icon-btn]:flex-[none] tw:[.page_&_.dnd-icon-btn--sm]:rounded-[8px] tw:[.page_&_.dnd-icon-btn]:[border-width:1px] tw:[.page_&_.dnd-icon-btn]:border-solid tw:[.page_&_.dnd-icon-btn]:border-[transparent] tw:[.page_&_.dnd-icon-btn]:[background:transparent] tw:[.page_&_.dnd-icon-btn]:text-(--dnd-text) tw:[.page_&_.dnd-icon-btn]:cursor-pointer tw:[.page_&_.dnd-icon-btn]:[transition:background_0.15s,_border-color_0.15s,_color_0.15s] tw:[.page_&_.dnd-btn]:min-h-[38px] tw:[.page_&_.dnd-btn]:p-[0_16px] tw:[.page_&_.dnd-btn]:rounded-[10px] tw:[.page_&_.dnd-btn:not(.dnd-btn--sm)]:text-[0.875rem]! tw:[.page_&_.dnd-order-num]:inline-grid tw:[.page_&_.dnd-order-num]:[place-items:center] tw:[.page_&_.dnd-order-num]:min-w-[24px] tw:[.page_&_.dnd-order-num]:h-[24px] tw:[.page_&_.dnd-order-num]:p-[0_4px] tw:[.page_&_.dnd-order-num]:rounded-[7px] tw:[.page_&_.dnd-order-num]:[background:var(--dnd-panel-2)] tw:[.page_&_.dnd-order-num]:text-(--dnd-muted) tw:[.page_&_.dnd-order-num]:text-[0.74rem] tw:[.page_&_.dnd-order-num]:font-[800] tw:[.page_&_.dnd-order-num]:[font-variant-numeric:tabular-nums] tw:[.page_&_.dnd-btn--accent]:border-(--dnd-accent) tw:[.page_&_.dnd-btn--accent:hover:not(:disabled)]:border-(--dnd-accent-ink) tw:[.page_&_.dnd-btn--accent]:[background:var(--dnd-accent)] tw:[.page_&_.dnd-btn--accent]:text-(--text-solid) tw:[.page_&_.dnd-btn--accent:hover:not(:disabled)]:[box-shadow:0_6px_18px_rgba(var(--success-rgb),_0.45)] tw:[.page_&_.dnd-stats]:grid tw:[.page_&_.dnd-stats]:gap-[8px] tw:[.page_&_.dnd-stats]:m-[0] tw:[.page_&_.dnd-link]:[border:0] tw:[.page_&_.dnd-link]:[background:none] tw:[.page_&_.dnd-link]:p-[0] tw:[.page_&_.dnd-link]:text-(--dnd-secondary-ink) tw:[.page_&_.dnd-link]:font-[650] tw:[.page_&_.dnd-link]:[text-decoration:underline] tw:[.page_&_.dnd-link]:[text-underline-offset:3px] tw:[.page_&_.dnd-link]:cursor-pointer tw:[.page_&_.dnd-link]:text-left tw:[.page_&_.dnd-link]:min-w-[0] tw:[.page_&_.dnd-link]:overflow-hidden tw:[.page_&_.dnd-link]:text-ellipsis tw:[.page_&_.dnd-link]:whitespace-nowrap tw:[.page_&_.dnd-node-btn:hover:not(:disabled)]:border-(--dnd-border) tw:[.page_&_.dnd-node-btn.is-danger:hover:not(:disabled)]:border-[transparent] tw:[.page_&_.dnd-node-btn:hover:not(:disabled)]:[background:var(--dnd-panel-2)] tw:[.page_&_.dnd-node-btn.is-danger:hover:not(:disabled)]:[background:var(--dnd-error-bg)] tw:[.page_&_.dnd-node-btn:hover:not(:disabled)]:text-(--dnd-text) tw:[.page_&_.dnd-node-btn.is-danger:hover:not(:disabled)]:text-(--dnd-error) tw:[.page_&_.dnd-node-btn:disabled]:cursor-not-allowed tw:[.page_&_.dnd-node-btn:disabled]:opacity-[0.35] tw:[.page_&_.dnd-segmented]:inline-flex tw:[.page_&_.dnd-segmented]:p-[3px] tw:[.page_&_.dnd-segmented]:gap-[2px] tw:[.page_&_.dnd-segmented]:rounded-[10px] tw:[.page_&_.dnd-segmented]:[background:var(--dnd-panel-2)] tw:[.page_&_.dnd-segmented]:[border:1px_solid_var(--dnd-border)] tw:[.page_&_.dnd-icon-btn]:w-[36px] tw:[.page_&_.dnd-icon-btn]:h-[36px] tw:[.page_&_.dnd-icon-btn]:rounded-[9px] tw:[.page_&_:focus-visible]:[outline:2px_solid_var(--dnd-focus)] tw:[.page_&_:focus-visible]:[outline-offset:2px] tw:motion-reduce:[.page_&_*]:[animation-duration:0.001ms]! tw:motion-reduce:[.page_&_*]:[animation-iteration-count:1]! tw:motion-reduce:[.page_&_*]:[transition-duration:0.001ms]! tw:motion-reduce:[.page_&_*::before]:[animation-duration:0.001ms]! tw:motion-reduce:[.page_&_*::before]:[animation-iteration-count:1]! tw:motion-reduce:[.page_&_*::before]:[transition-duration:0.001ms]! tw:motion-reduce:[.page_&_*::after]:[animation-duration:0.001ms]! tw:motion-reduce:[.page_&_*::after]:[animation-iteration-count:1]! tw:motion-reduce:[.page_&_*::after]:[transition-duration:0.001ms]! tw:[.page_&_.dnd-edge_.react-flow\_\_edge-path]:stroke-(--dnd-edge) tw:[.page_&_.dnd-edge_.react-flow\_\_edge-path]:[stroke-width:1.8] tw:[.page_&_.dnd-edge_.react-flow\_\_edge-path]:[transition:stroke_0.15s,_stroke-width_0.15s] tw:[.page_&_.dnd-edge--module_.react-flow\_\_edge-path]:[stroke-dasharray:6_5] tw:[.page_&_.dnd-edge:hover_.react-flow\_\_edge-path]:stroke-(--dnd-accent-ink) tw:[.page_&_.dnd-edge:hover_.react-flow\_\_edge-path]:[stroke-width:2.6] tw:[.page_&_.react-flow\_\_node:not(.react-flow\_\_node-module):hover]:z-[1000]! tw:[.page_&_.react-flow\_\_node:not(.react-flow\_\_node-module):focus-within]:z-[1000]! tw:[.page_&_.react-flow\_\_node-upload]:cursor-default tw:[.page_&_.dnd-minimap-node.is-module]:fill-(--dnd-border) tw:[.page_&_.dnd-minimap-node.is-lesson]:fill-(--dnd-accent) tw:[.page_&_.dnd-minimap-node.is-course]:fill-(--dnd-accent-ink) tw:[.page_&_.dnd-minimap-node.is-material]:fill-(--dnd-secondary) tw:[.page_&_.react-flow\_\_node:not(.react-flow\_\_node-module).selected]:z-[1000]! tw:[.page.is-inner-page_&_:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:text-[length:inherit] tw:[.page.is-inner-page_&_:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:leading-[inherit] tw:[.page.is-inner-page_&_:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:tracking-[normal] tw:[.page.is-inner-page_&_:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[font-family:inherit] tw:[.page_&_.dnd-edge.is-related_.react-flow\_\_edge-path]:stroke-(--dnd-accent-ink) tw:[.page_&_.dnd-edge.is-related_.react-flow\_\_edge-path]:[stroke-width:2.6] tw:[.page_&_.dnd-edge.selected_.react-flow\_\_edge-path]:stroke-(--dnd-focus) tw:[.page_&_.dnd-edge.selected_.react-flow\_\_edge-path]:[stroke-width:3] tw:[.page_&_.dnd-edge.is-new_.react-flow\_\_edge-path]:stroke-(--dnd-ok) tw:[.page_&_.dnd-edge.is-new_.react-flow\_\_edge-path]:[stroke-width:2.8] tw:[.page_&_.dnd-edge.is-new_.react-flow\_\_edge-path]:[stroke-dasharray:8_6] tw:[.page_&_.dnd-edge.is-new_.react-flow\_\_edge-path]:animate-dnd-dash tw:[.page_&_.react-flow\_\_node:hover_.dnd-node-toolbar]:opacity-[1] tw:[.page_&_.react-flow\_\_node:hover_.dnd-node-toolbar]:pointer-events-auto tw:[.page_&_.react-flow\_\_node:hover_.dnd-node-toolbar]:[transform:translate(-50%,_0)] tw:[.page_&_.react-flow\_\_node:focus-within_.dnd-node-toolbar]:opacity-[1] tw:[.page_&_.react-flow\_\_node:focus-within_.dnd-node-toolbar]:pointer-events-auto tw:[.page_&_.react-flow\_\_node:focus-within_.dnd-node-toolbar]:[transform:translate(-50%,_0)] tw:[.page_&_.react-flow\_\_node:focus-visible_.dnd-node-toolbar]:opacity-[1] tw:[.page_&_.react-flow\_\_node:focus-visible_.dnd-node-toolbar]:pointer-events-auto tw:[.page_&_.react-flow\_\_node:focus-visible_.dnd-node-toolbar]:[transform:translate(-50%,_0)] tw:[.page_&_.react-flow\_\_node.dragging_.dnd-node-toolbar]:opacity-[0] tw:[.page_&_.react-flow\_\_node.dragging_.dnd-node-toolbar]:pointer-events-none tw:[.page_&_.react-flow\_\_node:hover_.dnd-module-buttons]:opacity-[1] tw:[.page_&_.react-flow\_\_node:hover_.dnd-module-buttons]:pointer-events-auto tw:[.page_&_.react-flow\_\_node:focus-within_.dnd-module-buttons]:opacity-[1] tw:[.page_&_.react-flow\_\_node:focus-within_.dnd-module-buttons]:pointer-events-auto tw:[.page_&_.react-flow\_\_node.is-bouncing]:[transition:transform_0.38s_cubic-bezier(0.34,_1.56,_0.64,_1)] tw:motion-reduce:[.page_&_.react-flow\_\_node.is-bouncing]:[transition:none] ${hasCourse ? 'has-course' : 'is-start'} ${isCompact ? 'is-compact' : ''} ${isMobile ? 'is-mobile' : ''} ${fullscreen && hasCourse ? 'is-fullscreen' : ''}`}
        style={{ '--dnd-top': `${top}px` } as CSSProperties}
      >
        {tutorialViews.map((view) => (
          <button
            key={view}
            type="button"
            hidden
            data-help-dnd-action={view}
            onClick={() => showTutorialView(view)}
          />
        ))}
        <button type="button" hidden data-help-dnd-end onClick={stopTutorial} />
        {hasCourse ? (
          <>
            <TopBar isMobile={isMobile} onPreview={openPreview} />
            <div className="dnd-workspace tw:relative tw:flex tw:min-h-0 tw:flex-1 tw:flex-col">
              {' '}
              <main className="dnd-main tw:relative tw:flex-1 tw:min-w-[0] tw:min-h-[0] tw:overflow-clip tw:text-[1.04rem] tw:tracking-[0.008em] tw:focus-visible:[outline:2px_solid_var(--dnd-focus)] tw:focus-visible:[outline-offset:2px] tw:max-767:overflow-y-auto">
                <Canvas
                  key={courseIdForPreview}
                  isMobile={isMobile}
                  assemblyDemo={
                    tutorialView === 'lesson' || tutorialView === 'module'
                      ? tutorialView
                      : null
                  }
                  onOpenOrder={openOrder}
                  workspacePanel={workspacePanel}
                />
              </main>{' '}
            </div>
          </>
        ) : (
          <StartScreen />
        )}

        <input
          ref={fileInputRef}
          type="file"
          multiple
          className="dnd-visually-hidden tw:text-[0.96rem] tw:leading-[1.45] tw:absolute! tw:w-[1px]! tw:h-[1px]! tw:p-[0]! tw:m-[-1px]! tw:overflow-hidden! tw:whitespace-nowrap! tw:[clip:rect(0_0_0_0)]! tw:[border:0]! tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:leading-[inherit] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:tracking-[normal] tw:focus-visible:[outline:2px_solid_var(--dnd-focus)] tw:focus-visible:[outline-offset:2px] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:text-[length:inherit] tw:[&:where(p,li,h1,h2,h3,h4,button,input,textarea,select,small,dt,dd,label,legend)]:[font-family:inherit]"
          tabIndex={-1}
          aria-hidden="true"
          onChange={(event) => {
            const files = Array.from(event.target.files || []);
            const options = pickOptionsRef.current || {};
            const store = useDndCourseStore.getState();
            if (files.length) {
              if (options.replaceMaterialId)
                store.retryMaterial(options.replaceMaterialId, files[0]);
              else {
                const added = store.addFiles(files, {
                  position: options.position || null,
                  attachToLessonId: options.attachToLessonId || null,
                });
                if (added.length && options.attachToLessonId)
                  store.openInspector(
                    nodeId.lesson(options.attachToLessonId),
                    'materials',
                  );
              }
            }
            pickOptionsRef.current = {};
            event.target.value = '';
          }}
        />

        <FinishDialog onCreateCourse={openPreview} />
        <AppModal
          open={Boolean(draftPreview)}
          title={draftPreview?.title}
          eyebrow="Предпросмотр урока · черновик"
          size="lg"
          onClose={() => setDraftPreviewId(null)}
        >
          {draftPreview && (
            <ContentBlocks
              documentTitle={draftPreview.title}
              blocks={getLessonBlocks(draftPreview)}
              ownerUserId={ownerUserId}
            />
          )}
        </AppModal>
        <ConfirmDialog dimBackdrop={tutorialView !== 'move'} />
        <Toasts />
        <LiveRegion />
        <DndTooltipLayer />
        <CourseReadyNotice />
      </section>
    </DndActionsContext.Provider>
  );
}
