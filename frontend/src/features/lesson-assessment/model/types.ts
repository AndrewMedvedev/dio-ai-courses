// Тест и практическое задание урока в том виде, в каком их возвращает ИИ-агент.

export interface TestQuestion {
  id?: string;
  text?: string;
  options?: string[];
  points?: number;
  hint?: string;
}

interface AttemptRules {
  maxAttempts?: number;
  dueAt?: string;
  estimated_time_minutes?: number;
}
export interface LessonTest extends AttemptRules {
  title?: string;
  description?: string;
  test_type?: string;

  questions?: TestQuestion[];
}

export interface PracticeAssignment extends AttemptRules {
  title?: string;
  description?: string;
  evaluation_criteria?: string[];
  passing_score?: number;
  allowed_extensions?: string[];
  submission_instructions?: string;
}

export type EvaluationExaminerType = 'ai' | 'teacher' | 'hybrid';
export type EvaluationStatus = 'pending' | 'processing' | 'completed' | 'error';
export type EvaluationOutcome = 'passed' | 'failed' | 'needs_revision';

/** Серверное представление конкретной оценки. */
export interface EvaluationResponse {
  id: string;
  examinerId: string | null;
  examinerType: EvaluationExaminerType;
  canEdit: boolean;
  status: EvaluationStatus;
  result: EvaluationOutcome;
  score: number;
  feedback: string;
  completedAt: string | null;
}

/** Результат проверки теста или практики в клиентской модели. */
export interface AssessmentResult {
  status?: string;
  result?: string;
  is_passed?: boolean;
  score?: number | string;
  ai_feedback?: string;
  [key: string]: unknown;
}

/** Ответы на вопросы теста: индекс вопроса → выбранный вариант или текст. */
export type TestAnswers = Record<number, string | number>;
