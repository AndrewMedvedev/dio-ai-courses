import { toText } from '@/shared/lib/text';
import {
  asRecord,
  asRecords,
  attachmentsApi,
  jsonRequest,
  requestJson,
} from '@/shared/api';
import type {
  AssessmentResult,
  LessonTest,
  PracticeAssignment,
  TestAnswers,
} from '../model/types';

type Kind = 'test' | 'practice';
export interface CreatedPractice {
  practice: LessonTest | PracticeAssignment;
  practiceId: string;
}
const id = encodeURIComponent;
async function startAttempt(
  lessonId: string,
  kind: Kind,
): Promise<CreatedPractice> {
  const data = await requestJson(
    '/attempts/unit/' +
      id(lessonId) +
      '/unit-type/lesson/assignment-type/' +
      kind,
    { method: 'POST' },
  );
  const version = asRecord(data.version),
    content = asRecord(version.content),
    rules = asRecord(version.rules);
  if (
    typeof data.attemptId !== 'string' ||
    !data.attemptId ||
    content.type !== kind
  )
    throw new Error('Сервер не вернул задание для этой попытки.');
  const title = toText(version.title ?? ''),
    description = toText(version.description ?? '');
  const limits = {
    ...(typeof rules.maxAttempts === 'number'
      ? { maxAttempts: rules.maxAttempts }
      : {}),
    ...(typeof rules.dueAt === 'string' ? { dueAt: rules.dueAt } : {}),
    ...(rules.timeLimitSeconds
      ? {
          estimated_time_minutes: Math.ceil(
            Number(rules.timeLimitSeconds) / 60,
          ),
        }
      : {}),
  };
  if (kind === 'test') {
    const questions = asRecords(content.questions).map((q) => ({
      text: toText(q.text ?? ''),
      options: Array.isArray(q.options) ? q.options.map(String) : undefined,
    }));
    const type =
      content.testType ??
      content.test_type ??
      (questions.every((q) => q.options?.length)
        ? 'multiple_choice'
        : 'detailed_answer');
    if (
      !questions.length ||
      !['multiple_choice', 'detailed_answer'].includes(toText(type)) ||
      questions.some(
        (q) =>
          !q.text ||
          (type === 'multiple_choice' && (q.options?.length ?? 0) < 2) ||
          (type === 'detailed_answer' && q.options?.length),
      )
    )
      throw new Error('Не удалось определить формат вопросов.');
    return {
      practiceId: data.attemptId,
      practice: {
        title,
        description,
        questions,
        test_type: toText(type),
        ...limits,
      },
    };
  }
  const tasks = Array.isArray(content.tasks)
    ? content.tasks
        .map((task, i) => toText(i + 1) + '. ' + toText(task))
        .join('\n')
    : '';
  const extensions = content.allowedExtensions ?? content.allowed_extensions;
  const criteria = content.evaluationCriteria ?? content.evaluation_criteria;
  return {
    practiceId: data.attemptId,
    practice: {
      title,
      ...limits,
      description: [description, content.instructions, tasks]
        .filter(Boolean)
        .join('\n\n'),
      evaluation_criteria: Array.isArray(criteria) ? criteria.map(String) : [],
      allowed_extensions: Array.isArray(extensions)
        ? extensions.map(String)
        : ['*'],
      submission_instructions: toText(
        content.submissionInstructions ?? content.submission_instructions ?? '',
      ),
    },
  };
}
export const generateLessonTest = (lessonId: string) =>
  startAttempt(lessonId, 'test');
export const generateLessonPractice = (lessonId: string) =>
  startAttempt(lessonId, 'practice');
async function submit(
  attemptId: string,
  lessonId: string,
  body: unknown,
): Promise<AssessmentResult> {
  await jsonRequest(
    '/attempts/' +
      id(attemptId) +
      '/unit/' +
      id(lessonId) +
      '/unit-type/lesson/submit',
    'POST',
    body,
  );
  return {
    status: 'pending',
    ai_feedback: 'Работа отправлена. Ожидаем проверку.',
  };
}
export function checkLessonTest(
  attemptId: string,
  lessonId: string,
  test: LessonTest,
  answers: TestAnswers,
) {
  const responses = test.questions?.map((q, questionIndex) => {
    const answer = answers[questionIndex];
    if (test.test_type === 'multiple_choice') {
      if (
        typeof answer !== 'number' ||
        !Number.isInteger(answer) ||
        q.options?.[answer] === undefined
      )
        throw new Error('Выберите один вариант для каждого вопроса.');
      return { questionIndex, optionIndex: answer };
    }
    const text = toText(answer ?? '').trim();
    if (!text || text.length > 20000)
      throw new Error('Ответ должен содержать от 1 до 20 000 символов.');
    return { questionIndex, text };
  });
  return submit(attemptId, lessonId, {
    type: 'test',
    testType: test.test_type,
    responses,
  });
}
export async function checkLessonPractice(
  attemptId: string,
  lessonId: string,
  file: File,
) {
  const uploaded = await attachmentsApi.uploadAttachment(
    file,
    'practice',
    attemptId,
  );
  if (!uploaded.id) throw new Error('Хранилище не подтвердило загрузку файла.');
  return submit(attemptId, lessonId, {
    type: 'practice',
    storedObjectId: uploaded.id,
  });
}
export async function getEvaluation(
  courseId: string,
  attemptId: string,
  signal: AbortSignal,
): Promise<AssessmentResult | null> {
  const page = await requestJson(
    '/courses/' + id(courseId) + '/evaluations/my/attempt/' + id(attemptId),
    { signal, cache: 'no-store' },
  );
  const list = asRecords(page.items ?? page).sort((a, b) =>
    toText(b.createdAt ?? '').localeCompare(toText(a.createdAt ?? '')),
  );
  const current = list.find((e) => e.examinerType === 'teacher') ?? list[0];
  if (
    !current ||
    current.status === 'pending' ||
    current.status === 'processing'
  )
    return null;
  if (current.status === 'error')
    return {
      status: 'error',
      ai_feedback: 'Ошибка проверки. Обратитесь к преподавателю.',
    };
  if (current.status !== 'completed') return null;
  return {
    status: 'completed',
    result: toText(current.result),
    is_passed: current.result === 'passed',
    score: typeof current.score === 'number' ? current.score : undefined,
    ai_feedback: toText(current.feedback ?? ''),
  };
}
