import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { usePersistenceScope } from '@/entities/session';
import { useLocalState } from '@/shared/lib/storage';
import { ConfirmDialog } from '@/shared/ui/confirm-dialog';
import {
  canStartContextualRequest,
  contextualRequestKey,
  type ContextualRequestIdentity,
} from './contextual-request';
import {
  createAgentConversationKey,
  MAX_AGENT_MESSAGE_LENGTH,
  useAgentStore,
} from '@/entities/agent-chat';
import {
  AiChatPanel,
  ChatButton,
  ChatComposer,
  ChatEmpty,
  ChatIconButton,
  ChatMessage,
  ChatNotice,
  ChatQuickReplies,
  ChatThread,
  ChatTyping,
  IconDownload,
  IconNewChat,
} from '@/shared/ui/ai-chat';

const QUICK_PROMPTS = [
  'Объяснить проще',
  'Привести пример',
  'Составить краткий конспект',
  'Помочь с практическим заданием',
];

export interface LessonAiChatProps {
  courseId: string;
  courseVersionId?: string;
  lessonId?: string;
  lessonTitle?: string;
  contentBlocks?: unknown[];
  onDownloadSummary?: () => void;
  panelId: string;
  focusOnOpen?: boolean;
  isOpen: boolean;
  onClose: () => void;
  onAssistantResponse?: () => void;
  chatInstanceKey?: string;
  contextualRequest?: ContextualRequestIdentity | null;
  onContextualRequestStarted?: (requestId: number) => void;
}

/** Чат с ИИ-наставником по материалам урока — в общей панели ИИ-чата справа. */
export function LessonAiChat({
  courseId,
  courseVersionId,
  lessonId,
  lessonTitle,
  contentBlocks = [],
  onDownloadSummary,
  panelId,
  isOpen,
  onClose,
  onAssistantResponse,
  chatInstanceKey = '',
  contextualRequest,
  onContextualRequestStarted,
}: LessonAiChatProps) {
  const scope = usePersistenceScope();
  const inputRef = useRef<HTMLTextAreaElement | null>(null);
  const latestAssistantMessageRef = useRef<string | null>(null);
  const didObserveMessagesRef = useRef(false);
  const handledContextRequestRef = useRef<string | null>(null);
  const conversationKey = useMemo(
    () =>
      createAgentConversationKey(
        'mentor',
        courseId,
        `${courseVersionId || 'unresolved'}:${lessonId || ''}`,
        scope,
      ),
    [courseId, courseVersionId, lessonId, scope],
  );
  const [inputValue, setInputValue] = useLocalState(
    `mentor-input:${conversationKey}`,
    '',
  );
  const conversation = useAgentStore(
    (state) => state.conversations[conversationKey],
  );
  const initializeConversation = useAgentStore(
    (state) => state.initializeConversation,
  );
  const sendAgentMessage = useAgentStore((state) => state.sendMessage);
  const cancelRequest = useAgentStore((state) => state.cancelRequest);
  const clearConversation = useAgentStore((state) => state.clearConversation);
  const [isClearConfirmOpen, setIsClearConfirmOpen] = useState(false);
  const messages = useMemo(
    () => conversation?.messages || [],
    [conversation?.messages],
  );
  const isSending = conversation?.status === 'loading';
  const lastMessage = messages[messages.length - 1];

  useEffect(() => {
    initializeConversation({
      key: conversationKey,
      agent: 'mentor',
      courseId,
    });
  }, [conversationKey, courseId, initializeConversation]);

  // Ответ пришёл, пока чат закрыт, — кнопка открытия подсвечивается.
  useEffect(() => {
    const latestAssistantMessage = [...messages]
      .reverse()
      .find((message) => message.role === 'assistant');
    const latestAssistantMessageId = latestAssistantMessage?.id || null;

    if (!didObserveMessagesRef.current) {
      didObserveMessagesRef.current = true;
      latestAssistantMessageRef.current = latestAssistantMessageId;
      return;
    }

    if (
      latestAssistantMessageId &&
      latestAssistantMessageId !== latestAssistantMessageRef.current
    ) {
      latestAssistantMessageRef.current = latestAssistantMessageId;
      if (!isOpen) onAssistantResponse?.();
    }
  }, [isOpen, messages, onAssistantResponse]);

  const sendMessage = useCallback(
    async (
      value: string = inputValue,
      retryLastUserMessage = false,
      onStarted?: () => void,
      displayContent?: string,
    ): Promise<boolean> => {
      const prompt = value.trim();
      const currentConversation =
        useAgentStore.getState().conversations[conversationKey];
      if (
        !prompt ||
        currentConversation?.status === 'loading' ||
        !courseId ||
        !courseVersionId
      ) {
        return false;
      }

      if (prompt.length > MAX_AGENT_MESSAGE_LENGTH) {
        setInputValue(prompt);
        return false;
      }

      setInputValue('');
      try {
        const request = sendAgentMessage({
          key: conversationKey,
          agent: 'mentor',
          courseId,
          versionId: courseVersionId,
          content: prompt,
          displayContent,
          contentBlocks,
          retryLastUserMessage,
        });
        onStarted?.();
        await request;
        return true;
      } catch {
        setInputValue((current) => current || prompt);
        return false;
      }
    },
    [
      contentBlocks,
      conversationKey,
      courseId,
      courseVersionId,
      inputValue,
      sendAgentMessage,
      setInputValue,
    ],
  );

  const requestKey = contextualRequest
    ? contextualRequestKey(contextualRequest)
    : null;

  useEffect(() => {
    if (
      !contextualRequest ||
      !canStartContextualRequest({
        request: contextualRequest,
        conversationKey,
        chatInstanceKey,
        isOpen,
        isBusy: isSending,
        hasCourseIds: Boolean(courseId && courseVersionId),
        handledRequestKey: handledContextRequestRef.current,
      })
    ) {
      return;
    }
    void sendMessage(
      contextualRequest.content,
      false,
      () => {
        handledContextRequestRef.current = requestKey;
        onContextualRequestStarted?.(contextualRequest.id);
      },
      contextualRequest.displayContent,
    );
  }, [
    chatInstanceKey,
    contextualRequest,
    conversationKey,
    courseId,
    courseVersionId,
    isOpen,
    isSending,
    onContextualRequestStarted,
    requestKey,
    sendMessage,
  ]);

  return (
    <AiChatPanel
      id={panelId}
      open={isOpen}
      onClose={onClose}
      tag="Урок"
      title={lessonTitle || 'Материалы урока'}
      initialFocusRef={inputRef}
      className="lesson-page-ai-chat tw:box-border tw:max-1024:[padding-top:env(safe-area-inset-top)] tw:max-1024:[padding-right:env(safe-area-inset-right)] tw:max-1024:[padding-bottom:env(safe-area-inset-bottom)] tw:max-1024:[padding-left:env(safe-area-inset-left)]"
      headerActions={
        <>
          {messages.length > 0 ? (
            <ChatIconButton
              label="Очистить чат"
              onClick={() => setIsClearConfirmOpen(true)}
            >
              <IconNewChat />
            </ChatIconButton>
          ) : null}
          {onDownloadSummary ? (
            <ChatIconButton
              label="Сохранить конспект урока в PDF"
              onClick={onDownloadSummary}
            >
              <IconDownload />
            </ChatIconButton>
          ) : null}
        </>
      }
    >
      <ChatThread
        busy={isSending}
        scrollKey={`${messages.length}:${isSending}:${isOpen}`}
        centered={messages.length === 0 && !isSending}
        label="Переписка с ИИ по уроку"
      >
        {messages.length === 0 && !isSending ? (
          <ChatEmpty
            title="Чем помочь по этому уроку?"
            text="Спросите о сложном месте или выберите быстрый запрос."
          >
            <ChatQuickReplies
              className="tw:justify-center"
              options={QUICK_PROMPTS}
              onPick={(prompt) => {
                void sendMessage(prompt);
                inputRef.current?.focus({ preventScroll: true });
              }}
              disabled={isSending || !courseId || !courseVersionId}
              label="Быстрые запросы"
            />
          </ChatEmpty>
        ) : null}
        {messages.map((message) => (
          <ChatMessage
            key={message.id}
            role={message.role}
            text={message.text}
          />
        ))}
        {isSending ? <ChatTyping label="Готовлю ответ…" /> : null}
        {conversation?.error ? (
          <ChatNotice
            tone="error"
            actions={
              conversation.status === 'error' &&
              lastMessage?.role === 'user' ? (
                <ChatButton
                  variant="secondary"
                  size="sm"
                  onClick={() =>
                    void sendMessage(
                      lastMessage.requestContent || lastMessage.text,
                      true,
                    )
                  }
                  disabled={isSending}
                >
                  Повторить
                </ChatButton>
              ) : null
            }
          >
            {conversation.error}
          </ChatNotice>
        ) : null}
      </ChatThread>
      <ChatComposer
        value={inputValue}
        onChange={setInputValue}
        onSubmit={() => sendMessage()}
        busy={isSending}
        onStop={() => cancelRequest(conversationKey)}
        disabled={!courseId || !courseVersionId}
        textareaRef={inputRef}
        placeholder={
          isSending ? 'Можно написать следующий вопрос…' : 'Спросите про урок…'
        }
        ariaLabel="Сообщение для ИИ"
      />
      <ConfirmDialog
        open={isClearConfirmOpen}
        danger
        title="Очистить чат?"
        description="Вся переписка с ИИ по этому уроку удалится. Отменить это нельзя."
        confirmLabel="Очистить"
        busyLabel="Очищаем..."
        onCancel={() => setIsClearConfirmOpen(false)}
        onConfirm={() => {
          clearConversation(conversationKey);
          setIsClearConfirmOpen(false);
        }}
      />
    </AiChatPanel>
  );
}
