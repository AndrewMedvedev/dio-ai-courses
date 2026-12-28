import { toText } from '@/shared/lib/text';
import { usePersistenceScope } from '@/entities/session';
import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ChangeEvent,
} from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ChatButton,
  ChatCard,
  ChatComposer,
  ChatEmpty,
  ChatIconButton,
  ChatMarkdown,
  ChatMessage,
  ChatNotice,
  ChatThread,
  ChatTyping,
  GenerationControl,
  IconNewChat,
} from '@/shared/ui/ai-chat';
import { ConfirmDialog } from '@/shared/ui/confirm-dialog';
import { cancelAndResolveGeneration } from '@/entities/course';
import { isAgentMockEnabled } from '@/shared/lib/agent-mock';
import {
  CONFIRM_LAUNCH_MESSAGE,
  getLastAssistantMessage,
  isAwaitingLaunchConfirmation,
  looksLikeLaunchConfirmation,
  createAgentConversationKey,
  createInitialGenerationState,
  useAgentStore,
  type GenerationPatch,
} from '@/entities/agent-chat';

import { intakeQuestions } from '../config/intake-questions';
import {
  DOCUMENT_ALLOWED_EXTENSION,
  DOCUMENT_ALLOWED_EXTENSIONS_LABEL,
  DOCUMENT_MAX_SIZE_BYTES,
  saveDocument,
} from '@/shared/api';
import { DocumentLibraryDialog } from './DocumentLibraryDialog';
import { getCourseVersion, getGenerationSession } from '@/entities/course';
import { useLocalState, useStoredFiles } from '@/shared/lib/storage';
import {
  estimateProgress,
  extractCourseId,
  getStatusErrorMessage,
  normalizeCourseStatus,
  normalizeGenerationResponse,
} from '../lib/generation-response';
import {
  clearGenerationState,
  createUuid,
  readGenerationState,
  writeGenerationState,
} from '../model/generation-storage';

const MAX_FILES = 5;

const COURSE_GENERATION_POLLING_INTERVAL_MS = 10_000;
const COURSE_GENERATION_NOT_FOUND_GRACE_MS = 25 * 60 * 1000;
const PROGRESS_TICK_MS = 500;
const NOT_FOUND_STATUS = 404;

interface UploadedFile {
  id: string;
  name: string;
  sizeKb: number;
  file: File;
}

interface GenerationStart {
  taskId: string | null;
  courseId: string | null;
  chatId?: string | null;
  startedAt?: string;
}

/** Чат создания курса: бриф с ИИ-интервьюером, запуск генерации и слежение за ней. */
export function CreatorChatView() {
  const navigate = useNavigate();
  const scope = usePersistenceScope();
  const [courseId, setCourseId] = useLocalState(
    `creator-active:${scope}`,
    createUuid,
  );
  // Текст, который уйдёт агенту после подтверждения запуска генерации.
  const [confirmLaunchText, setConfirmLaunchText] = useState<string | null>(
    null,
  );
  const [isClearConfirmOpen, setIsClearConfirmOpen] = useState(false);
  const conversationKey = useMemo(
    () => createAgentConversationKey('interviewer', courseId, '', scope),
    [courseId, scope],
  );
  const conversation = useAgentStore(
    (state) => state.conversations[conversationKey],
  );
  const initializeConversation = useAgentStore(
    (state) => state.initializeConversation,
  );
  const appendAgentMessage = useAgentStore((state) => state.appendMessage);
  const sendAgentMessage = useAgentStore((state) => state.sendMessage);

  const clearConversation = useAgentStore((state) => state.clearConversation);
  const cancelRequest = useAgentStore((state) => state.cancelRequest);
  const setConversationChatId = useAgentStore((state) => state.setChatId);
  const storeGeneration = useAgentStore(
    (state) => state.generations[conversationKey],
  );
  const setGeneration = useAgentStore((state) => state.setGeneration);
  const resetGeneration = useAgentStore((state) => state.resetGeneration);
  const defaultGeneration = useMemo(createInitialGenerationState, []);
  const generation = storeGeneration || defaultGeneration;
  const messages = conversation?.messages || [];
  const isThinking = conversation?.status === 'loading';
  const draftKey = `creator-draft:${scope}:${courseId}`;
  const [stepIndex, setStepIndex] = useLocalState(`${draftKey}:step`, 0);
  const [, setAnswers] = useLocalState<Record<string, string>>(
    `${draftKey}:answers`,
    {},
  );
  const [inputValue, setInputValue] = useLocalState(`${draftKey}:input`, '');
  const [uploadedFiles, setUploadedFiles, filesReady] =
    useStoredFiles<UploadedFile>(draftKey);
  const hasGenerationStarted = generation.hasStarted;
  const isGenerating = generation.isGenerating;
  const generationProgress = generation.progress;

  const [fileUploadError, setFileUploadError] = useState('');
  const [isUploadingFiles, setIsUploadingFiles] = useState(false);
  const [isLibraryOpen, setIsLibraryOpen] = useState(false);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const pollingTimerRef = useRef<number | null>(null);
  const progressTimerRef = useRef<number | null>(null);
  const statusRequestControllerRef = useRef<AbortController | null>(null);
  const statusRequestInFlightRef = useRef(false);
  const hasReceivedGenerationStatusRef = useRef(false);

  const isGenerationComplete =
    hasGenerationStarted &&
    !isGenerating &&
    generation.courseStatus === 'completed' &&
    generationProgress >= 100;
  const currentQuestion = intakeQuestions[stepIndex] || null;

  const updateGeneration = useCallback(
    (patch: GenerationPatch) => setGeneration(conversationKey, patch),
    [conversationKey, setGeneration],
  );

  const pushAssistantMessage = useCallback(
    (text: string) => {
      appendAgentMessage(conversationKey, 'assistant', text);
    },
    [appendAgentMessage, conversationKey],
  );

  useEffect(() => {
    initializeConversation({
      key: conversationKey,
      agent: 'interviewer',
      courseId,
    });
    return () => cancelRequest(conversationKey);
  }, [cancelRequest, conversationKey, courseId, initializeConversation]);

  const stopGenerationTimers = useCallback(() => {
    if (pollingTimerRef.current) {
      window.clearInterval(pollingTimerRef.current);
      pollingTimerRef.current = null;
    }
    if (progressTimerRef.current) {
      window.clearInterval(progressTimerRef.current);
      progressTimerRef.current = null;
    }
    statusRequestControllerRef.current?.abort();
    statusRequestControllerRef.current = null;
    statusRequestInFlightRef.current = false;
  }, []);

  const finishGeneration = useCallback(
    (status = 'draft') => {
      stopGenerationTimers();
      const current = useAgentStore.getState().getGeneration(conversationKey);
      writeGenerationState(
        {
          versionId: courseId,
          chatId: conversation?.chatId || null,
          taskId: current.taskId,
          generatedCourseId: current.generatedCourseId,
          generationStartedAt: current.startedAt || new Date().toISOString(),
          status: 'completed',
        },
        scope,
      );
      updateGeneration({
        isGenerating: false,
        hasStarted: true,
        courseStatus: normalizeCourseStatus(status),
        progress: 100,
        error: '',
        status:
          'Курс сгенерирован! Он находится в профиле в разделе «Мои курсы».',
      });
      pushAssistantMessage(
        'Курс сгенерирован! Он находится в профиле в разделе «Мои курсы».',
      );
    },
    [
      courseId,
      conversation?.chatId,
      conversationKey,
      scope,
      pushAssistantMessage,
      stopGenerationTimers,
      updateGeneration,
    ],
  );

  const startProgressSimulation = useCallback(
    (startedAt: string | null | undefined) => {
      if (progressTimerRef.current) {
        window.clearInterval(progressTimerRef.current);
      }
      const tick = () => {
        const nextProgress = estimateProgress(startedAt);
        updateGeneration((current) => ({
          progress: Math.max(current.progress, nextProgress),
        }));
      };
      tick();
      progressTimerRef.current = window.setInterval(tick, PROGRESS_TICK_MS);
    },
    [updateGeneration],
  );

  const resolveCreatedCourse = useCallback(async () => {
    const requestId = useAgentStore
      .getState()
      .getGeneration(conversationKey).startedAt;
    try {
      const version = await getCourseVersion(courseId, { cache: 'no-store' });
      const current = useAgentStore.getState().getGeneration(conversationKey);
      if (!current.hasStarted || current.startedAt !== requestId) return;
      updateGeneration({ generatedCourseId: version.courseId, error: '' });
      writeGenerationState(
        {
          versionId: courseId,
          chatId: conversation?.chatId || null,
          taskId: current.taskId,
          generatedCourseId: version.courseId,
          generationStartedAt: current.startedAt || new Date().toISOString(),
          status: 'completed',
        },
        scope,
      );
    } catch {
      const current = useAgentStore.getState().getGeneration(conversationKey);
      if (current.hasStarted && current.startedAt === requestId)
        updateGeneration({
          error: 'Курс создан, но данные для открытия пока не получены.',
          status: 'Генерация завершена. Повторите получение данных курса.',
        });
    }
  }, [
    courseId,
    conversation?.chatId,
    conversationKey,
    scope,
    updateGeneration,
  ]);

  const checkStatusOnce = useCallback(async () => {
    if (statusRequestInFlightRef.current) return false;

    const currentGeneration = useAgentStore
      .getState()
      .getGeneration(conversationKey);
    const statusLookupId = currentGeneration.taskId;
    if (!statusLookupId) {
      stopGenerationTimers();
      clearGenerationState(courseId, scope);
      updateGeneration({
        isGenerating: false,
        error: 'Не удалось проверить статус генерации курса.',
        status: 'Не удалось проверить статус генерации курса.',
      });
      pushAssistantMessage('Не удалось проверить статус генерации курса.');
      return true;
    }

    statusRequestInFlightRef.current = true;
    const controller = new AbortController();
    statusRequestControllerRef.current = controller;

    try {
      const { status } = await getGenerationSession(statusLookupId, {
        signal: controller.signal,
      });
      const normalizedStatus = normalizeCourseStatus(status);
      const latestGeneration = useAgentStore
        .getState()
        .getGeneration(conversationKey);
      if (
        latestGeneration.taskId !== currentGeneration.taskId ||
        latestGeneration.startedAt !== currentGeneration.startedAt
      )
        return true;
      if (
        latestGeneration.courseStatus === 'cancelling' &&
        (normalizedStatus === 'running' || normalizedStatus === 'pending')
      )
        return false;

      if (['pending', 'running', 'cancelling'].includes(normalizedStatus)) {
        hasReceivedGenerationStatusRef.current = true;
        updateGeneration({
          courseStatus: normalizedStatus,
          error: '',
          status:
            normalizedStatus === 'cancelling'
              ? 'Останавливаем генерацию…'
              : 'Курс генерируется. Мы сообщим, когда он будет готов.',
        });
        if (normalizedStatus === 'cancelling') {
          writeGenerationState(
            {
              versionId: courseId,
              chatId: conversation?.chatId || null,
              taskId: currentGeneration.taskId,
              generatedCourseId: null,
              generationStartedAt:
                currentGeneration.startedAt || new Date().toISOString(),
              status: 'cancelling',
            },
            scope,
          );
        }
        return false;
      }
      if (normalizedStatus === 'completed') {
        hasReceivedGenerationStatusRef.current = true;
        try {
          const version = await getCourseVersion(courseId, {
            signal: controller.signal,
          });
          const latest = useAgentStore
            .getState()
            .getGeneration(conversationKey);
          if (
            controller.signal.aborted ||
            latest.taskId !== currentGeneration.taskId ||
            latest.startedAt !== currentGeneration.startedAt
          )
            return true;
          finishGeneration('completed');
          updateGeneration({ generatedCourseId: version.courseId, error: '' });
          writeGenerationState(
            {
              versionId: courseId,
              chatId: conversation?.chatId || null,
              taskId: currentGeneration.taskId,
              generatedCourseId: version.courseId,
              generationStartedAt:
                currentGeneration.startedAt || new Date().toISOString(),
              status: 'completed',
            },
            scope,
          );
        } catch {
          if (!controller.signal.aborted) {
            finishGeneration('completed');
            updateGeneration({
              error: 'Курс создан, но данные для открытия пока не получены.',
              status: 'Генерация завершена. Повторите получение данных курса.',
            });
          }
        }
        return true;
      }
      if (normalizedStatus === 'cancelled') {
        stopGenerationTimers();
        updateGeneration({
          isGenerating: false,
          courseStatus: 'cancelled',
          progress: 0,
          error: '',
          status: 'Генерация остановлена.',
        });
        writeGenerationState(
          {
            versionId: courseId,
            chatId: conversation?.chatId || null,
            taskId: currentGeneration.taskId,
            generatedCourseId: null,
            generationStartedAt:
              currentGeneration.startedAt || new Date().toISOString(),
            status: 'cancelled',
          },
          scope,
        );
        return true;
      }
      if (normalizedStatus === 'failed')
        throw new Error('Курс не был создан. Попробуйте ещё раз.');
      updateGeneration({
        courseStatus: normalizedStatus,
        status: 'Курс генерируется. Мы сообщим, когда он будет готов.',
      });
      return false;
    } catch (error) {
      if (controller.signal.aborted) return true;
      const latestGeneration = useAgentStore
        .getState()
        .getGeneration(conversationKey);
      if (
        latestGeneration.taskId !== currentGeneration.taskId ||
        latestGeneration.startedAt !== currentGeneration.startedAt
      )
        return true;

      if ((error as { status?: number } | null)?.status === NOT_FOUND_STATUS) {
        const started = Date.parse(currentGeneration.startedAt || '');
        const elapsed = Number.isFinite(started) ? Date.now() - started : 0;
        const shouldKeepPolling =
          !hasReceivedGenerationStatusRef.current &&
          elapsed < COURSE_GENERATION_NOT_FOUND_GRACE_MS;

        if (shouldKeepPolling) {
          updateGeneration({
            courseStatus: 'not_found',
            error: '',
            status: 'Готовим курс к созданию.',
          });
          return false;
        }

        stopGenerationTimers();
        clearGenerationState(courseId, scope);
        updateGeneration({
          isGenerating: false,
          hasStarted: false,
          taskId: null,
          generatedCourseId: null,
          courseStatus: 'not_found',
          progress: 0,
          startedAt: null,
          error: 'Не удалось создать курс.',
          status: 'Не удалось создать курс.',
        });
        pushAssistantMessage('Не удалось создать курс.');
        return true;
      }

      console.error('Не удалось получить статус генерации курса', error);
      const errorMessage = getStatusErrorMessage(error);
      const shouldStopPolling = true;

      updateGeneration({
        isGenerating: !shouldStopPolling,
        error: errorMessage,
        status: errorMessage,
      });

      if (shouldStopPolling) {
        stopGenerationTimers();
        clearGenerationState(courseId, scope);
        pushAssistantMessage(errorMessage);
        return true;
      }

      return false;
    } finally {
      if (statusRequestControllerRef.current === controller) {
        statusRequestControllerRef.current = null;
      }
      statusRequestInFlightRef.current = false;
    }
  }, [
    conversationKey,
    conversation?.chatId,
    courseId,
    finishGeneration,
    scope,
    pushAssistantMessage,
    stopGenerationTimers,
    updateGeneration,
  ]);

  const startStatusPolling = useCallback(async () => {
    if (pollingTimerRef.current) {
      window.clearInterval(pollingTimerRef.current);
      pollingTimerRef.current = null;
    }
    const finished = await checkStatusOnce();
    if (finished) return;
    pollingTimerRef.current = window.setInterval(() => {
      void checkStatusOnce();
    }, COURSE_GENERATION_POLLING_INTERVAL_MS);
  }, [checkStatusOnce]);

  const beginGeneration = useCallback(
    ({
      taskId: nextTaskId,
      courseId: nextGeneratedCourseId,
      chatId: nextChatId,
      startedAt = new Date().toISOString(),
    }: GenerationStart) => {
      hasReceivedGenerationStatusRef.current = false;
      const savedGeneratedCourseId = useAgentStore
        .getState()
        .getGeneration(conversationKey).generatedCourseId;
      const generationCourseId =
        nextGeneratedCourseId || savedGeneratedCourseId;
      updateGeneration({
        taskId: nextTaskId || null,
        generatedCourseId: generationCourseId || null,
        startedAt,
        hasStarted: true,
        isGenerating: true,
        courseStatus: 'in_generation',
        progress: estimateProgress(startedAt),
        status: 'Курс генерируется. Это может занять несколько минут.',
        error: '',
      });
      writeGenerationState(
        {
          versionId: courseId,
          chatId: nextChatId || conversation?.chatId || null,
          taskId: nextTaskId || null,
          generatedCourseId: generationCourseId || null,
          generationStartedAt: startedAt,
          status: 'in_generation',
        },
        scope,
      );
      startProgressSimulation(startedAt);
      void startStatusPolling();
    },
    [
      conversation?.chatId,
      conversationKey,
      courseId,
      scope,
      startProgressSimulation,
      startStatusPolling,
      updateGeneration,
    ],
  );

  const getFileValidationError = (file: File | null | undefined) => {
    if (!file) return 'Файл не выбран.';
    if (file.size > DOCUMENT_MAX_SIZE_BYTES) {
      return 'Размер файла не должен превышать 30 МБ.';
    }
    if (!DOCUMENT_ALLOWED_EXTENSION.test(file.name || '')) {
      return `Поддерживаются файлы ${DOCUMENT_ALLOWED_EXTENSIONS_LABEL}.`;
    }
    return '';
  };

  const uploadAllFiles = async () => {
    if (uploadedFiles.length === 0) {
      return true;
    }

    const validationErrors = uploadedFiles
      .map((uploadedFile) => ({
        name: uploadedFile.name,
        error: getFileValidationError(uploadedFile.file),
      }))
      .filter((item) => item.error);

    if (validationErrors.length > 0) {
      setFileUploadError(
        validationErrors
          .map((item) => `${item.name}: ${item.error}`)
          .join('\n'),
      );
      return false;
    }

    setIsUploadingFiles(true);
    setFileUploadError('');
    updateGeneration({ status: 'Загружаю материалы в базу знаний...' });

    const results = await Promise.allSettled(
      uploadedFiles.map((uploadedFile) => saveDocument(uploadedFile.file)),
    );
    const successfulFiles = results.flatMap((result, index) => {
      if (result.status !== 'fulfilled') return [];
      if (result.value.warning.trim())
        pushAssistantMessage(
          `Предупреждение для ${uploadedFiles[index].name}: ${result.value.warning}`,
        );
      return [uploadedFiles[index].id];
    });
    if (successfulFiles.length > 0) {
      setUploadedFiles((files) =>
        files.filter((file) => !successfulFiles.includes(file.id)),
      );
    }
    const failedUploads = results
      .map((result, index) => ({ result, file: uploadedFiles[index] }))
      .filter(({ result }) => result.status === 'rejected')
      .map(({ result, file }) => {
        const error = (result as PromiseRejectedResult).reason as {
          userMessage?: string;
          message?: string;
          status?: number;
        } | null;
        const reason =
          error?.userMessage ||
          error?.message ||
          (Number(error?.status) >= 500
            ? 'Ошибка сервера при загрузке файла. Попробуйте ещё раз.'
            : 'Не удалось загрузить файл.');
        return `${file.name}: ${reason}`;
      });

    setIsUploadingFiles(false);

    if (failedUploads.length > 0) {
      setFileUploadError(failedUploads.join('\n'));
      return false;
    }

    return true;
  };

  useEffect(
    () => () => {
      stopGenerationTimers();
    },
    [stopGenerationTimers],
  );

  useEffect(() => {
    const savedGeneration = readGenerationState(courseId, scope);
    if (!savedGeneration) return;

    setConversationChatId(conversationKey, savedGeneration.chatId || null);
    if (savedGeneration.status === 'cancelled') {
      updateGeneration({
        taskId: savedGeneration.taskId,
        generatedCourseId: null,
        startedAt: savedGeneration.generationStartedAt,
        hasStarted: true,
        isGenerating: false,
        courseStatus: 'cancelled',
        progress: 0,
        status: 'Генерация остановлена.',
        error: '',
      });
      return;
    }
    if (savedGeneration.status === 'completed') {
      updateGeneration({
        taskId: savedGeneration.taskId || null,
        generatedCourseId: savedGeneration.generatedCourseId || null,
        startedAt: savedGeneration.generationStartedAt || null,
        hasStarted: true,
        isGenerating: false,
        courseStatus: 'completed',
        progress: 100,
        status: 'Генерация завершена.',
        error: '',
      });
      if (!savedGeneration.generatedCourseId) void resolveCreatedCourse();
      return;
    }
    updateGeneration({
      taskId: savedGeneration.taskId || null,
      generatedCourseId: savedGeneration.generatedCourseId || null,
      startedAt: savedGeneration.generationStartedAt || null,
      hasStarted: true,
      isGenerating: true,
      courseStatus:
        savedGeneration.status === 'cancelling'
          ? 'cancelling'
          : 'in_generation',
      progress:
        savedGeneration.status === 'cancelling'
          ? 0
          : estimateProgress(savedGeneration.generationStartedAt),
      status:
        savedGeneration.status === 'cancelling'
          ? 'Останавливаем генерацию…'
          : 'Курс ещё создаётся.',
      error: '',
    });
    if (savedGeneration.status !== 'cancelling') {
      startProgressSimulation(savedGeneration.generationStartedAt);
    }
    void startStatusPolling();
  }, [
    conversationKey,
    courseId,
    setConversationChatId,
    scope,
    startProgressSimulation,
    startStatusPolling,
    updateGeneration,
    resolveCreatedCourse,
  ]);

  // Из обработчика клика приходит событие, а не текст: это обычная отправка.
  const submitMessage = async (overrideText?: unknown) => {
    const isConfirmedLaunch = typeof overrideText === 'string';
    const text = (
      typeof overrideText === 'string' ? overrideText : inputValue
    ).trim();
    const hasFiles = !isConfirmedLaunch && uploadedFiles.length > 0;

    // Согласие на запуск генерации сначала показываем в окне подтверждения.
    if (
      !isConfirmedLaunch &&
      !hasFiles &&
      awaitingLaunchConfirmation &&
      looksLikeLaunchConfirmation(text)
    ) {
      setConfirmLaunchText(text);
      return;
    }

    if (
      (!text && !hasFiles) ||
      isThinking ||
      isGenerating ||
      isUploadingFiles ||
      !filesReady
    ) {
      return;
    }

    if (fileUploadError && !hasFiles) {
      return;
    }

    const targetQuestion = intakeQuestions[stepIndex] || null;
    const messageText = text || 'Файлы прикреплены';

    if (hasFiles) {
      const filesOk = await uploadAllFiles();
      if (!filesOk) return;
    }

    if (targetQuestion && text) {
      setAnswers((prev) => ({
        ...prev,
        [targetQuestion.id]: text,
      }));
    }

    if (hasFiles) {
      setUploadedFiles([]);
    }

    if (!isConfirmedLaunch) setInputValue('');
    try {
      const response = await sendAgentMessage({
        key: conversationKey,
        agent: 'interviewer',
        courseId,
        versionId: courseId,
        content: messageText,
        emptyResponseMessage: '',
      });
      if (!response) return;

      if (targetQuestion) {
        setStepIndex((current) =>
          Math.min(current + 1, intakeQuestions.length),
        );
      }
      const responseCourseId = extractCourseId(response);
      if (responseCourseId) {
        updateGeneration({ generatedCourseId: responseCourseId });
      }

      const generationResult = normalizeGenerationResponse(response);
      if (generationResult) {
        beginGeneration({
          taskId: generationResult.taskId,
          courseId: generationResult.courseId,
          chatId: response.chatId || conversation?.chatId,
          startedAt: generationResult.startedAt,
        });
      } else if (!toText(response.content ?? '').trim()) {
        beginGeneration({
          taskId: null,
          courseId: null,
          chatId: response.chatId || conversation?.chatId,
        });
      }
    } catch {
      if (!isConfirmedLaunch) setInputValue((current) => current || text);
    }
  };

  const pickFiles = (event: ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(event.target.files || []);
    if (files.length === 0) {
      return;
    }

    const remaining = MAX_FILES - uploadedFiles.length;
    const accepted: File[] = [];
    const existingFileKeys = new Set(
      uploadedFiles.map(
        (uploadedFile) =>
          `${uploadedFile.name}:${uploadedFile.file.size}:${uploadedFile.file.lastModified}`,
      ),
    );
    let skippedByLimit = false;
    let skippedBySize = false;
    let skippedDuplicate = false;

    for (const file of files) {
      if (accepted.length >= remaining) {
        skippedByLimit = true;
        continue;
      }
      const fileKey = `${file.name}:${file.size}:${file.lastModified}`;
      if (existingFileKeys.has(fileKey)) {
        skippedDuplicate = true;
        continue;
      }
      if (file.size > DOCUMENT_MAX_SIZE_BYTES) {
        skippedBySize = true;
        continue;
      }
      if (!DOCUMENT_ALLOWED_EXTENSION.test(file.name || '')) {
        const message = `Поддерживаются файлы ${DOCUMENT_ALLOWED_EXTENSIONS_LABEL}.`;
        setFileUploadError(message);
        pushAssistantMessage(message);
        continue;
      }
      accepted.push(file);
      existingFileKeys.add(fileKey);
    }

    if (skippedByLimit) {
      pushAssistantMessage(
        `Можно прикрепить не более ${MAX_FILES} файлов. Лишние файлы не добавлены.`,
      );
    }
    if (skippedBySize) {
      const message = 'Файл больше 30 МБ не поддерживается и не был добавлен.';
      setFileUploadError(message);
      pushAssistantMessage(message);
    }

    const nextFiles = accepted.map((file, index) => ({
      id: `${file.name}-${Date.now()}-${index}`,
      name: file.name,
      sizeKb: Math.max(1, Math.round(file.size / 1024)),
      file,
    }));

    if (skippedDuplicate) {
      pushAssistantMessage('Повторно выбранные файлы не добавлены.');
    }

    if (nextFiles.length > 0) {
      setFileUploadError('');
      setUploadedFiles((prev) => [...nextFiles, ...prev]);
      setAnswers((prev) => ({
        ...prev,
        materials:
          prev.materials && prev.materials.trim().length > 0
            ? prev.materials
            : 'Файлы прикреплены',
      }));
    }
    event.target.value = '';
  };

  const clearChat = () => {
    stopGenerationTimers();
    clearGenerationState(courseId, scope);
    clearConversation(conversationKey);
    initializeConversation({
      key: conversationKey,
      agent: 'interviewer',
      courseId,
    });
    setStepIndex(0);
    setAnswers({});
    setInputValue('');
    setUploadedFiles([]);
    resetGeneration(conversationKey);
    hasReceivedGenerationStatusRef.current = false;
    setFileUploadError('');
    setIsUploadingFiles(false);
  };

  const awaitingLaunchConfirmation =
    !isGenerating &&
    !hasGenerationStarted &&
    !isThinking &&
    isAwaitingLaunchConfirmation(messages);
  const lastAssistantMessage = getLastAssistantMessage(messages);
  const generatedCourseId = generation.generatedCourseId;

  const startNewChat = () => {
    stopGenerationTimers();
    clearGenerationState(courseId, scope);
    clearConversation(conversationKey);
    setStepIndex(0);
    setAnswers({});
    setInputValue('');
    setUploadedFiles([]);
    resetGeneration(conversationKey);
    hasReceivedGenerationStatusRef.current = false;
    setFileUploadError('');
    setIsUploadingFiles(false);
    setCourseId(createUuid());
  };

  const statusLabel = isUploadingFiles
    ? 'Загружаю файлы…'
    : generation.courseStatus === 'cancelling'
      ? 'Останавливаем генерацию…'
      : isGenerating
        ? 'ИИ собирает курс…'
        : isGenerationComplete
          ? 'Курс готов'
          : generation.error
            ? 'Ошибка генерации'
            : isThinking
              ? 'ИИ отвечает…'
              : 'Диалог активен';
  const canSend =
    filesReady &&
    !isGenerating &&
    !isUploadingFiles &&
    !isThinking &&
    !(Boolean(fileUploadError) && uploadedFiles.length === 0) &&
    (Boolean(inputValue.trim()) || uploadedFiles.length > 0);

  return (
    <section className="creator-chat-shell tw:mt-[10px] tw:grid tw:gap-[16px]">
      <div className="tw:min-w-0">
        <article className="glass-card creator-chat-main tw:relative tw:flex tw:flex-col tw:h-[calc(100dvh_-_140px)] tw:min-h-[320px] tw:max-760:h-[calc(100dvh_-_124px)] tw:max-760:min-h-[280px] tw:rounded-[22px] tw:overflow-hidden tw:[border:1px_solid_var(--glass-border)] tw:dark:[border-color:rgba(var(--accent-rgb),_0.5)] tw:[background:var(--glass-tint)] tw:[box-shadow:var(--glass-shadow),_var(--glass-inset)] tw:[backdrop-filter:blur(var(--glass-blur))] tw:[-webkit-backdrop-filter:blur(var(--glass-blur))]">
          <header className="creator-chat-head tw:flex tw:max-480:grid tw:max-480:grid-cols-[minmax(0,1fr)_auto] tw:max-480:gap-[4px_8px] tw:max-480:px-[12px] tw:items-center tw:justify-between tw:gap-[12px] tw:shrink-0 tw:min-h-[56px] tw:py-[10px] tw:pr-[12px] tw:pl-[18px] tw:[border-bottom:1px_solid_var(--line)]">
            <h2 className="tw:m-0 tw:text-[18px] tw:max-480:text-[16px] tw:wrap-anywhere tw:[font-family:Inter,sans-serif]">
              Создание курса с ИИ
            </h2>
            <span
              role="status"
              className="tw:ml-auto tw:text-[12px] tw:text-(--muted) tw:max-480:col-start-1 tw:max-480:row-start-2 tw:max-480:ml-0"
            >
              {statusLabel}
            </span>
            <ChatIconButton
              className="tw:max-480:col-start-2 tw:max-480:row-start-1 tw:max-480:row-span-2"
              label={
                isGenerationComplete || generation.courseStatus === 'cancelled'
                  ? 'Новый чат'
                  : 'Очистить чат'
              }
              onClick={() =>
                isGenerationComplete || generation.courseStatus === 'cancelled'
                  ? startNewChat()
                  : messages.length > 0
                    ? setIsClearConfirmOpen(true)
                    : clearChat()
              }
              disabled={isGenerating}
            >
              <IconNewChat />
            </ChatIconButton>
          </header>
          <ChatThread
            busy={isThinking || isGenerating}
            scrollKey={`${messages.length}:${isThinking}:${isGenerating}:${isGenerationComplete}:${awaitingLaunchConfirmation}`}
            centered={
              messages.length === 0 && !isThinking && !hasGenerationStarted
            }
            label="Переписка с ИИ-конструктором"
          >
            <div className="tw:w-full tw:mx-auto tw:flex tw:flex-col tw:gap-[18px]">
              {isAgentMockEnabled() ? (
                <ChatNotice tone="info" className="agent-mock-badge">
                  Демо-режим: ответы ИИ имитируются, модель не вызывается. Курс
                  создаётся настоящими запросами к backend.
                </ChatNotice>
              ) : null}
              {messages.length === 0 && !isThinking && !hasGenerationStarted ? (
                <ChatEmpty
                  title="Какой курс создадим?"
                  text="Опишите тему и аудиторию или прикрепите материалы. ИИ задаст пару вопросов, покажет описание курса, и только после подтверждения начнётся генерация."
                />
              ) : null}
              {messages.map((message) => (
                <ChatMessage
                  key={message.id}
                  role={message.role}
                  text={message.text}
                  className="creator-chat-msg"
                  size="md"
                />
              ))}
              {isThinking ? (
                <ChatTyping label="Думаю над следующим уточнением…" />
              ) : null}
              {conversation?.error ? (
                <ChatNotice tone="error">{conversation.error}</ChatNotice>
              ) : null}
              {awaitingLaunchConfirmation ? (
                <ChatCard
                  className="creator-chat-launch"
                  title="Создание курса"
                  actions={
                    <ChatButton
                      variant="primary"
                      onClick={() =>
                        setConfirmLaunchText(CONFIRM_LAUNCH_MESSAGE)
                      }
                    >
                      Проверить описание
                    </ChatButton>
                  }
                >
                  <span className="tw:text-(--muted)">
                    ИИ подготовил структуру курса. Проверьте описание и цели
                    обучения перед запуском.
                  </span>
                </ChatCard>
              ) : null}
              {hasGenerationStarted &&
              generation.courseStatus === 'cancelled' ? (
                <GenerationControl
                  title="Генерация отменена"
                  material="course"
                  state="cancelled"
                  onNewScenario={startNewChat}
                />
              ) : null}
              {hasGenerationStarted && isGenerating ? (
                <GenerationControl
                  title="ИИ собирает структуру программы"
                  material="course"
                  canCancel={
                    !isAgentMockEnabled() && Boolean(generation.taskId)
                  }
                  state={
                    generation.courseStatus === 'cancelling'
                      ? 'cancelling'
                      : 'running'
                  }
                  progress={generationProgress}
                  onCancel={async () => {
                    const taskId = generation.taskId;
                    if (!taskId)
                      throw new Error('Не удалось определить ключ генерации.');
                    const current = useAgentStore
                      .getState()
                      .getGeneration(conversationKey);
                    if (
                      current.taskId !== taskId ||
                      current.startedAt !== generation.startedAt
                    )
                      return;
                    const resolution = await cancelAndResolveGeneration(taskId);
                    const latest = useAgentStore
                      .getState()
                      .getGeneration(conversationKey);
                    if (
                      latest.taskId !== taskId ||
                      latest.startedAt !== current.startedAt ||
                      latest.courseStatus === 'cancelled' ||
                      latest.courseStatus === 'completed' ||
                      latest.courseStatus === 'failed'
                    )
                      return;
                    if (resolution.session.generationKey !== taskId) {
                      throw new Error(
                        'Сервер вернул состояние другого задания.',
                      );
                    }
                    if (resolution.session.status === 'cancelled') {
                      stopGenerationTimers();
                      updateGeneration({
                        isGenerating: false,
                        courseStatus: 'cancelled',
                        progress: 0,
                        error: '',
                        status: 'Генерация отменена.',
                      });
                      writeGenerationState(
                        {
                          versionId: courseId,
                          chatId: conversation?.chatId || null,
                          taskId,
                          generatedCourseId: null,
                          generationStartedAt:
                            current.startedAt || new Date().toISOString(),
                          status: 'cancelled',
                        },
                        scope,
                      );
                    } else if (resolution.session.status === 'cancelling') {
                      if (progressTimerRef.current) {
                        window.clearInterval(progressTimerRef.current);
                        progressTimerRef.current = null;
                      }
                      updateGeneration({
                        courseStatus: 'cancelling',
                        status: 'Останавливаем генерацию…',
                      });
                      writeGenerationState(
                        {
                          versionId: courseId,
                          chatId: conversation?.chatId || null,
                          taskId,
                          generatedCourseId: null,
                          generationStartedAt:
                            current.startedAt || new Date().toISOString(),
                          status: 'cancelling',
                        },
                        scope,
                      );
                    } else if (
                      resolution.session.status === 'pending' ||
                      resolution.session.status === 'running'
                    ) {
                      updateGeneration({
                        courseStatus: resolution.session.status,
                        status:
                          'Курс генерируется. Мы сообщим, когда он будет готов.',
                      });
                      if (resolution.requestError)
                        throw resolution.requestError;
                    }
                    // completed / failed remain under the existing status poller,
                    // which owns their success and failure flows.
                  }}
                />
              ) : null}

              {isGenerationComplete ? (
                <ChatCard
                  className="creator-chat-done"
                  role="status"
                  title="Курс готов"
                  actions={
                    <>
                      <ChatButton
                        variant="primary"
                        disabled={!generatedCourseId}
                        onClick={() => {
                          if (generatedCourseId)
                            void navigate(`/course/${generatedCourseId}/edit`);
                        }}
                      >
                        Открыть курс
                      </ChatButton>
                      {!generatedCourseId && (
                        <ChatButton onClick={() => void resolveCreatedCourse()}>
                          Повторить получение курса
                        </ChatButton>
                      )}
                      <ChatButton onClick={startNewChat}>Новый чат</ChatButton>
                    </>
                  }
                >
                  <span className="tw:text-(--muted)">
                    Курс сохранён черновиком. Откройте его, чтобы проверить и
                    отредактировать, или начните новый диалог.
                  </span>
                </ChatCard>
              ) : null}
              <div
                data-help-slot="creator"
                className="tw:w-full tw:min-w-0 tw:max-w-[760px] tw:self-start tw:empty:hidden"
              />
            </div>
          </ChatThread>
          {!isGenerating && !isGenerationComplete ? (
            <div className="tw:w-full tw:px-[18px] tw:pb-[16px]">
              <input
                ref={fileInputRef}
                type="file"
                className="tw:hidden"
                multiple
                accept=".pdf,.docx,.pptx,.xlsx,.md,.html,.txt,.json"
                onChange={pickFiles}
                disabled={isGenerating || isUploadingFiles}
              />
              {fileUploadError ? (
                <ChatNotice
                  tone="error"
                  className="tw:mx-[16px] tw:mb-[4px]"
                  actions={
                    uploadedFiles.length > 0 ? (
                      <ChatButton
                        size="sm"
                        onClick={() => submitMessage()}
                        disabled={
                          isUploadingFiles || isThinking || isGenerating
                        }
                      >
                        {isUploadingFiles ? 'Загружаю…' : 'Повторить загрузку'}
                      </ChatButton>
                    ) : null
                  }
                >
                  {fileUploadError}
                </ChatNotice>
              ) : null}

              <div className="tw:mb-2 tw:px-4">
                <ChatButton
                  size="sm"
                  onClick={() => setIsLibraryOpen(true)}
                  disabled={isThinking || isUploadingFiles || !filesReady}
                >
                  Выбрать из библиотеки
                </ChatButton>
              </div>
              <ChatComposer
                className="creator-chat-composer tw:max-480:px-[6px] tw:[&_.ai-chat-input]:text-[16px] tw:[&_.ai-chat-send]:min-w-[150px] tw:[&_.ai-chat-send]:h-[52px]! tw:[&_.ai-chat-send]:px-[24px]! tw:[&_.ai-chat-send]:text-[18px]! tw:[&_.ai-chat-send]:font-[600]"
                showSendLabel
                sendLabel="Отправить"
                value={inputValue}
                onChange={(value) => {
                  setInputValue(value);
                  if (fileUploadError && uploadedFiles.length === 0) {
                    setFileUploadError('');
                  }
                }}
                onSubmit={() => submitMessage()}
                canSubmit={canSend}
                busy={isThinking || isUploadingFiles}
                disabled={isGenerating}
                placeholder={
                  currentQuestion?.placeholder ||
                  'Опишите курс: тема, для кого, сколько времени'
                }
                onAttach={() => fileInputRef.current?.click()}
                attachLabel="Прикрепить файлы"
                attachDisabled={isUploadingFiles || !filesReady}
                files={uploadedFiles.map((file) => ({
                  id: file.id,
                  name: file.name,
                  meta: `${file.sizeKb} КБ`,
                }))}
                onRemoveFile={
                  isUploadingFiles
                    ? undefined
                    : (id) =>
                        setUploadedFiles((files) =>
                          files.filter((file) => file.id !== id),
                        )
                }
                hint="PDF, DOCX, PPTX, XLSX, MD, HTML, TXT или JSON · Enter — отправить, Shift + Enter — новая строка"
                ariaLabel="Сообщение для ИИ"
              />
            </div>
          ) : null}
        </article>
      </div>
      {isLibraryOpen ? (
        <DocumentLibraryDialog
          key={scope}
          scope={scope}
          onCancel={() => setIsLibraryOpen(false)}
          onConfirm={(items) => {
            const names = items.map(
              (item) => item.title?.trim() || 'Документ без названия',
            );
            const duplicateTitles = new Set(
              names.filter((name, index) => names.indexOf(name) !== index),
            );
            const lines = names.map((name) =>
              duplicateTitles.has(name)
                ? `— ${name} (название не уникально)`
                : `— ${name}`,
            );
            setInputValue((current) => {
              const existingLines = new Set(
                current.split(/\r?\n/).map((line) => line.trim()),
              );
              const missingLines = lines.filter(
                (line) => !existingLines.has(line),
              );
              if (missingLines.length === 0) return current;
              const heading =
                'При подготовке курса используй материалы из моей библиотеки:';
              const hasHeading = current
                .split(/\r?\n/)
                .some((line) => line.trim() === heading);
              const addition = `${hasHeading ? '' : `${heading}\n`}${missingLines.join('\n')}`;
              return `${current.trimEnd()}${current.trim() ? '\n\n' : ''}${addition}`;
            });
            setIsLibraryOpen(false);
          }}
        />
      ) : null}
      <ConfirmDialog
        open={confirmLaunchText !== null}
        size="lg"
        eyebrow="Создание курса"
        title="Создать курс по этому описанию?"
        description="Проверьте тему и цели обучения. Если нужно что-то изменить, вернитесь в чат."
        confirmLabel="Создать курс"
        busyLabel="Отправляем..."
        onCancel={() => setConfirmLaunchText(null)}
        onConfirm={async () => {
          const text = confirmLaunchText || CONFIRM_LAUNCH_MESSAGE;
          setConfirmLaunchText(null);
          if (text !== CONFIRM_LAUNCH_MESSAGE) setInputValue('');
          await submitMessage(text);
        }}
      >
        <div className="agent-launch-summary tw:p-[12px_14px] tw:rounded-[14px] tw:max-h-[46vh] tw:overflow-y-auto tw:leading-[1.5] tw:wrap-anywhere tw:[border:1px_solid_var(--app-modal-border)] tw:[background:var(--app-modal-row)] tw:[&_p]:m-[0_0_8px] tw:[&_ul]:m-[0_0_8px] tw:[&_ul]:pl-[20px] tw:[&_ol]:m-[0_0_8px] tw:[&_ol]:pl-[20px]">
          <ChatMarkdown>{lastAssistantMessage?.text || ''}</ChatMarkdown>
        </div>
        <p className="app-modal-note tw:m-[0] tw:text-(--muted) tw:text-[0.9rem]">
          После подтверждения начнётся подготовка курса. Страницу можно закрыть
          — работа продолжится.
        </p>
      </ConfirmDialog>

      <ConfirmDialog
        open={isClearConfirmOpen}
        danger
        title="Очистить чат?"
        description="Вся переписка с ИИ по этому курсу удалится. Отменить это нельзя."
        confirmLabel="Очистить"
        busyLabel="Очищаем..."
        onCancel={() => setIsClearConfirmOpen(false)}
        onConfirm={() => {
          clearChat();
          setIsClearConfirmOpen(false);
        }}
      />
    </section>
  );
}
