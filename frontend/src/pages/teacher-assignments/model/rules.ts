import type { Assignment, AssignmentSettings, Attempt, Review } from './types';

export function validateAssignment(a: Assignment): string[] {
  const errors: string[] = [];
  if (!a.title.trim()) errors.push('Укажите название задания.');
  if (!Number.isFinite(a.maxScore) || a.maxScore <= 0)
    errors.push('Максимальный балл должен быть больше нуля.');
  if (
    !Number.isFinite(a.passScore) ||
    a.passScore < 0 ||
    a.passScore > a.maxScore
  )
    errors.push('Проходной балл должен быть от нуля до максимального.');
  if (!Number.isInteger(a.attempts) || a.attempts < 1)
    errors.push('Укажите хотя бы одну попытку.');
  if (!Number.isInteger(a.minutes) || a.minutes < 0)
    errors.push('Время выполнения не может быть отрицательным.');
  if (a.availableFrom && a.dueAt && a.availableFrom >= a.dueAt)
    errors.push('Дедлайн должен быть позже даты открытия.');
  if (a.kind === 'file') {
    if (!a.instructions.trim()) errors.push('Добавьте инструкции к практике.');
    if (!a.criteria.trim()) errors.push('Добавьте критерии оценки.');
  } else {
    if (!a.questions.length) errors.push('Добавьте хотя бы один вопрос.');
    a.questions.forEach((q, i) => {
      if (!q.text.trim()) errors.push(`Вопрос ${i + 1}: заполните текст.`);
      if (
        a.kind === 'choice' &&
        (q.options.length < 2 ||
          q.options.some((o) => !o.trim()) ||
          q.correct < 0 ||
          q.correct >= q.options.length)
      )
        errors.push(
          `Вопрос ${i + 1}: нужны минимум два заполненных варианта и один правильный ответ.`,
        );
    });
  }
  return errors;
}
export function needsReview(
  attempt: Attempt,
  settings: AssignmentSettings,
): boolean {
  return (
    attempt.status === 'submitted' &&
    !attempt.reviews.length &&
    settings.policy !== 'ai' &&
    (settings.policy === 'teacher' || Boolean(attempt.aiFeedback))
  );
}
export function saveReview(attempt: Attempt, review: Review): Attempt {
  if (attempt.status !== 'submitted')
    throw new Error('Проверять можно только сданную работу.');
  const existing = attempt.reviews.find((r) => r.id === review.id);
  if (existing && existing.authorId !== review.authorId)
    throw new Error('Нельзя изменить чужую проверку.');
  return {
    ...attempt,
    reviews: existing
      ? attempt.reviews.map((r) => (r.id === review.id ? review : r))
      : [...attempt.reviews, review],
  };
}
