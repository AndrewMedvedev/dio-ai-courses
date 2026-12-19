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
import { useAssessmentState } from '../model/assessment-state';
import {
  checkLessonPractice,
  checkLessonTest,
  generateLessonPractice,
  generateLessonTest,
} from '../api/assessment-api';
import type {
  AssessmentResult,
  LessonTest,
  PracticeAssignment,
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
  if (error?.status === 422) {
    console.error('Ошибка валидации ответа ИИ-агента', error);
    return 'Проверьте корректность заполнения и попробуйте ещё раз.';
  }
  if (error?.status === 413) return 'Файл слишком большой.';
  if (Number(error?.status) >= 500) return fallback;
  return error?.userMessage || error?.message || fallback;
}

function ResultCard({ result }: { result: AssessmentResult | null }) {
  if (!result) return null;
  if (result.score == null)
    return (
      <article role="status" className={card}>
        {result.ai_feedback || 'Оценка пока недоступна.'}
      </article>
    );
  const passed = result.is_passed === true;
  return (
    <article
      className={`lesson-agent-result tw:border-solid tw:border-[rgba(var(--success-rgb),_0.34)] tw:rounded-[16px] tw:p-[16px] tw:grid tw:gap-[10px] tw:[border-width:1px] tw:[&.is-failed]:border-[rgba(var(--danger-rgb,_190,_80,_100),_0.34)] tw:[background:rgba(var(--success-rgb),_0.08)] tw:[box-shadow:inset_0_1px_0_rgba(255,_255,_255,_0.46)] tw:dark:[background:rgba(255,_255,_255,_0.06)] tw:[&.is-failed]:[background:rgba(var(--danger-rgb,_190,_80,_100),_0.08)] tw:dark:[&.is-failed]:[background:rgba(255,_255,_255,_0.06)] ${passed ? 'is-passed' : 'is-failed'}`}
    >
      <div>
        <span className="tw:block tw:text-(--muted) tw:text-[0.78rem]">
          Результат
        </span>
        <strong className="tw:text-(--heading) tw:text-[1.2rem]">
          {Number(result.score) || 0} баллов
        </strong>
      </div>
      <p className="tw:text-[1rem] tw:leading-[1.72] tw:tracking-[0.012em]">
        {passed
          ? 'Пройдено'
          : result.result === 'needs_revision'
            ? 'Нужна доработка'
            : 'Не пройдено'}
      </p>
      {result.ai_feedback && (
        <div className="lesson-agent-feedback tw:text-(--text) tw:leading-[1.56]">
          <ReactMarkdown remarkPlugins={[remarkGfm]}>
            {result.ai_feedback}
          </ReactMarkdown>
        </div>
      )}
    </article>
  );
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
  minutes?: number;
  maxAttempts?: number;
  dueAt?: string;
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
  onBack?: () => void;
}
function AssessmentPanel({
  kind,
  title,
  instructions,
  minutes,
  maxAttempts,
  dueAt,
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
  onBack,
}: PanelProps) {
  return (
    <section className="lesson-agent-panel tw:@container tw:min-w-0 tw:wrap-anywhere tw:text-(--heading) tw:text-[16px] tw:leading-[1.5]">
      <div className={inset + ' tw:pt-[clamp(18px,2.4vw,32px)] tw:pb-[18px]'}>
        <header className="tw:mb-[24px] tw:border-0 tw:border-b tw:border-solid tw:border-(--line) tw:pb-[24px]">
          <div className="tw:flex tw:flex-wrap tw:items-center tw:justify-between tw:gap-[10px]">
            <span className="tw:text-[12px] tw:font-bold tw:uppercase tw:text-(--ink-accent)">
              {kind}
            </span>
            {minutes != null && minutes > 0 && (
              <span className="tw:inline-flex tw:items-center tw:gap-[9px] tw:rounded-full tw:bg-(--surface) tw:px-[16px] tw:py-[8px] tw:text-[13px] tw:font-semibold">
                <Glyph name="clock" />
                Лимит времени — {minutes} мин.
              </span>
            )}
          </div>
          <h2 className="tw:m-[16px_0_10px] tw:text-[clamp(23px,2.15vw,32px)] tw:leading-[1.22] tw:text-balance">
            {title}
          </h2>
          <p className="tw:m-0 tw:text-(--muted)">{instructions}</p>
          {(maxAttempts != null || dueAt) && (
            <p className="tw:mt-[12px] tw:text-[14px]">
              {[
                maxAttempts != null ? 'Лимит попыток — ' + maxAttempts : null,
                dueAt
                  ? 'Сдать до ' + new Date(dueAt).toLocaleString('ru-RU')
                  : null,
              ]
                .filter(Boolean)
                .join(' · ')}
            </p>
          )}
        </header>
        <div className="tw:grid tw:grid-cols-[minmax(0,1fr)] tw:gap-[22px]">
          {children}
          {error && (
            <p
              role="alert"
              className="tw:m-0 tw:font-medium tw:text-[#a32a39] tw:dark:text-[#ffacac]"
            >
              {error}
            </p>
          )}
          {result && <ResultCard result={result} />}
        </div>
      </div>
      <footer
        className={
          inset +
          ' tw:flex tw:flex-wrap tw:items-center tw:justify-between tw:gap-[16px] tw:border-0 tw:border-t tw:border-solid tw:border-(--line) tw:bg-(--surface) tw:py-[22px] tw:rounded-b-[23px]'
        }
      >
        <div role="status">
          <div className="tw:flex tw:items-center tw:gap-[8px] tw:font-semibold tw:text-[15px]">
            {ready && !result && (
              <span className="tw:flex tw:text-[#287447] tw:dark:text-[#85d7a4]">
                <Glyph name="check" />
              </span>
            )}
            {result?.status === 'pending'
              ? 'Ожидает проверки'
              : result
                ? 'Проверка завершена'
                : status}
          </div>
          {!result && (
            <div className="tw:mt-[6px] tw:text-[13px] tw:text-(--muted)">
              После отправки изменить ответ нельзя.
            </div>
          )}
        </div>
        <div className="lesson-agent-actions tw:flex tw:flex-wrap tw:items-center tw:gap-[10px] tw:@max-[520px]:w-full tw:@max-[520px]:[&_button]:w-full">
          <BackToTheory onBack={onBack} />
          <button
            type="button"
            className={assessmentButton + ' tw:gap-[24px] tw:min-h-[48px]'}
            disabled={!ready || busy || Boolean(result)}
            onClick={onSubmit}
          >
            {submitLabel}
            {!result && !busy && <Glyph name="arrow" />}
          </button>
          {result && result.status !== 'pending' && (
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
      {props.courseId && props.lessonId && (
        <AttemptHistory
          courseId={props.courseId}
          lessonId={props.lessonId}
          kind="test"
        />
      )}
    </>
  );
}
function StudentTest({
  courseId,
  moduleId,
  lessonId,
  onChecked,
  onBackToTheory,
}: LessonAssessmentProps) {
  const { state, setField, start, finish, isLoading, isChecking, error } =
    useAssessmentState('test', moduleId, lessonId);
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
    if (!moduleId || !lessonId || !start('generate')) return;

    try {
      const response = await generateLessonTest(lessonId);
      setField('test', response.practice as LessonTest);
      setField('practiceId', response.practiceId);
      setField('result', null);
      setAnswers({});

      if (
        !response.practiceId ||
        !(response.practice as LessonTest)?.questions?.length
      ) {
        setField('test', null);
        setError(
          'Не удалось подготовить проверочные вопросы. Попробуйте ещё раз.',
        );
      }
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
  const isPassed = result?.is_passed === true;
  const canSubmit =
    questions.length > 0 &&
    questions.every((_, index) => {
      const answer = answers[index];
      return answer !== undefined && String(answer).trim().length > 0;
    });

  const submitTest = async () => {
    if (!test || !practiceId || !canSubmit || isSubmitted || !start('check'))
      return;

    try {
      if (!lessonId) throw new Error('Урок не указан.');
      await getLessonById(lessonId, true);
      const response = await checkLessonTest(
        practiceId,
        lessonId,
        test,
        answers,
      );
      setField('result', response);
    } catch (error) {
      setError(
        getErrorMessage(
          error,
          'Не удалось проверить ответы. Попробуйте ещё раз.',
        ),
      );
    } finally {
      finish();
    }
  };

  if (!test) {
    return (
      <section className="lesson-agent-panel lesson-agent-start tw:grid tw:gap-[18px] tw:min-h-[260px] tw:p-[clamp(18px,_2.5vw,_28px)] tw:rounded-[18px] tw:[align-content:start] tw:[justify-items:start] tw:[border:1px_solid_rgba(var(--accent-rgb),_0.18)] tw:[background:rgba(255,_255,_255,_0.18)] tw:[&_.btn]:rounded-[999px] tw:[&_.btn]:p-[11px_18px] tw:[&_.btn]:min-w-[170px] tw:[&_.btn]:flex-[0_0_auto] tw:[&_.btn]:whitespace-normal tw:[&_.btn]:w-[auto] tw:[&_.btn]:h-[auto] tw:[&_.btn]:min-h-[44px]">
        <div className="lesson-agent-head tw:grid tw:gap-[6px] tw:max-w-[680px]">
          <h2 className="tw:text-[clamp(1.42rem,_2.4vw,_2rem)] tw:leading-[1.28] tw:tracking-[-0.016em] tw:[font-family:'Inter',_sans-serif]">
            Проверочные вопросы
          </h2>
          <span className="tw:text-(--muted) tw:text-[0.86rem]">
            При открытии начнётся новая попытка или продолжится текущая.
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
            disabled={isLoading || !moduleId || !lessonId}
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
  const answered = questions.filter((_, index) =>
    String(answers[index] ?? '').trim(),
  ).length;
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
      minutes={test.estimated_time_minutes}
      maxAttempts={test.maxAttempts}
      dueAt={test.dueAt}
      status={'Ответы заполнены: ' + answered + ' из ' + questions.length}
      ready={canSubmit && Boolean(practiceId)}
      busy={isLoading || isChecking}
      error={error || evaluationError}
      result={result}
      onSubmit={submitTest}
      submitLabel={
        isChecking
          ? 'Проверяем…'
          : result && result.score == null
            ? 'Отправлено'
            : isSubmitted
              ? isPassed
                ? 'Зачтено'
                : 'Не зачтено'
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
          <article key={index} className={card}>
            <div className="tw:mb-[20px] tw:flex tw:items-start tw:gap-[14px]">
              <span
                aria-hidden="true"
                className="tw:rounded-[8px] tw:bg-(--surface) tw:px-[8px] tw:py-[5px] tw:text-[13px] tw:font-bold tw:tabular-nums tw:text-(--ink-accent)"
              >
                {String(index + 1).padStart(2, '0')}
              </span>
              <div className="tw:min-w-0">
                <h3 className="tw:m-0 tw:text-[18px] tw:leading-[1.4] tw:whitespace-pre-line">
                  {question.text}
                </h3>
                <div className="tw:mt-[6px] tw:text-[14px] tw:text-(--muted)">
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
                      className="tw:flex tw:items-center tw:gap-[13px] tw:min-h-[46px] tw:px-[15px] tw:py-[10px] tw:bg-(--panel-bg) tw:rounded-[11px] tw:border tw:border-solid tw:border-(--line) tw:cursor-pointer tw:has-disabled:cursor-default tw:hover:border-(--ink-accent) tw:has-checked:border-(--ink-accent) tw:dark:has-checked:border-(--contrast) tw:has-checked:bg-[color-mix(in_srgb,var(--contrast)_20%,var(--panel-bg))] tw:has-checked:font-semibold tw:has-focus-visible:outline-2 tw:has-focus-visible:outline-(--eyebrow)"
                    >
                      <input
                        type="radio"
                        name={'lesson-test-' + lessonId + '-' + index}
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
              <label className="tw:block tw:text-[14px] tw:font-semibold">
                Ваш ответ
                <span className="tw:relative tw:mt-[9px] tw:block">
                  <textarea
                    aria-label={'Ответ на вопрос ' + (index + 1)}
                    value={answer}
                    disabled={locked}
                    onChange={(event) => update(event.target.value)}
                    placeholder="Введите развёрнутый ответ"
                    className="tw:block tw:w-full tw:min-h-[128px] tw:resize-y tw:rounded-[12px] tw:border tw:border-solid tw:border-(--line) tw:bg-(--panel-bg) tw:text-(--heading) tw:p-[14px_16px_34px] tw:text-[16px] tw:font-normal tw:leading-[1.55] tw:focus:outline-2 tw:focus:outline-(--eyebrow) tw:placeholder:text-(--muted)"
                  />
                  <span className="tw:absolute tw:bottom-[10px] tw:right-[19px] tw:text-[12px] tw:font-normal tw:text-(--muted) tw:pointer-events-none">
                    Символов: {String(answer).length}
                  </span>
                </span>
              </label>
            )}
          </article>
        );
      })}
      {!result && (
        <p className="tw:m-0 tw:text-[14px] tw:text-(--muted)">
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
      {props.courseId && props.lessonId && (
        <AttemptHistory
          courseId={props.courseId}
          lessonId={props.lessonId}
          kind="practice"
        />
      )}
    </>
  );
}
function StudentPractice({
  courseId,
  moduleId,
  lessonId,
  onChecked,
  onBackToTheory,
}: LessonAssessmentProps) {
  const { state, setField, key, start, finish, isLoading, isChecking, error } =
    useAssessmentState('practice', moduleId, lessonId);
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
    if (!moduleId || !lessonId || !filesReady || !start('generate')) return;

    try {
      const response = await generateLessonPractice(lessonId);
      setField('assignment', response.practice as PracticeAssignment);
      setField('practiceId', response.practiceId);
      setField('result', null);
      setField('solution', '');
      setField('solutionExtension', undefined);
      setEntryMode(null);
      setFile(null);
      setFileError('');
      if (!response.practiceId) {
        setField('assignment', null);
        setError('Не удалось подготовить задание. Попробуйте ещё раз.');
      }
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
    try {
      if (!lessonId) throw new Error('Урок не указан.');
      await getLessonById(lessonId, true);
      const response = await checkLessonPractice(practiceId, lessonId, file);
      setField('result', response);
    } catch (error) {
      setError(
        getErrorMessage(error, 'Не удалось проверить практическое задание.'),
      );
    } finally {
      finish();
    }
  };

  if (!assignment) {
    return (
      <section className="lesson-agent-panel lesson-agent-start tw:grid tw:gap-[18px] tw:min-h-[260px] tw:p-[clamp(18px,_2.5vw,_28px)] tw:rounded-[18px] tw:[align-content:start] tw:[justify-items:start] tw:[border:1px_solid_rgba(var(--accent-rgb),_0.18)] tw:[background:rgba(255,_255,_255,_0.18)] tw:[&_.btn]:rounded-[999px] tw:[&_.btn]:p-[11px_18px] tw:[&_.btn]:min-w-[170px] tw:[&_.btn]:flex-[0_0_auto] tw:[&_.btn]:whitespace-normal tw:[&_.btn]:w-[auto] tw:[&_.btn]:h-[auto] tw:[&_.btn]:min-h-[44px]">
        <div className="lesson-agent-head tw:grid tw:gap-[6px] tw:max-w-[680px]">
          <h2 className="tw:text-[clamp(1.42rem,_2.4vw,_2rem)] tw:leading-[1.28] tw:tracking-[-0.016em] tw:[font-family:'Inter',_sans-serif]">
            Практика
          </h2>
          <span className="tw:text-(--muted) tw:text-[0.86rem]">
            При открытии начнётся новая попытка или продолжится текущая.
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
            disabled={isLoading || !filesReady || !moduleId || !lessonId}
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
            : 'Прикрепите файл'
      }
      minutes={assignment.estimated_time_minutes}
      maxAttempts={assignment.maxAttempts}
      dueAt={assignment.dueAt}
      ready={Boolean(file && practiceId && !fileError)}
      busy={isChecking || isLoading || !filesReady}
      error={fileError || error || evaluationError}
      result={result}
      onSubmit={submitPractice}
      submitLabel={
        isChecking ? 'Отправляем…' : result ? 'Отправлено' : 'Отправить работу'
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
              ? 'tw:@min-[760px]:grid-cols-[minmax(0,1.65fr)_minmax(0,1fr)]'
              : '')
          }
        >
          {assignment.description && (
            <article className={card}>
              <h3 className="tw:m-[0_0_14px] tw:text-[19px]">
                Что нужно сделать
              </h3>
              <div className={'lesson-agent-description ' + markdown}>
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
              <ul className="tw:m-0 tw:p-0 tw:grid tw:gap-[15px] tw:list-none tw:text-[15px]">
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
      <section className={card}>
        <div className="tw:flex tw:items-center tw:justify-between tw:gap-[12px] tw:flex-wrap">
          <h3 className="tw:m-0 tw:text-[19px]">Ваше решение</h3>
          {textExtension && (
            <div className="tw:flex tw:flex-wrap tw:gap-[6px] tw:[&_button[aria-pressed=true]]:bg-(--surface) tw:[&_button[aria-pressed=true]]:border-(--ink-accent)">
              {(['text', 'file'] as const).map((mode) => (
                <button
                  key={mode}
                  type="button"
                  className={secondary}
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
              markdown + ' tw:text-[14px] tw:text-(--muted) tw:mt-[10px]'
            }
          >
            <ReactMarkdown remarkPlugins={[remarkGfm]}>
              {normalizeAssignmentText(assignment.submission_instructions)}
            </ReactMarkdown>
          </div>
        )}
        <div className="tw:mt-[16px]">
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
              <label
                className="tw:flex tw:flex-wrap tw:items-center tw:gap-[14px] tw:rounded-[12px] tw:border tw:border-solid tw:border-(--line) tw:bg-(--panel-bg) tw:p-[15px] tw:cursor-pointer tw:has-disabled:cursor-default tw:hover:border-(--ink-accent) tw:focus-within:outline-2 tw:focus-within:outline-(--eyebrow)"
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
                  <strong className="tw:block tw:text-[15px]">
                    Перетащите файл сюда
                  </strong>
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
              {file && (
                <div className="tw:mt-[12px] tw:flex tw:items-center tw:gap-[12px] tw:rounded-[10px] tw:p-[10px_16px] tw:bg-[#deefdf] tw:dark:bg-[#293f32] tw:text-[#205634] tw:dark:text-[#9ae1af]">
                  <Glyph name="file" />
                  <span className="tw:min-w-0 tw:flex-1 tw:text-(--heading) tw:text-[14px]">
                    <strong className="tw:block">{file.name}</strong>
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
