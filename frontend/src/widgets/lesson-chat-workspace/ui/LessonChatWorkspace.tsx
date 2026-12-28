import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useId,
  useRef,
  useState,
  type ReactNode,
  type RefObject,
} from 'react';
import { createPortal } from 'react-dom';
import {
  LessonAiChat,
  type LessonAiChatProps,
} from '@/features/lesson-mentor-chat';
import {
  createAgentConversationKey,
  MAX_AGENT_MESSAGE_LENGTH,
} from '@/entities/agent-chat';
import { usePersistenceScope } from '@/entities/session';
import { useLocalState } from '@/shared/lib/storage';
import {
  buildDiagramContextMessage,
  buildDiagramDisplayMessage,
  buildLessonContextMessage,
  clearLessonSelection,
  getSelectionIdentity,
  positionSelectionPopover,
  readLessonSelection,
  type PopoverPosition,
  sameSelectionIdentity,
  type SelectionIdentity,
  type SelectionRect,
} from './selection';

/** Свойства чата, которые задаёт страница; остальное управляется раскладкой. */
export type LessonChatProps = Omit<
  LessonAiChatProps,
  | 'panelId'
  | 'focusOnOpen'
  | 'isOpen'
  | 'onClose'
  | 'onAssistantResponse'
  | 'contextualRequest'
  | 'onContextualRequestStarted'
>;

export interface LessonChatWorkspaceProps {
  className?: string;
  children?: ReactNode | ((actions: LessonChatWorkspaceActions) => ReactNode);
  chatEnabled?: boolean;
  chatKey?: string;
  chatProps: LessonChatProps;
  selectionRootRef?: RefObject<HTMLElement | null>;
  scrollContainerRef?: RefObject<HTMLElement | null>;
}

export interface LessonChatWorkspaceActions {
  askAboutDiagram?: (
    source: string,
    blockNumber: number,
    title?: string,
  ) => void;
}

interface LessonSelection {
  text: string;
  rect: SelectionRect;
}

interface PositionedPopover extends PopoverPosition {
  width: number;
  height: number;
}

/** Рабочая область урока с контекстным действием и общей панелью mentor-чата. */
export function LessonChatWorkspace({
  className = '',
  children,
  chatEnabled,
  chatKey,
  chatProps,
  selectionRootRef,
  scrollContainerRef,
}: LessonChatWorkspaceProps) {
  const scope = usePersistenceScope();
  const key = `lesson-chat-layout:${scope}:${chatKey || chatProps.lessonId || chatProps.courseId}`;
  const [isChatOpen, setIsChatOpen] = useLocalState(`${key}:open`, false);
  const [hasUnreadResponse, setHasUnreadResponse] = useLocalState(
    `${key}:unread`,
    false,
  );
  const [selection, setSelection] = useState<LessonSelection | null>(null);
  const [selectionError, setSelectionError] = useState('');
  const [popoverPosition, setPopoverPosition] =
    useState<PositionedPopover | null>(null);
  const chatInstanceKey = chatKey || chatProps.lessonId || chatProps.courseId;
  const conversationKey = createAgentConversationKey(
    'mentor',
    chatProps.courseId,
    `${chatProps.courseVersionId || 'unresolved'}:${chatProps.lessonId || ''}`,
    scope,
  );
  const [contextualRequest, setContextualRequest] = useState<{
    id: number;
    content: string;
    displayContent?: string;
    conversationKey: string;
    chatInstanceKey: string;
  } | null>(null);
  const requestIdRef = useRef(0);
  const selectionButtonRef = useRef<HTMLButtonElement>(null);
  const selectionPopoverRef = useRef<HTMLDivElement>(null);
  const dismissedSelectionRef = useRef<SelectionIdentity | null>(null);
  const fallbackFocusRef = useRef<HTMLElement | null>(null);
  const restoreFocusFrameRef = useRef<number | null>(null);
  const chatPanelId = useId();

  useEffect(() => {
    fallbackFocusRef.current = scrollContainerRef?.current ?? null;
  }, [scrollContainerRef]);

  useEffect(
    () => () => {
      if (restoreFocusFrameRef.current !== null) {
        cancelAnimationFrame(restoreFocusFrameRef.current);
      }
    },
    [],
  );

  const hideSelection = useCallback(() => {
    setSelection(null);
    setSelectionError('');
    setPopoverPosition(null);
  }, []);
  const clearSelection = useCallback(() => {
    clearLessonSelection(window.getSelection());
    dismissedSelectionRef.current = null;
    hideSelection();
  }, [hideSelection]);

  const refreshSelection = useCallback(() => {
    if (!chatEnabled || isChatOpen) return;
    const nativeSelection = window.getSelection();
    const result = readLessonSelection(
      nativeSelection,
      selectionRootRef?.current ?? null,
    );
    if (!result) {
      hideSelection();
      return;
    }
    const identity = getSelectionIdentity(nativeSelection);
    if (sameSelectionIdentity(identity, dismissedSelectionRef.current)) {
      hideSelection();
      return;
    }
    dismissedSelectionRef.current = null;
    setSelection({
      text: result.text,
      rect: {
        left: result.rect.left,
        right: result.rect.right,
        top: result.rect.top,
        bottom: result.rect.bottom,
      },
    });
    setSelectionError('');
  }, [chatEnabled, hideSelection, isChatOpen, selectionRootRef]);

  const updatePopoverPosition = useCallback(() => {
    if (!selection || !selectionButtonRef.current) return;
    const visualViewport = window.visualViewport;
    const viewport = {
      left: visualViewport?.offsetLeft ?? 0,
      top: visualViewport?.offsetTop ?? 0,
      width: visualViewport?.width ?? window.innerWidth,
      height: visualViewport?.height ?? window.innerHeight,
    };
    const popoverRect =
      selectionPopoverRef.current?.getBoundingClientRect() ??
      selectionButtonRef.current.getBoundingClientRect();
    setPopoverPosition({
      ...positionSelectionPopover(
        selection.rect,
        { width: popoverRect.width, height: popoverRect.height },
        viewport,
      ),
      width: popoverRect.width,
      height: popoverRect.height,
    });
  }, [selection]);

  useLayoutEffect(() => {
    updatePopoverPosition();
  }, [selection, selectionError, updatePopoverPosition]);

  useEffect(() => {
    if (!chatEnabled || isChatOpen) return undefined;
    const handlePointerDown = (event: PointerEvent) => {
      if (selectionButtonRef.current?.contains(event.target as Node)) {
        return;
      }
      dismissedSelectionRef.current = getSelectionIdentity(
        window.getSelection(),
      );
      hideSelection();
    };
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key !== 'Escape' || !selection) return;
      event.preventDefault();
      dismissedSelectionRef.current = getSelectionIdentity(
        window.getSelection(),
      );
      hideSelection();
      fallbackFocusRef.current?.focus({ preventScroll: true });
    };
    const handleSelectionChange = () => {
      dismissedSelectionRef.current = null;
      refreshSelection();
    };
    const handleViewportChange = () => {
      refreshSelection();
      updatePopoverPosition();
    };
    const visualViewport = window.visualViewport;

    document.addEventListener('selectionchange', handleSelectionChange);
    document.addEventListener('pointerdown', handlePointerDown, true);
    document.addEventListener('keydown', handleKeyDown);
    window.addEventListener('scroll', handleViewportChange, true);
    window.addEventListener('resize', handleViewportChange);
    visualViewport?.addEventListener('resize', handleViewportChange);
    visualViewport?.addEventListener('scroll', handleViewportChange);
    const scrollContainer = scrollContainerRef?.current;
    scrollContainer?.addEventListener('scroll', handleViewportChange);

    return () => {
      document.removeEventListener('selectionchange', handleSelectionChange);
      document.removeEventListener('pointerdown', handlePointerDown, true);
      document.removeEventListener('keydown', handleKeyDown);
      window.removeEventListener('scroll', handleViewportChange, true);
      window.removeEventListener('resize', handleViewportChange);
      visualViewport?.removeEventListener('resize', handleViewportChange);
      visualViewport?.removeEventListener('scroll', handleViewportChange);
      scrollContainer?.removeEventListener('scroll', handleViewportChange);
    };
  }, [
    chatEnabled,
    hideSelection,
    isChatOpen,
    refreshSelection,
    scrollContainerRef,
    selection,
    updatePopoverPosition,
  ]);

  const openChat = useCallback(() => {
    setHasUnreadResponse(false);
    setIsChatOpen(true);
  }, [setHasUnreadResponse, setIsChatOpen]);
  const markResponseAsUnread = useCallback(() => {
    setHasUnreadResponse(true);
  }, [setHasUnreadResponse]);
  const closeChat = useCallback(() => {
    setIsChatOpen(false);
    restoreFocusFrameRef.current = requestAnimationFrame(() => {
      const target = selectionButtonRef.current || fallbackFocusRef.current;
      target?.focus({ preventScroll: true });
    });
  }, [setIsChatOpen]);

  const askAboutSelection = () => {
    if (!selection || !chatProps.courseId || !chatProps.courseVersionId) return;
    const content = buildLessonContextMessage(selection.text);
    if (content.length > MAX_AGENT_MESSAGE_LENGTH) {
      setSelectionError(
        'Запрос не помещается в лимит сообщения. Выделите более короткий фрагмент.',
      );
      return;
    }

    requestIdRef.current += 1;
    setContextualRequest({
      id: requestIdRef.current,
      content,
      conversationKey,
      chatInstanceKey,
    });
    clearSelection();
    openChat();
  };
  const askAboutDiagram = useCallback(
    (source: string, blockNumber: number, title?: string) => {
      if (!chatProps.courseId || !chatProps.courseVersionId) return;
      const content = buildDiagramContextMessage(source, blockNumber, title);
      if (content.length > MAX_AGENT_MESSAGE_LENGTH) return;

      requestIdRef.current += 1;
      setContextualRequest({
        id: requestIdRef.current,
        content,
        displayContent: buildDiagramDisplayMessage(blockNumber, title),
        conversationKey,
        chatInstanceKey,
      });
      openChat();
    },
    [
      chatInstanceKey,
      chatProps.courseId,
      chatProps.courseVersionId,
      conversationKey,
      openChat,
    ],
  );

  useEffect(() => {
    setContextualRequest((request) =>
      request &&
      (request.conversationKey !== conversationKey ||
        request.chatInstanceKey !== chatInstanceKey)
        ? null
        : request,
    );
  }, [chatInstanceKey, conversationKey]);

  return (
    <div
      className={`lesson-view-grid lesson-chat-workspace ${chatEnabled ? 'tw:pb-[88px]' : ''} tw:mt-[16px] tw:grid tw:grid-cols-[340px_minmax(0,_1fr)] tw:gap-[14px] tw:relative tw:[&.is-course-edit-layout]:grid-cols-[300px_minmax(0,_1fr)] tw:[&.generated-course-learning-grid]:grid-cols-[288px_minmax(0,_1fr)] tw:[&.is-learning-layout]:grid-cols-[320px_minmax(0,_1fr)] tw:max-1100:grid-cols-[1fr] tw:[&.is-course-edit-layout]:gap-[18px] tw:[&.generated-course-learning-grid]:gap-[18px] tw:[align-items:start] tw:between-1101-1300:[&.is-course-edit-layout]:grid-cols-[280px_minmax(0,_1fr)] tw:max-1100:[&.is-course-edit-layout]:grid-cols-[1fr] tw:between-1101-1300:[&.generated-course-learning-grid]:grid-cols-[260px_minmax(0,_1fr)] tw:max-760:[&.generated-course-learning-grid]:grid-cols-[1fr] tw:between-1101-1300:[&.is-learning-layout]:grid-cols-[300px_minmax(0,_1fr)] tw:max-1100:[&.is-learning-layout]:grid-cols-[1fr] tw:[&:not(.has-lesson-chat)_>_.lesson-main-card]:w-[100%] tw:[&.is-learning-layout_>_.lesson-main-card]:static tw:[&.generated-course-learning-grid_>_.lesson-main-card]:static tw:[&.is-learning-layout_>_.lesson-main-card]:overflow-visible tw:[&.generated-course-learning-grid_>_.lesson-main-card]:overflow-visible tw:[&.generated-course-learning-grid_.lesson-main-card]:min-w-[0] tw:[&.generated-course-learning-grid_.lesson-main-card]:w-[100%] tw:[&.is-learning-layout_>_.lesson-main-card]:max-h-[none] tw:[&.generated-course-learning-grid_.lesson-main-card]:max-h-[none] tw:[&.generated-course-learning-grid_.lesson-mode-switch]:mb-[0] tw:[&.generated-course-learning-grid_.lesson-mode-switch]:[justify-self:start] tw:[&_>_*]:min-w-[0] tw:[&.generated-course-learning-grid.is-contents-collapsed]:grid-cols-[40px_minmax(0,_1fr)] tw:[&.generated-course-learning-grid.is-overview-layout]:grid-cols-[minmax(0,1fr)] ${className}`}
    >
      {typeof children === 'function'
        ? children({
            askAboutDiagram: chatEnabled ? askAboutDiagram : undefined,
          })
        : children}

      {chatEnabled &&
      selection &&
      !isChatOpen &&
      typeof document !== 'undefined'
        ? createPortal(
            <div
              ref={selectionPopoverRef}
              className="lesson-selection-action tw:fixed tw:z-[55] tw:flex tw:flex-col tw:items-center tw:gap-[6px] tw:max-w-[min(360px,calc(100vw_-_16px))]"
              style={
                popoverPosition
                  ? {
                      left: `min(max(${popoverPosition.left}px, max(8px, env(safe-area-inset-left, 8px))), calc(100vw - ${popoverPosition.width}px - max(8px, env(safe-area-inset-right, 8px))))`,
                      top: `min(max(${popoverPosition.top}px, max(8px, env(safe-area-inset-top, 8px))), calc(100dvh - ${popoverPosition.height}px - max(8px, env(safe-area-inset-bottom, 8px))))`,
                    }
                  : { visibility: 'hidden' }
              }
            >
              <button
                ref={selectionButtonRef}
                type="button"
                className="lesson-selection-action-button tw:box-border tw:min-h-[44px] tw:inline-flex tw:items-center tw:justify-center tw:gap-[8px] tw:rounded-full tw:border-solid tw:border-[rgba(var(--accent-rgb),_0.78)] tw:px-[16px] tw:py-[9px] tw:cursor-pointer tw:bg-(--cta) tw:text-(--text-solid) tw:[border-width:1px] tw:[font:inherit] tw:[font-weight:750] tw:shadow-[0_8px_24px_rgba(0,0,0,0.22)] tw:focus-visible:outline-[3px] tw:focus-visible:outline-solid tw:focus-visible:outline-(--accent-soft) tw:focus-visible:outline-offset-[3px]"
                aria-label="Спросить ИИ о выделенном фрагменте"
                aria-describedby={
                  selectionError ? `${chatPanelId}-selection-error` : undefined
                }
                onPointerDown={(event) => event.preventDefault()}
                onClick={askAboutSelection}
                disabled={!chatProps.courseId || !chatProps.courseVersionId}
              >
                <span aria-hidden="true">✦</span>
                Спросить ИИ
              </button>
              {!chatProps.courseId || !chatProps.courseVersionId ? (
                <p
                  className="tw:m-0! tw:max-w-[min(360px,calc(100vw_-_16px))] tw:rounded-[12px] tw:border-solid tw:bg-(--panel-bg) tw:px-[12px] tw:py-[8px] tw:text-[12px] tw:leading-[1.4] tw:text-(--text) tw:[border-width:1px] tw:[border-color:var(--line)]"
                  role="status"
                >
                  Чат наставника недоступен: не определён курс или версия курса.
                </p>
              ) : null}
              {selectionError ? (
                <p
                  id={`${chatPanelId}-selection-error`}
                  className="tw:m-0! tw:max-w-[min(360px,calc(100vw_-_16px))] tw:rounded-[12px] tw:border-solid tw:bg-(--panel-bg) tw:px-[12px] tw:py-[8px] tw:text-[12px] tw:leading-[1.4] tw:text-(--text) tw:[border-width:1px] tw:[border-color:var(--line)] tw:shadow-[0_8px_24px_rgba(0,0,0,0.18)]"
                  role="alert"
                >
                  {selectionError}
                </p>
              ) : null}
            </div>,
            document.body,
          )
        : null}

      {chatEnabled && hasUnreadResponse && !isChatOpen ? (
        <button
          type="button"
          className="lesson-chat-unread-button tw:fixed tw:z-[45] tw:right-[max(16px,_env(safe-area-inset-right))] tw:bottom-[max(16px,_env(safe-area-inset-bottom))] tw:min-h-[44px] tw:inline-flex tw:items-center tw:gap-[8px] tw:rounded-full tw:border-solid tw:border-(--accent-soft) tw:bg-(--cta) tw:px-[16px] tw:py-[10px] tw:font-semibold tw:text-(--text-solid) tw:shadow-[0_8px_24px_rgba(0,0,0,0.22)] tw:[border-width:1px] tw:focus-visible:outline-[3px] tw:focus-visible:outline-solid tw:focus-visible:outline-(--accent-soft) tw:focus-visible:outline-offset-[3px]"
          onClick={openChat}
          aria-haspopup="dialog"
          aria-controls={chatPanelId}
          aria-label="Открыть новый ответ ИИ"
        >
          Ответ ИИ готов
        </button>
      ) : null}

      {chatEnabled ? (
        <LessonAiChat
          key={chatKey}
          {...chatProps}
          contextualRequest={contextualRequest}
          onContextualRequestStarted={(requestId) => {
            setContextualRequest((request) =>
              request?.id === requestId ? null : request,
            );
          }}
          chatInstanceKey={chatInstanceKey}
          panelId={chatPanelId}
          isOpen={isChatOpen}
          onClose={closeChat}
          onAssistantResponse={markResponseAsUnread}
        />
      ) : null}
    </div>
  );
}
