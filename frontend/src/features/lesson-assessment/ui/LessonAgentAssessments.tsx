import { AttemptResult } from './AttemptResult';
import { AttemptHistory } from './AttemptHistory';
import { BLOCKED_FILE_EXTENSIONS, validateAttachmentFile } from '@/shared/api';
import { useEvaluation } from '../model/use-evaluation';
import { toText } from '@/shared/lib/text';
import { useMemo, useState, type ReactNode } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { CodeEditor } from '@/shared/ui/code-editor';
import { useStoredFiles } from '@/shared/lib/storage';
import { getLessonById } from '@/entities/course';
import { useAssessmentState, resultLabel } from '../model/assessment-state';
import {
  startAssessmentAttempt,
  submitAssessmentPractice,
  submitAssessmentTest,
  refreshAssessmentAfterSubmission,
  type AssessmentUnitType,
} from '../api/assessment-api';
import type {
  AssessmentResult,
  TestAnswers,
  TestQuestion,
} from '../model/types';

const TEXT_EXTENSIONS = [
  '.txt',
  '.md',
  '.py',
  '.js',
  '.ts',
  '.tsx',
  '.jsx',
  '.java',
  '.kt',
  '.go',
  '.rs',
  '.c',
  '.h',
  '.cpp',
  '.hpp',
  '.cs',
  '.php',
  '.rb',
  '.swift',
  '.sql',
  '.json',
  '.html',
  '.css',
  '.sh',
  '.yaml',
  '.yml',
  '.xml',
  '.vue',
  '.scala',
  '.r',
  '.dart',
].filter((ext) => !BLOCKED_FILE_EXTENSIONS.has(ext.slice(1)));

function hasChoices(question: TestQuestion, testType?: string) {
  return (
    testType !== 'detailed_answer' &&
    Array.isArray(question.options) &&
    question.options.length > 0
  );
}

function getErrorMessage(rawError: unknown, fallback: string) {
  const error = rawError as {
    status?: number;
    userMessage?: string;
    message?: string;
  } | null;
  if (error?.status === 403)
    return 'Недостаточно прав для выполнения действия.';
  if (error?.status === 404)
    return 'Задание или попытка недоступны. Уточните у преподавателя.';
  if (error?.status === 422) return error.userMessage || fallback;
  if (error?.status === 413) return 'Файл слишком большой.';
  if (Number(error?.status) >= 500) return fallback;
  return error?.userMessage || error?.message || fallback;
}

function isWildcardExtensions(extensions: unknown) {
  return (
    !Array.isArray(extensions) ||
    extensions.length === 0 ||
    extensions.includes('*')
  );
}

function normalizeExtension(value: unknown) {
  const extension = toText(value || '')
    .trim()
    .toLowerCase();
  return extension.startsWith('.') ? extension : `.${extension}`;
}

function normalizeAssignmentText(value: unknown) {
  return toText(value || '')
    .replace(/\\n/g, '\n')
    .replace(/\n\s*[-•]\s*/g, '\n- ')
    .trim();
}

export interface LessonAssessmentProps {
  courseId?: string;
  courseVersionId?: string;
  unitType?: AssessmentUnitType;
  unitId?: string;
  moduleId?: string;
  lessonId?: string;
  onChecked?: (result: AssessmentResult) => void;
  onBackToTheory?: () => void;
}

const assessmentButton =
  'tw:inline-flex tw:items-center tw:justify-center tw:rounded-full tw:border tw:border-solid tw:border-transparent tw:bg-(--contrast) tw:px-[28px] tw:py-[12px] tw:text-[14px] tw:font-semibold tw:leading-[1.5] tw:text-(--text-solid) tw:cursor-pointer tw:enabled:hover:brightness-105 tw:disabled:cursor-default tw:disabled:opacity-50';

const inset = 'tw:px-[clamp(16px,2.4vw,32px)]';
const card =
  'tw:min-w-0 tw:rounded-[16px] tw:border tw:border-solid tw:border-(--line) tw:p-[clamp(14px,1.5vw,20px)] tw:bg-[color-mix(in_srgb,var(--bg)_65%,white)] tw:dark:bg-[color-mix(in_srgb,var(--panel-bg)_89%,black)]';
const secondary =
  'tw:rounded-full tw:border tw:border-solid tw:border-(--line) tw:bg-transparent tw:px-[18px] tw:py-[10px] tw:text-[14px] tw:font-semibold tw:text-(--heading) tw:cursor-pointer tw:hover:border-(--ink-accent) tw:disabled:opacity-50';
const markdown =
  'tw:leading-[1.6] tw:[&_*]:max-w-full tw:[&_pre]:overflow-auto tw:[&_table]:block tw:[&_table]:overflow-auto tw:[&_li]:mb-[8px] tw:[&_ol]:pl-[24px] tw:[&_ul]:pl-[24px] tw:[&_li]:marker:font-bold tw:[&_li]:marker:text-(--ink-accent) tw:[&_p]:my-[10px] tw:[&>:first-child]:mt-0 tw:[&>:last-child]:mb-0';
const icons = {
  clock: 'M12 7v5l3 2 M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0',
  arrow: 'M3 12h18m-6-6 6 6-6 6',
  check: 'm5 12 4 4L19 6',
  upload: 'M12 16V3m-6 6 6-6 6 6M3 15v6h18v-6',
  file: 'M5 2h9l5 5v15H5z M14 2v6h5M9 12h6m-6 4h6',
  close: 'M6 6l12 12M18 6 6 18',
  list: 'M9 5h12M9 12h12M9 19h12M3 5h1M3 12h1M3 19h1',
};
function Glyph({ name }: { name: keyof typeof icons }) {
  return (
    <svg
      aria-hidden="true"
      width="18"
      height="18"
      className="tw:shrink-0"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      viewBox="0 0 24 24"
    >
      <path d={icons[name]} />
    </svg>
  );
}

interface PanelProps {
  kind: string;
  title: string;
  instructions: string;
  rules: {
    estimated_time_minutes?: number;
    maxAttempts?: number;
    passing_score?: number;
    maxScore?: number;
    dueAt?: string;
  };
  children: ReactNode;
  status: string;
  ready: boolean;
  busy: boolean;
  error: string;
  result: AssessmentResult | null;
  submitLabel: string;
  onSubmit: () => void;
  retryLabel: string;
  onRetry: () => void;
  onRecover?: () => void;
  onBack?: () => void;
}
function AssessmentPanel({
  kind,
  title,
  instructions,
  rules: {
    estimated_time_minutes: minutes,
    maxAttempts,
    passing_score: passingScore,
    maxScore,
    dueAt,
  },
  children,
  status,
  ready,
  busy,
  error,
  result,
  submitLabel,
  onSubmit,
  retryLabel,
  onRetry,
  onRecover,
  onBack,
}: PanelProps) {
  return (
    <section className="lesson-agent-panel tw:@container tw:min-w-0 tw:wrap-anywhere tw:text-(--heading) tw:text-[16px] tw:leading-[1.5]">
      <div className={inset + ' tw:pt-[21px] tw:pb-[24px]'}>
        <header className="tw:mb-[23px] tw:border-0 tw:border-b tw:border-solid tw:border-(--line) tw:pb-[24px]">
          <div className="tw:flex tw:flex-wrap tw:items-center tw:justify-between tw:gap-[10px]">
            <span className="tw:text-[11px] tw:font-bold tw:uppercase tw:text-(--ink-accent)">
              {kind}
            </span>
            {minutes != null && minutes > 0 && (
              <span className="tw:inline-flex tw:items-center tw:gap-[9px] tw:rounded-full tw:bg-(--surface) tw:px-[16px] tw:min-h-[38px] tw:py-[8px] tw:text-[12px] tw:font-semibold">
                <Glyph name="clock" />
                Лимит: {minutes} мин.
              </span>
            )}
          </div>
          <h2 className="tw:m-[6px_0_12px] tw:text-[clamp(23px,2.15vw,26px)] tw:leading-[1.22] tw:text-balance">
            {title}
          </h2>
          <div className={markdown + ' tw:text-[15px] tw:text-(--muted)'}>
            <ReactMarkdown remarkPlugins={[remarkGfm]}>
              {instructions}
            </ReactMarkdown>
          </div>
          {(maxAttempts != null || dueAt || passingScore != null) && (
            <div className="tw:mt-[20px] tw:flex tw:flex-wrap tw:gap-[10px] tw:text-[12px] tw:font-semibold tw:[&_span]:rounded-[8px] tw:[&_span]:bg-(--surface) tw:[&_span]:px-[12px] tw:[&_span]:py-[6px]">
              {maxAttempts != null && (
                <span>Лимит попыток — {maxAttempts}</span>
              )}
              {passingScore != null && (
                <span>
                  Проходной балл: {passingScore}
                  {maxScore != null && ' из ' + maxScore}
                </span>
              )}
              {dueAt && (
                <span>Сдать до {new Date(dueAt).toLocaleString('ru-RU')}</span>
              )}
            </div>
          )}
        </header>
        <div className="tw:grid tw:grid-cols-[minmax(0,1fr)] tw:gap-[22px]">
          {children}
          {error && (
            <p
              role="alert"
              className="tw:m-0 tw:font-medium tw:text-rose-800 tw:dark:text-rose-200"
            >
              {error}
            </p>
          )}
          {onRecover && !result && (
            <button
              type="button"
              className={secondary + ' tw:justify-self-start'}
              disabled={busy}
              onClick={onRecover}
            >
              Проверить статус отправки
            </button>
          )}
          {result && <AttemptResult result={result} />}
        </div>
      </div>
      <footer
        className={
          inset +
          ' tw:flex tw:flex-wrap tw:items-center tw:justify-between tw:gap-[16px] tw:border-0 tw:border-t tw:border-solid tw:border-(--line) tw:bg-(--surface) tw:min-h-[104px] tw:py-[22px] tw:rounded-b-[23px]'
        }
      >
        <div role="status">
          <div className="tw:flex tw:items-center tw:gap-[8px] tw:font-semibold tw:text-[14px]">
            {ready && !result && (
              <span className="tw:flex tw:text-(--ink-accent)">
                <Glyph name="check" />
              </span>
            )}
            {result ? resultLabel(result) : status}
          </div>
          {!result && (
            <div className="tw:mt-[6px] tw:text-[12px] tw:text-(--muted)">
              После отправки изменить ответ нельзя.
            </div>
          )}
        </div>
        <div className="lesson-agent-actions tw:flex tw:flex-wrap tw:items-center tw:gap-[10px] tw:@max-[520px]:w-full tw:@max-[520px]:[&_button]:w-full">
          <BackToTheory onBack={onBack} />
          <button
            type="button"
            className={
              assessmentButton +
              ' tw:gap-[24px] tw:min-h-[48px] tw:@min-[760px]:min-w-[240px]'
            }
            disabled={!ready || busy || Boolean(result)}
            onClick={onSubmit}
          >
            {submitLabel}
            {!result && !busy && <Glyph name="arrow" />}
          </button>
          {result &&
            result.status !== 'pending' &&
            result.status !== 'error' && (
              <button
                type="button"
                className={assessmentButton}
                disabled={busy}
                onClick={onRetry}
              >
                {retryLabel}
              </button>
            )}
        </div>
      </footer>
    </section>
  );
}
function BackToTheory({ onBack }: { onBack?: () => void }) {
  if (!onBack) return null;
  return (
    <button
      type="button"
      onClick={onBack}
      className="tw:inline-flex tw:items-center tw:justify-center tw:rounded-full tw:border tw:border-solid tw:border-(--line) tw:bg-transparent tw:px-[28px] tw:py-[12px] tw:text-[14px] tw:font-semibold tw:leading-[1.5] tw:text-(--text) tw:cursor-pointer"
    >
      К теории
    </button>
  );
}

/** Проверочные вопросы урока: попытка студента, ответы и проверка. */
export function LessonTestAgent(props: LessonAssessmentProps) {
  return (
    <>
      <StudentTest {...props} />
      {props.courseId && (props.unitId || props.lessonId) && (
        <AttemptHistory
          courseId={props.courseId}
          courseVersionId={props.courseVersionId}
          unitType={props.unitType}
          unitId={props.unitId}
          lessonId={props.lessonId}
          kind="test"
        />
      )}
    </>
  );
}
function StudentTest({
  courseId,
  courseVersionId = '',
  unitType = 'LESSON',
  unitId,
  moduleId,
  lessonId,
  onChecked,
  onBackToTheory,
}: LessonAssessmentProps) {
  const targetId = unitId ?? lessonId ?? '';
  const context = {
    unitType,
    unitId: targetId,
    courseId: courseId ?? '',
    courseVersionId,
    assignmentType: 'TEST' as const,
  };
  const {
    state,
    setField,
    applyAttempt,
    recover,
    isRecovering,
    start,
    finish,
    isLoading,
    isChecking,
    error,
  } = useAssessmentState('test', moduleId, lessonId, unitType, unitId);
  const { test, practiceId, answers, result } = state;
  const evaluationError = useEvaluation(
    courseId,
    practiceId,
    result?.status === 'pending',
    (value) => {
      setField('result', value);
      onChecked?.(value);
    },
  );
  const setError = (value: string) => setField('error', value);
  const setAnswers = (
    value: TestAnswers | ((previous: TestAnswers) => TestAnswers),
  ) => setField('answers', value);

  const startTest = async () => {
    if (!targetId || !start('generate')) return;

    try {
      const response = await startAssessmentAttempt(context);
      applyAttempt(response);
    } catch (error) {
      setError(
        getErrorMessage(error, 'Не удалось подготовить проверочные вопросы.'),
      );
    } finally {
      finish();
    }
  };

  const questions = Array.isArray(test?.questions) ? test.questions : [];
  const isSubmitted = Boolean(result);
  const answered = questions.filter((question, index) => {
    const answer = answers[index];
    return hasChoices(question, test?.test_type)
      ? typeof answer === 'number' && question.options?.[answer] !== undefined
      : typeof answer === 'string' &&
          answer.trim().length > 0 &&
          answer.length <= 20000;
  }).length;
  const canSubmit = questions.length > 0 && answered === questions.length;

  const submitTest = async () => {
    if (!test || !practiceId || !canSubmit || isSubmitted || !start('check'))
      return;

    let submissionRequested = false;
    try {
      if (unitType === 'LESSON') await getLessonById(targetId, true);
      submissionRequested = true;
      const response = await submitAssessmentTest(
        practiceId,
        context,
        test,
        answers,
      );
      setField('result', response);
    } catch (error) {
      if (!submissionRequested) {
        setError(getErrorMessage(error, 'Не удалось отправить ответы.'));
        return;
      }
      try {
        const refreshed = await refreshAssessmentAfterSubmission(
          practiceId,
          courseId ?? '',
        );
        if (refreshed) setField('result', refreshed);
        else
          setError(
            getErrorMessage(
              error,
              'Не удалось подтвердить отправку. Историю попыток обновите перед повторной отправкой.',
            ),
          );
      } catch {
        setError(
          'Исход отправки неизвестен. Обновите историю попыток перед повторной отправкой.',
        );
      }
    } finally {
      finish();
    }
  };

  if (!test || !practiceId || !questions.length) {
    return (
      <section className="lesson-agent-panel lesson-agent-start tw:grid tw:gap-[18px] tw:justify-items-start tw:p-[clamp(18px,2.5vw,28px)] tw:rounded-[18px] tw:border tw:border-solid tw:border-(--line) tw:bg-(--panel-bg) tw:text-(--heading)">
        <div className="lesson-agent-head tw:grid tw:gap-[6px] tw:max-w-[680px]">
          <h2 className="tw:text-[clamp(1.42rem,_2.4vw,_2rem)] tw:leading-[1.28] tw:tracking-[-0.016em] tw:[font-family:'Inter',_sans-serif]">
            Проверочные вопросы
          </h2>
          <span className="tw:text-(--muted) tw:text-[0.86rem]">
            Нажмите кнопку, чтобы продолжить текущую попытку или начать новую.
          </span>
        </div>
        {error && (
          <p className="lesson-ai-error" role="alert">
            {error}
          </p>
        )}
        <div className="lesson-agent-actions tw:mt-[24px] tw:flex tw:flex-wrap tw:items-center tw:justify-start tw:gap-[12px]">
          <button
            type="button"
            className={assessmentButton}
            onClick={startTest}
            disabled={isLoading || !targetId}
          >
            {isLoading ? 'Готовим вопросы...' : 'Получить вопросы'}
          </button>
          <BackToTheory onBack={onBackToTheory} />
        </div>
      </section>
    );
  }

  const choiceCount = questions.filter((q) =>
    hasChoices(q, test.test_type),
  ).length;
  const allChoices = choiceCount === questions.length;
  const mixed = choiceCount > 0 && !allChoices;
  const locked = isSubmitted || isChecking || isLoading;
  return (
    <AssessmentPanel
      kind={
        mixed
          ? 'Тест · Смешанные вопросы'
          : allChoices
            ? 'Тест · Выбор ответа'
            : 'Тест · Развёрнутые ответы'
      }
      title={test.title || 'Проверочные вопросы'}
      instructions={
        test.description ||
        (mixed
          ? 'Выберите вариант или напишите ответ под каждым вопросом.'
          : allChoices
            ? 'Выберите один вариант ответа в каждом вопросе.'
            : 'Ответьте на вопросы своими словами. Объясните ход мысли.')
      }
      rules={test}
      status={'Ответы заполнены: ' + answered + ' из ' + questions.length}
      ready={canSubmit && Boolean(practiceId)}
      busy={isLoading || isChecking}
      error={error || evaluationError}
      result={result}
      onRecover={
        courseId && practiceId && (error || isRecovering)
          ? () => void recover(courseId)
          : undefined
      }
      onSubmit={submitTest}
      submitLabel={
        isRecovering
          ? 'Уточняем статус…'
          : isChecking
            ? 'Отправляем…'
            : result
              ? result.status === 'pending'
                ? 'Отправлено'
                : resultLabel(result)
              : 'Отправить ответы'
      }
      onRetry={startTest}
      retryLabel={isLoading ? 'Готовим вопросы...' : 'Получить новые вопросы'}
      onBack={onBackToTheory}
    >
      {questions.map((question, index) => {
        const choice = hasChoices(question, test.test_type);
        const answer = answers[index] ?? '';
        const update = (value: string | number) =>
          setAnswers((prev) => ({ ...prev, [index]: value }));
        return (
          <article
            key={index}
            className={
              card + ' tw:@min-[760px]:min-h-[260px] tw:@min-[760px]:p-[19px]'
            }
          >
            <div className="tw:mb-[17px] tw:flex tw:items-start tw:gap-[14px]">
              <span
                aria-hidden="true"
                className="tw:rounded-[8px] tw:bg-(--surface) tw:px-[8px] tw:py-[5px] tw:text-[13px] tw:font-bold tw:tabular-nums tw:text-(--ink-accent)"
              >
                {String(index + 1).padStart(2, '0')}
              </span>
              <div className="tw:min-w-0">
                <h3 className="tw:m-0 tw:text-[17px] tw:leading-[24px] tw:whitespace-pre-line">
                  {question.text}
                </h3>
                <div className="tw:mt-[6px] tw:text-[12px] tw:text-(--muted)">
                  {choice ? 'Выберите один ответ.' : 'Дайте развёрнутый ответ.'}
                  {question.points != null && ' Баллы: ' + question.points}
                </div>
                {question.hint && (
                  <details className="tw:mt-[8px] tw:text-[14px]">
                    <summary className="tw:cursor-pointer tw:font-semibold tw:text-(--eyebrow)">
                      Подсказка
                    </summary>
                    {question.hint}
                  </details>
                )}
              </div>
            </div>
            {choice ? (
              <div
                role="radiogroup"
                aria-label={question.text}
                className="tw:grid tw:gap-[8px]"
              >
                {(Array.isArray(question.options) ? question.options : []).map(
                  (option, i) => (
                    <label
                      key={i}
                      className="tw:flex tw:items-center tw:gap-[13px] tw:min-h-[44px] tw:text-[14px] tw:px-[15px] tw:py-[10px] tw:bg-(--panel-bg) tw:rounded-[11px] tw:border tw:border-solid tw:border-(--line) tw:cursor-pointer tw:has-disabled:cursor-default tw:hover:border-(--ink-accent) tw:has-checked:border-(--ink-accent) tw:dark:has-checked:border-(--contrast) tw:has-checked:bg-[color-mix(in_srgb,var(--contrast)_25%,var(--panel-bg))] tw:dark:has-checked:bg-[color-mix(in_srgb,var(--contrast)_16%,var(--panel-bg))] tw:has-checked:font-semibold tw:has-focus-visible:outline-2 tw:has-focus-visible:outline-(--eyebrow)"
                    >
                      <input
                        type="radio"
                        name={'lesson-test-' + practiceId + '-' + index}
                        value={i}
                        disabled={locked}
                        checked={String(answer) === String(i)}
                        onChange={() => update(i)}
                        className="tw:m-0 tw:size-[19px] tw:shrink-0 tw:accent-(--ink-accent) tw:cursor-inherit"
                      />
                      <span>{option}</span>
                    </label>
                  ),
                )}
              </div>
            ) : (
              <label className="tw:block tw:text-[12px] tw:font-semibold">
                Ваш ответ
                <span className="tw:relative tw:mt-[12px] tw:block">
                  <textarea
                    aria-label={'Ответ на вопрос ' + (index + 1)}
                    value={answer}
                    disabled={locked}
                    onChange={(event) => update(event.target.value)}
                    maxLength={20000}
                    placeholder="Введите развёрнутый ответ"
                    className="tw:block tw:w-full tw:min-h-[122px] tw:resize-y tw:rounded-[12px] tw:border tw:border-solid tw:border-(--line) tw:bg-(--panel-bg) tw:text-(--heading) tw:p-[14px_16px_34px] tw:text-[15px] tw:font-normal tw:leading-[1.55] tw:focus:outline-2 tw:focus:outline-(--eyebrow) tw:placeholder:text-(--muted)"
                  />
                  <span className="tw:absolute tw:bottom-[10px] tw:right-[19px] tw:text-[12px] tw:font-normal tw:text-(--muted) tw:pointer-events-none">
                    {String(answer).length} / 20 000
                  </span>
                </span>
              </label>
            )}
          </article>
        );
      })}
      {!result && (
        <p className="tw:m-0 tw:text-[12px] tw:text-(--muted)">
          {canSubmit
            ? 'Проверьте ответы перед отправкой.'
            : 'Чтобы отправить тест, ответьте на все вопросы.'}
        </p>
      )}
    </AssessmentPanel>
  );
}

/** Практическое задание урока: попытка студента, загрузка решения и проверка. */
export function LessonPracticeAgent(props: LessonAssessmentProps) {
  return (
    <>
      <StudentPractice {...props} />
      {props.courseId && (props.unitId || props.lessonId) && (
        <AttemptHistory
          courseId={props.courseId}
          courseVersionId={props.courseVersionId}
          unitType={props.unitType}
          unitId={props.unitId}
          lessonId={props.lessonId}
          kind="practice"
        />
      )}
    </>
  );
}
function StudentPractice({
  courseId,
  courseVersionId = '',
  unitType = 'LESSON',
  unitId,
  moduleId,
  lessonId,
  onChecked,
  onBackToTheory,
}: LessonAssessmentProps) {
  const targetId = unitId ?? lessonId ?? '';
  const context = {
    unitType,
    unitId: targetId,
    courseId: courseId ?? '',
    courseVersionId,
    assignmentType: 'PRACTICE' as const,
  };
  const {
    state,
    setField,
    applyAttempt,
    recover,
    isRecovering,
    key,
    start,
    finish,
    isLoading,
    isChecking,
    error,
  } = useAssessmentState('practice', moduleId, lessonId, unitType, targetId);
  const { assignment, solution, entryMode, practiceId, result } = state;
  type StoredSolution = {
    data: Blob;
    name: string;
    lastModified: number;
  };
  const [files, setFiles, filesReady] = useStoredFiles<StoredSolution>(key);
  const setFile = (value: File | null) =>
    setFiles(
      value
        ? [{ data: value, name: value.name, lastModified: value.lastModified }]
        : [],
    );
  const setEntryMode = (value: 'text' | 'file' | null) =>
    setField('entryMode', value);
  const evaluationError = useEvaluation(
    courseId,
    practiceId,
    result?.status === 'pending',
    (value) => {
      setField('result', value);
      onChecked?.(value);
    },
  );
  const setError = (value: string) => setField('error', value);
  const [fileError, setFileError] = useState('');

  const startPractice = async () => {
    if (!targetId || !filesReady || !start('generate')) return;

    try {
      const response = await startAssessmentAttempt(context);
      if (result || response.practiceId !== practiceId) setFile(null);
      applyAttempt(response);
      setFileError('');
    } catch (error) {
      setError(
        getErrorMessage(error, 'Не удалось подготовить практическое задание.'),
      );
    } finally {
      finish();
    }
  };

  const allowedExtensions = useMemo<string[]>(
    () =>
      Array.isArray(assignment?.allowed_extensions)
        ? assignment.allowed_extensions
        : [],
    [assignment?.allowed_extensions],
  );
  const acceptsAnyFile = isWildcardExtensions(allowedExtensions);
  const accept = acceptsAnyFile
    ? undefined
    : allowedExtensions.map(normalizeExtension).join(',');
  const textExtensions = acceptsAnyFile
    ? TEXT_EXTENSIONS
    : [
        ...new Set(
          allowedExtensions
            .map(normalizeExtension)
            .filter((ext) => TEXT_EXTENSIONS.includes(ext)),
        ),
      ];
  const textExtension =
    textExtensions.find((ext) => ext === state.solutionExtension) ??
    textExtensions[0];
  const textMode =
    Boolean(textExtension) &&
    (entryMode === 'text' ||
      (entryMode === null &&
        (Boolean(solution) ||
          (!acceptsAnyFile && allowedExtensions.length === 1))));
  const file = useMemo(
    () =>
      textMode
        ? solution.trim()
          ? new File([solution], `solution${textExtension || '.txt'}`, {
              type: 'text/plain',
            })
          : null
        : files[0]
          ? new File([files[0].data], files[0].name, {
              type: files[0].data.type,
              lastModified: files[0].lastModified,
            })
          : null,
    [textMode, solution, textExtension, files],
  );
  const solutionLanguage =
    textExtension === '.py' ? 'PYTHON' : textExtension?.slice(1) || 'TEXT';
  const updateSolution = (value: string) => {
    setField('solution', value);
    setFileError('');
  };

  const pickFile = (selection: FileList) => {
    if (selection.length > 1) {
      setFileError('Выберите один файл.');
      return;
    }
    const nextFile = selection[0] || null;
    if (!nextFile) return;
    setFileError('');

    if (!acceptsAnyFile) {
      const fileName = (nextFile.name || '').toLowerCase();
      const isAllowed = allowedExtensions
        .map(normalizeExtension)
        .some((extension) => fileName.endsWith(extension));
      if (!isAllowed) {
        setFileError(
          `Недопустимый тип файла. Разрешены: ${allowedExtensions.join(', ')}.`,
        );

        return;
      }
    }
    try {
      validateAttachmentFile(nextFile);
    } catch (e) {
      setFileError(e instanceof Error ? e.message : 'Неподдерживаемый файл.');
      return;
    }
    setEntryMode('file');
    setFile(nextFile);
  };

  const submitPractice = async () => {
    if (!file || !practiceId || fileError || result || !start('check')) return;
    let submissionRequested = false;
    try {
      if (unitType === 'LESSON') await getLessonById(targetId, true);
      submissionRequested = true;
      const response = await submitAssessmentPractice(
        practiceId,
        context,
        file,
      );
      setField('result', response);
    } catch (error) {
      if (!submissionRequested) {
        setError(getErrorMessage(error, 'Не удалось отправить работу.'));
        return;
      }
      try {
        const refreshed = await refreshAssessmentAfterSubmission(
          practiceId,
          courseId ?? '',
        );
        if (refreshed) setField('result', refreshed);
        else
          setError(
            getErrorMessage(
              error,
              'Не удалось подтвердить отправку. Историю попыток обновите перед повторной отправкой.',
            ),
          );
      } catch {
        setError(
          'Исход отправки неизвестен. Обновите историю попыток перед повторной отправкой.',
        );
      }
    } finally {
      finish();
    }
  };

  if (!assignment || !practiceId) {
    return (
      <section className="lesson-agent-panel lesson-agent-start tw:grid tw:gap-[18px] tw:justify-items-start tw:p-[clamp(18px,2.5vw,28px)] tw:rounded-[18px] tw:border tw:border-solid tw:border-(--line) tw:bg-(--panel-bg) tw:text-(--heading)">
        <div className="lesson-agent-head tw:grid tw:gap-[6px] tw:max-w-[680px]">
          <h2 className="tw:text-[clamp(1.42rem,_2.4vw,_2rem)] tw:leading-[1.28] tw:tracking-[-0.016em] tw:[font-family:'Inter',_sans-serif]">
            Практика
          </h2>
          <span className="tw:text-(--muted) tw:text-[0.86rem]">
            Нажмите кнопку, чтобы продолжить текущую попытку или начать новую.
          </span>
        </div>
        {error && (
          <p className="lesson-ai-error" role="alert">
            {error}
          </p>
        )}
        <div className="lesson-agent-actions tw:mt-[24px] tw:flex tw:flex-wrap tw:items-center tw:justify-start tw:gap-[12px]">
          <button
            type="button"
            className={assessmentButton}
            onClick={startPractice}
            disabled={isLoading || !filesReady || !targetId}
          >
            {isLoading ? 'Готовим задание...' : 'Получить задание'}
          </button>
          <BackToTheory onBack={onBackToTheory} />
        </div>
      </section>
    );
  }

  const criteria = Array.isArray(assignment.evaluation_criteria)
    ? assignment.evaluation_criteria
    : [];
  const locked = isChecking || isLoading || Boolean(result) || !filesReady;
  return (
    <AssessmentPanel
      kind={textMode ? 'Практика · Текст' : 'Практика · Файл'}
      title={assignment.title || 'Практическое задание'}
      instructions={
        textMode
          ? 'Напишите решение в редакторе или приложите готовый файл.'
          : 'Приложите файл с решением и отправьте его на проверку.'
      }
      status={
        textMode
          ? file
            ? 'Решение заполнено'
            : 'Введите решение'
          : file
            ? 'Файл прикреплён'
            : filesReady
              ? 'Прикрепите файл'
              : 'Восстанавливаем файл…'
      }
      rules={assignment}
      ready={Boolean(file && practiceId && !fileError)}
      busy={isChecking || isLoading || !filesReady}
      error={fileError || error || evaluationError}
      result={result}
      onRecover={
        courseId && practiceId && (error || isRecovering)
          ? () => void recover(courseId)
          : undefined
      }
      onSubmit={submitPractice}
      submitLabel={
        isRecovering
          ? 'Уточняем статус…'
          : isChecking
            ? 'Отправляем…'
            : result
              ? 'Отправлено'
              : 'Отправить работу'
      }
      onRetry={startPractice}
      retryLabel={isLoading ? 'Готовим задание...' : 'Получить новое задание'}
      onBack={onBackToTheory}
    >
      {(assignment.description || criteria.length > 0) && (
        <div
          className={
            'tw:grid tw:gap-[20px] tw:grid-cols-[minmax(0,1fr)] ' +
            (assignment.description && criteria.length
              ? 'tw:@min-[760px]:min-h-[302px] tw:@min-[760px]:grid-cols-[minmax(0,1.65fr)_minmax(0,1fr)]'
              : '')
          }
        >
          {assignment.description && (
            <article className={card}>
              <h3 className="tw:m-[0_0_12px] tw:text-[18px]">
                Что нужно сделать
              </h3>
              <div
                className={
                  'lesson-agent-description tw:text-[14px] ' + markdown
                }
              >
                <ReactMarkdown remarkPlugins={[remarkGfm]}>
                  {normalizeAssignmentText(assignment.description)}
                </ReactMarkdown>
              </div>
            </article>
          )}
          {criteria.length > 0 && (
            <aside className={card + ' tw:bg-(--surface)!'}>
              <h3 className="tw:m-[0_0_20px] tw:flex tw:items-center tw:gap-[12px] tw:text-[18px]">
                <Glyph name="list" />
                Критерии оценки
              </h3>
              <ul className="tw:m-0 tw:p-0 tw:grid tw:gap-[15px] tw:list-none tw:text-[13px]">
                {criteria.map((item, i) => (
                  <li className="tw:flex tw:items-start tw:gap-[10px]" key={i}>
                    <span className="tw:mt-[3px] tw:flex">
                      <Glyph name="check" />
                    </span>
                    <div className={markdown + ' tw:min-w-0'}>
                      <ReactMarkdown remarkPlugins={[remarkGfm]}>
                        {normalizeAssignmentText(item)}
                      </ReactMarkdown>
                    </div>
                  </li>
                ))}
              </ul>
            </aside>
          )}
        </div>
      )}
      <section className={card + ' tw:py-[13px]!'}>
        <div className="tw:flex tw:items-center tw:justify-between tw:gap-[12px] tw:flex-wrap">
          <h3 className="tw:m-0 tw:text-[17px]">Ваше решение</h3>
          {textExtension && !result && (
            <div className="tw:flex tw:flex-wrap tw:gap-[6px] tw:[&_button[aria-pressed=true]]:bg-(--surface) tw:[&_button[aria-pressed=true]]:border-(--ink-accent)">
              {(['text', 'file'] as const).map((mode) => (
                <button
                  key={mode}
                  type="button"
                  className={
                    secondary + ' tw:py-[6px] tw:px-[12px] tw:text-[12px]'
                  }
                  disabled={locked}
                  aria-pressed={mode === 'text' ? textMode : !textMode}
                  onClick={() => {
                    setEntryMode(mode);
                    setFileError('');
                  }}
                >
                  {mode === 'text' ? 'Написать решение' : 'Загрузить файл'}
                </button>
              ))}
            </div>
          )}
        </div>
        {assignment.submission_instructions && (
          <div
            className={
              markdown + ' tw:text-[12px] tw:text-(--muted) tw:mt-[5px]'
            }
          >
            <ReactMarkdown remarkPlugins={[remarkGfm]}>
              {normalizeAssignmentText(assignment.submission_instructions)}
            </ReactMarkdown>
          </div>
        )}
        <div className="tw:mt-[12px]">
          {textMode ? (
            <>
              {textExtensions.length > 1 && (
                <label className="tw:flex tw:flex-wrap tw:items-center tw:gap-[10px] tw:mb-[12px] tw:text-[15px]">
                  Формат решения
                  <select
                    className="tw:rounded-[10px] tw:border tw:border-solid tw:border-(--line) tw:bg-(--panel-bg) tw:text-(--heading) tw:px-[12px] tw:py-[8px]"
                    value={textExtension}
                    disabled={locked}
                    onChange={(event) =>
                      setField('solutionExtension', event.target.value)
                    }
                  >
                    {textExtensions.map((ext) => (
                      <option key={ext} value={ext}>
                        {'solution' + ext}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              <CodeEditor
                value={solution}
                onChange={updateSolution}
                language={solutionLanguage}
                label="Решение практического задания"
                disabled={locked}
              />
            </>
          ) : (
            <>
              {!result && (
                <label
                  className="tw:flex tw:flex-wrap tw:items-center tw:gap-[14px] tw:rounded-[12px] tw:border tw:border-solid tw:border-(--line) tw:bg-(--panel-bg) tw:min-h-[68px] tw:p-[10px_16px] tw:cursor-pointer tw:has-disabled:cursor-default tw:hover:border-(--ink-accent) tw:focus-within:outline-2 tw:focus-within:outline-(--eyebrow)"
                  onDragOver={(e) => {
                    e.preventDefault();
                    e.dataTransfer.dropEffect = locked ? 'none' : 'copy';
                  }}
                  onDrop={(e) => {
                    e.preventDefault();
                    if (!locked) pickFile(e.dataTransfer.files);
                  }}
                >
                  <Glyph name="upload" />
                  <span className="tw:flex-1 tw:min-w-[140px]">
                    <strong className="tw:block tw:text-[14px]">
                      Перетащите файл сюда
                    </strong>
                    <span className="tw:text-[12px] tw:text-(--muted)">
                      {accept
                        ? 'Форматы: ' + accept.split(',').join(', ')
                        : 'Один файл с решением'}
                    </span>
                  </span>
                  <span className={secondary}>
                    {file ? 'Заменить файл' : 'Выбрать файл'}
                  </span>
                  <input
                    type="file"
                    className="tw:sr-only"
                    aria-label="Файл решения"
                    accept={accept}
                    disabled={locked}
                    onChange={(e) => {
                      if (e.target.files) pickFile(e.target.files);
                      e.target.value = '';
                    }}
                  />
                </label>
              )}
              {filesReady && !file && entryMode === 'file' && (
                <p role="status">
                  {result
                    ? 'Локальная копия файла недоступна.'
                    : 'Прикрепите файл с решением.'}
                </p>
              )}
              {file && (
                <div className="tw:mt-[12px] tw:flex tw:items-center tw:gap-[12px] tw:rounded-[10px] tw:min-h-[54px] tw:p-[8px_16px] tw:bg-emerald-700/10 tw:dark:bg-emerald-300/10 tw:text-emerald-800 tw:dark:text-emerald-200">
                  <Glyph name="file" />
                  <span className="tw:min-w-0 tw:flex-1 tw:text-(--heading) tw:text-[11px]">
                    <strong className="tw:block tw:text-[13px]">
                      {file.name}
                    </strong>
                    {Math.ceil(file.size / 1024)} КБ · Файл прикреплён
                  </span>
                  <Glyph name="check" />
                  {!locked && (
                    <button
                      type="button"
                      aria-label="Удалить файл"
                      className="tw:grid tw:place-items-center tw:size-[36px] tw:rounded-full tw:border-0 tw:bg-transparent tw:text-(--heading) tw:cursor-pointer tw:hover:bg-(--surface)"
                      onClick={() => {
                        setFile(null);
                        setFileError('');
                      }}
                    >
                      <Glyph name="close" />
                    </button>
                  )}
                </div>
              )}
            </>
          )}
        </div>
      </section>
    </AssessmentPanel>
  );
}
