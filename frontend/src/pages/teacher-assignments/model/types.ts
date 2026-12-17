export type AssignmentKind = 'choice' | 'written' | 'file';
export type AssignmentStatus = 'draft' | 'published' | 'archived';
export type EvaluationPolicy = 'teacher' | 'ai' | 'hybrid';
export type ReviewResult = 'passed' | 'failed' | 'needs_revision';
export interface Question {
  id: string;
  text: string;
  options: string[];
  correct: number;
  reference: string;
}
export interface Assignment {
  id: string;
  title: string;
  description: string;
  kind: AssignmentKind;
  section: string;
  source: 'teacher' | 'ai';
  status: AssignmentStatus;
  courseVersion: number;
  version: number;
  maxScore: number;
  passScore: number;
  attempts: number;
  minutes: number;
  availableFrom: string;
  dueAt: string;
  required: boolean;
  instructions: string;
  criteria: string;
  questions: Question[];
}
export interface Review {
  id: string;
  author: string;
  authorId: string;
  result: ReviewResult;
  score: number;
  feedback: string;
  updatedAt: string;
}
export interface Attempt {
  id: string;
  assignmentId: string;
  assignmentVersion: number;
  student: string;
  number: number;
  status: 'submitted' | 'in_progress' | 'expired';
  submittedAt: string;
  answers: string[];
  aiFeedback: string;
  reviews: Review[];
}
export interface AssignmentSettings {
  practice: boolean;
  tests: boolean;
  policy: EvaluationPolicy;
}
export const kindLabels: Record<AssignmentKind, string> = {
  choice: 'Выбор ответа',
  written: 'Развёрнутый ответ',
  file: 'Практика с файлом',
};
export const statusLabels: Record<AssignmentStatus, string> = {
  draft: 'Черновик',
  published: 'Опубликовано',
  archived: 'В архиве',
};
export const resultLabels: Record<ReviewResult, string> = {
  passed: 'Зачтено',
  failed: 'Не зачтено',
  needs_revision: 'Требует доработки',
};
export const sections = [
  'Весь курс',
  'Модуль 02 · HTTP и обмен данными',
  'Урок 1 · Клиент и сервер',
  'Урок 2 · Структура запроса',
  'Урок 3 · Методы HTTP',
];
