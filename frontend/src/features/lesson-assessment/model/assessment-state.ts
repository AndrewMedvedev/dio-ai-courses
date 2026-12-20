import { create } from 'zustand';
import {
  refreshAssessmentAfterSubmission,
  type CreatedPractice,
} from '../api/assessment-api';
import { usePersistenceScope } from '@/entities/session';
import { useLocalState } from '@/shared/lib/storage';
import type {
  AssessmentResult,
  LessonTest,
  PracticeAssignment,
  TestAnswers,
} from './types';

type Operation = 'generate' | 'check' | 'recover';
interface AssessmentState {
  test: LessonTest | null;
  assignment: PracticeAssignment | null;
  practiceId: string | null;
  answers: TestAnswers;
  questionIndex: number;
  solution: string;
  solutionExtension?: string;
  entryMode: 'text' | 'file' | null;
  result: AssessmentResult | null;
  operation: Operation | null;
  error: string;
}
const EMPTY: AssessmentState = {
  test: null,
  assignment: null,
  practiceId: null,
  answers: {},
  questionIndex: 0,
  solution: '',
  entryMode: null,
  result: null,
  operation: null,
  error: '',
};
const usePendingAssessments = create<{
  operations: Record<string, Operation | undefined>;
}>(() => ({ operations: {} }));

export function useAssessmentState(
  kind: 'test' | 'practice',
  moduleId?: string,
  lessonId?: string,
  unitType = 'LESSON',
  unitId = lessonId,
) {
  const scope = usePersistenceScope();
  const key =
    unitType === 'LESSON'
      ? `lesson-assessment:${scope}:${moduleId}:${unitId}:${kind}:v2`
      : `lesson-assessment:${scope}:${unitType}:${unitId ?? ''}:${kind}:v3`;
  const [state, setState] = useLocalState(key, EMPTY);
  const pending = usePendingAssessments((value) => value.operations[key]);
  const setField = <K extends keyof AssessmentState>(
    field: K,
    value:
      | AssessmentState[K]
      | ((previous: AssessmentState[K]) => AssessmentState[K]),
  ) => {
    setState((previous) => ({
      ...previous,
      [field]: typeof value === 'function' ? value(previous[field]) : value,
    }));
  };
  const start = (operation: Operation) => {
    if (usePendingAssessments.getState().operations[key]) return false;
    usePendingAssessments.setState((previous) => ({
      operations: { ...previous.operations, [key]: operation },
    }));
    setState((previous) => ({ ...previous, operation, error: '' }));
    return true;
  };
  const finish = () => {
    setField('operation', null);
    usePendingAssessments.setState((previous) => ({
      operations: { ...previous.operations, [key]: undefined },
    }));
  };
  const applyAttempt = ({ practiceId, practice }: CreatedPractice) => {
    setState((previous) => ({
      ...(!previous.result && previous.practiceId === practiceId
        ? previous
        : EMPTY),
      practiceId,
      ...(kind === 'test' ? { test: practice } : { assignment: practice }),
    }));
  };
  const recover = async (courseId: string) => {
    if (!state.practiceId || !courseId || !start('recover')) return;
    try {
      const result = await refreshAssessmentAfterSubmission(
        state.practiceId,
        courseId,
      );
      if (result) setField('result', result);
      else
        setField(
          'error',
          'Сервер не подтвердил отправку. Проверьте историю попыток.',
        );
    } catch {
      setField(
        'error',
        'Не удалось получить статус отправки. Повторите проверку статуса.',
      );
    } finally {
      finish();
    }
  };
  return {
    state,
    applyAttempt,
    recover,
    isRecovering: pending === 'recover',
    setField,
    key,
    start,
    finish,
    isLoading: pending === 'generate',
    isChecking: pending === 'check' || pending === 'recover',
    error:
      state.error ||
      (state.operation && !pending
        ? 'Страница была обновлена во время запроса. Результат не получен; запрос автоматически не повторяется.'
        : ''),
  };
}

export function resultLabel(result: AssessmentResult) {
  if (result.status === 'pending') return 'Ожидает проверки';
  if (result.status === 'error') return 'Ошибка проверки';
  if (result.result === 'needs_revision') return 'Нужна доработка';
  if (result.is_passed || result.result === 'passed') return 'Зачтено';
  if (
    result.result === 'failed' ||
    (!result.result && result.is_passed === false)
  )
    return 'Не зачтено';
  return 'Проверка завершена';
}
