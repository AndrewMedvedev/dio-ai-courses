import { toText } from '@/shared/lib/text';
import {
  asRecord,
  asRecords,
  attachmentsApi,
  jsonRequest,
  requestJson,
  type RawApiRecord,
} from '@/shared/api';
import type {
  AssessmentResult,
  LessonTest,
  PracticeAssignment,
  TestAnswers,
  EvaluationResponse,
  EvaluationOutcome,
} from '../model/types';

export type AssessmentUnitType = 'COURSE_VERSION' | 'MODULE' | 'LESSON';
export type AssessmentAssignmentType = 'TEST' | 'PRACTICE';
export interface AssessmentUnitContext {
  unitType: AssessmentUnitType;
  unitId: string;
  courseId: string;
  courseVersionId: string;
  assignmentType: AssessmentAssignmentType;
}
export interface CreatedPractice {
  practice: LessonTest | PracticeAssignment;
  practiceId: string;
  assignmentId?: string;
  versionId?: string;
}

export type AssessmentUnitDto = 'course_version' | 'module' | 'lesson';

export interface ReadAttemptBasicInfoDTO extends RawApiRecord {
  id: string;
  assignmentId: string;
  versionId: string;
  memberId: string;
  courseVersionId?: string | null;
  courseVersion?: number | null;
  unitId: string;
  unitType: AssessmentUnitDto;
}

export interface MyAttemptHistory extends ReadAttemptBasicInfoDTO {
  title: string;
  attempt: number;
  status: string;
  createdAt: string;
}

export interface AssessmentPage<T> {
  items: T[];
  meta?: {
    total?: number;
    pages?: number;
    hasNext?: boolean;
    has_next?: boolean;
  };
  total?: number;
  pages?: number;
  hasNext?: boolean;
  has_next?: boolean;
}
const id = encodeURIComponent;
export const serializeAssessmentUnitType = (unitType: AssessmentUnitType) =>
  unitType === 'COURSE_VERSION' ? 'course_version' : unitType.toLowerCase();
const unitBase = (unitType: AssessmentUnitType, unitId: string) =>
  '/assignments/unit/' +
  serializeAssessmentUnitType(unitType) +
  '/' +
  id(unitId);

export function listCourseAttempts(
  courseId: string,
  page: number,
  size: number,
  needsReview?: boolean,
  signal?: AbortSignal,
): Promise<AssessmentPage<ReadAttemptBasicInfoDTO>> {
  const query = new URLSearchParams({ page: String(page), size: String(size) });
  if (needsReview !== undefined) query.set('needs_review', String(needsReview));
  return requestJson(
    '/attempts/courses/' + id(courseId) + '?' + query.toString(),
    { ...(signal ? { signal } : {}), cache: 'no-store' },
  );
}

export async function listUnitAssignments(
  unitType: AssessmentUnitType,
  unitId: string,
  page = 1,
  size = 50,
  signal?: AbortSignal,
) {
  return requestJson(
    unitBase(unitType, unitId) + '?page=' + page + '&size=' + size,
    {
      ...(signal ? { signal } : {}),
      cache: 'no-store',
    },
  );
}

export async function getLatestAssignmentVersion(
  assignmentId: string,
  signal: AbortSignal,
) {
  let latest: RawApiRecord | undefined;
  for (let page = 1; ; page++) {
    const result = await requestJson(
      `/assignments/${id(assignmentId)}/versions?page=${page}&size=50`,
      { signal, cache: 'no-store' },
    );
    for (const version of asRecords(result.items)) {
      if (!latest || Number(version.version) > Number(latest.version))
        latest = version;
    }
    const meta = asRecord(result.meta);
    if (!(meta.hasNext ?? meta.has_next)) break;
  }
  if (!latest?.content || !latest.rules)
    throw new Error('Версия задания недоступна.');
  return latest;
}

export async function createAssignment(
  unitType: AssessmentUnitType,
  unitId: string,
  body: {
    type: 'test' | 'practice';
    title: string;
    description: string;
    content: RawApiRecord;
    rules: RawApiRecord;
  },
) {
  return jsonRequest(unitBase(unitType, unitId), 'POST', body);
}

export async function getAssignment(
  assignmentId: string,
  signal?: AbortSignal,
) {
  return requestJson(
    '/assignments/' + id(assignmentId),
    signal ? { signal } : {},
  );
}

export async function getAssignmentVersion(
  assignmentId: string,
  versionId: string,
  member = false,
  signal?: AbortSignal,
) {
  return requestJson(
    '/assignments/' +
      id(assignmentId) +
      '/versions/' +
      id(versionId) +
      (member ? '/member' : ''),
    signal ? { signal } : {},
  );
}

export async function createAssignmentVersion(
  assignmentId: string,
  body: {
    title: string;
    description: string;
    content: RawApiRecord;
    rules: RawApiRecord;
  },
) {
  return jsonRequest(
    '/assignments/' + id(assignmentId) + '/versions',
    'POST',
    body,
  );
}

export async function updateAssignmentStatus(
  assignmentId: string,
  action: 'publish' | 'archive',
) {
  return requestJson('/assignments/' + id(assignmentId) + '/' + action, {
    method: 'POST',
  });
}

export async function deleteDraftAssignment(assignmentId: string) {
  return requestJson('/assignments/' + id(assignmentId), { method: 'DELETE' });
}

async function startAttempt(
  context: AssessmentUnitContext,
): Promise<CreatedPractice> {
  const data = await requestJson(
    '/attempts/unit/' +
      id(context.unitId) +
      '/unit-type/' +
      serializeAssessmentUnitType(context.unitType) +
      '/assignment-type/' +
      context.assignmentType.toLowerCase(),
    { method: 'POST' },
  );
  const version = asRecord(data.version),
    content = asRecord(version.content),
    rules = asRecord(version.rules);
  const attemptId = toText(data.attemptId);
  const kind = context.assignmentType;
  const typeValue = toText(content.testType ?? content.test_type).toUpperCase();
  if (
    !attemptId ||
    (kind === 'TEST' && toText(content.type).toUpperCase() !== 'TEST') ||
    (kind === 'PRACTICE' && toText(content.type).toUpperCase() !== 'PRACTICE')
  )
    throw new Error('Сервер не вернул задание для этой попытки.');
  const limits = {
    ...(typeof rules.maxAttempts === 'number'
      ? { maxAttempts: rules.maxAttempts }
      : {}),
    ...(typeof rules.dueAt === 'string' ? { dueAt: rules.dueAt } : {}),

    ...(typeof rules.timeLimitSeconds === 'number'
      ? { estimated_time_minutes: Math.ceil(rules.timeLimitSeconds / 60) }
      : {}),
  };
  const title = toText(version.title ?? ''),
    description = toText(version.description ?? '');
  if (kind === 'TEST') {
    const questions = asRecords(content.questions).map((question) => ({
      text: toText(question.text ?? ''),
      options: Array.isArray(question.options)
        ? question.options.map(String)
        : undefined,
    }));
    const testType =
      typeValue === 'MULTIPLE_CHOICE'
        ? 'multiple_choice'
        : typeValue === 'DETAILED_ANSWER'
          ? 'detailed_answer'
          : '';
    if (
      !questions.length ||
      !testType ||
      questions.some(
        (question) =>
          !question.text ||
          (testType === 'multiple_choice' &&
            (question.options?.length ?? 0) < 2),
      )
    )
      throw new Error('Не удалось определить формат вопросов.');
    return {
      practiceId: attemptId,
      assignmentId: toText(version.assignmentId) || undefined,
      versionId: toText(version.id) || undefined,
      practice: {
        title,
        description,
        questions,
        test_type: testType,
        ...limits,
      },
    };
  }
  const tasks = Array.isArray(content.tasks)
    ? content.tasks
        .map((task, index) => `${index + 1}. ${toText(task)}`)
        .join('\n')
    : '';
  const extensions = content.allowedExtensions ?? content.allowed_extensions;
  const criteria = content.evaluationCriteria ?? content.evaluation_criteria;
  return {
    practiceId: attemptId,
    assignmentId: toText(version.assignmentId) || undefined,
    versionId: toText(version.id) || undefined,
    practice: {
      title,
      ...limits,
      description: [description, content.instructions, tasks]
        .map(toText)
        .filter(Boolean)
        .join('\n\n'),
      evaluation_criteria: Array.isArray(criteria) ? criteria.map(String) : [],
      allowed_extensions: Array.isArray(extensions)
        ? extensions.map(String)
        : ['*'],
      submission_instructions: toText(content.submissionInstructions ?? ''),
    },
  };
}

export const startAssessmentAttempt = startAttempt;
export const generateLessonTest = (lessonId: string) =>
  startAttempt({
    unitType: 'LESSON',
    unitId: lessonId,
    courseId: '',
    courseVersionId: '',
    assignmentType: 'TEST',
  });
export const generateLessonPractice = (lessonId: string) =>
  startAttempt({
    unitType: 'LESSON',
    unitId: lessonId,
    courseId: '',
    courseVersionId: '',
    assignmentType: 'PRACTICE',
  });

async function submit(
  attemptId: string,
  context: AssessmentUnitContext,
  body: RawApiRecord,
): Promise<AssessmentResult> {
  await jsonRequest(
    '/attempts/' +
      id(attemptId) +
      '/unit/' +
      id(context.unitId) +
      '/unit-type/' +
      serializeAssessmentUnitType(context.unitType) +
      '/submit',
    'POST',
    body,
  );
  return {
    status: 'pending',
    ai_feedback: 'Работа отправлена. Ожидаем проверку.',
  };
}

export function submitAssessmentTest(
  attemptId: string,
  context: AssessmentUnitContext,
  test: LessonTest,
  answers: TestAnswers,
) {
  const testType =
    test.test_type === 'multiple_choice'
      ? 'multiple_choice'
      : 'detailed_answer';
  const responses = test.questions?.map((question, questionIndex) => {
    const answer = answers[questionIndex];
    if (testType === 'multiple_choice') {
      if (
        typeof answer !== 'number' ||
        !Number.isInteger(answer) ||
        question.options?.[answer] === undefined
      )
        throw new Error('Выберите один вариант для каждого вопроса.');
      return { questionIndex, optionIndex: answer };
    }
    const text = toText(answer ?? '').trim();
    if (!text || text.length > 20000)
      throw new Error('Ответ должен содержать от 1 до 20 000 символов.');
    return { questionIndex, text };
  });
  return submit(attemptId, context, { type: 'test', testType, responses });
}

export async function submitAssessmentPractice(
  attemptId: string,
  context: AssessmentUnitContext,
  file: File,
) {
  const uploaded = await attachmentsApi.uploadAttachment(
    file,
    'practice',
    attemptId,
  );
  if (!uploaded.id) throw new Error('Хранилище не подтвердило загрузку файла.');
  return submit(attemptId, context, {
    type: 'practice',
    storedObjectId: uploaded.id,
  });
}

export function checkLessonTest(
  attemptId: string,
  lessonId: string,
  test: LessonTest,
  answers: TestAnswers,
) {
  return submitAssessmentTest(
    attemptId,
    {
      unitType: 'LESSON',
      unitId: lessonId,
      courseId: '',
      courseVersionId: '',
      assignmentType: 'TEST',
    },
    test,
    answers,
  );
}
export function checkLessonPractice(
  attemptId: string,
  lessonId: string,
  file: File,
) {
  return submitAssessmentPractice(
    attemptId,
    {
      unitType: 'LESSON',
      unitId: lessonId,
      courseId: '',
      courseVersionId: '',
      assignmentType: 'PRACTICE',
    },
    file,
  );
}

export async function refreshAssessmentAfterSubmission(
  attemptId: string,
  courseId: string,
  signal?: AbortSignal,
): Promise<AssessmentResult | null> {
  const attempt = await requestJson(
    '/attempts/' + id(attemptId) + '/my/courses/' + id(courseId),
    { ...(signal ? { signal } : {}), cache: 'no-store' },
  );
  const status = toText(attempt.status).toLowerCase();
  return status === 'submitted'
    ? { status: 'pending', ai_feedback: 'Работа отправлена. Ожидаем проверку.' }
    : null;
}

export async function listAssessmentAttempts(
  context: AssessmentUnitContext,
  page = 1,
  size = 10,
  signal?: AbortSignal,
): Promise<AssessmentPage<MyAttemptHistory>> {
  return requestJson(
    '/attempts/my/unit/' +
      id(context.unitId) +
      '/unit-type/' +
      serializeAssessmentUnitType(context.unitType) +
      '/type/' +
      context.assignmentType.toLowerCase() +
      '?page=' +
      page +
      '&size=' +
      size,
    { ...(signal ? { signal } : {}), cache: 'no-store' },
  );
}

export interface UpdateEvaluationRequest {
  result?: EvaluationOutcome;
  score?: number;
  feedback?: string;
}

export function getEvaluationById(
  courseId: string,
  evaluationId: string,
  signal?: AbortSignal,
): Promise<EvaluationResponse> {
  return requestJson(
    '/courses/' + id(courseId) + '/evaluations/' + id(evaluationId),
    { ...(signal ? { signal } : {}), cache: 'no-store' },
  );
}

export function updateEvaluation(
  courseId: string,
  evaluationId: string,
  body: UpdateEvaluationRequest,
  signal?: AbortSignal,
): Promise<EvaluationResponse> {
  if (!Object.keys(body).length)
    throw new Error('Не указаны изменённые поля оценки.');
  return jsonRequest(
    '/courses/' + id(courseId) + '/evaluations/' + id(evaluationId),
    'PUT',
    body,
    signal ? { signal } : {},
  );
}

export async function listAttemptEvaluations(
  courseId: string,
  attemptId: string,
  examiner: 'student' | 'teacher',
  signal: AbortSignal,
): Promise<EvaluationResponse[]> {
  const items: EvaluationResponse[] = [];
  for (let pageNumber = 1; !signal.aborted; pageNumber += 1) {
    const path =
      '/courses/' +
      id(courseId) +
      '/evaluations/' +
      (examiner === 'student' ? 'my/' : '') +
      'attempt/' +
      id(attemptId) +
      '?page=' +
      pageNumber +
      '&size=50';
    const page = await requestJson<AssessmentPage<EvaluationResponse>>(path, {
      signal,
      cache: 'no-store',
    });
    items.push(...page.items);
    const meta = asRecord(page.meta);
    const hasNext = meta.hasNext ?? meta.has_next;
    if (
      typeof hasNext === 'boolean'
        ? !hasNext
        : !(Number(meta.pages) > pageNumber)
    )
      break;
  }
  return items;
}

export async function getEvaluation(
  courseId: string,
  attemptId: string,
  signal: AbortSignal,
): Promise<AssessmentResult | null> {
  const list = await listAttemptEvaluations(
    courseId,
    attemptId,
    'student',
    signal,
  );
  if (signal.aborted) return null;
  list.sort((a, b) => {
    if (a.completedAt === null) return b.completedAt === null ? 0 : 1;
    if (b.completedAt === null) return -1;
    return b.completedAt.localeCompare(a.completedAt);
  });
  const current =
    list.find((evaluation) => evaluation.examinerType === 'teacher') ?? list[0];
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
