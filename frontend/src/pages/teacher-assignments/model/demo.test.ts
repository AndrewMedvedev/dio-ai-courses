import assert from 'node:assert/strict';
import { test } from 'node:test';
import { demoAssignments, demoAttempts, newAssignment } from './demo';
import { needsReview, saveReview, validateAssignment } from './rules';
import type { Review } from './types';

void test('all three assignment types validate and an empty draft does not', () => {
  for (const assignment of demoAssignments)
    assert.deepEqual(validateAssignment(assignment), [], assignment.title);
  assert.ok(validateAssignment(newAssignment()).length > 0);
  assert.ok(
    validateAssignment({ ...demoAssignments[0], passScore: 11 }).length,
  );
  assert.ok(
    validateAssignment({
      ...demoAssignments[0],
      availableFrom: '2026-12-25T18:00',
    }).length,
  );
  assert.ok(
    validateAssignment({ ...demoAssignments[0], questions: [] }).length,
  );
  assert.ok(
    validateAssignment({
      ...demoAssignments[0],
      questions: [{ ...demoAssignments[0].questions[0], correct: 99 }],
    }).length,
  );
});
void test('queue respects policy and any completed teacher review removes a work', () => {
  assert.equal(
    demoAttempts.filter((a) =>
      needsReview(a, { practice: true, tests: true, policy: 'hybrid' }),
    ).length,
    3,
  );
  assert.equal(
    needsReview(demoAttempts[0], { practice: true, tests: true, policy: 'ai' }),
    false,
  );
  const review: Review = {
    id: 'my-review',
    authorId: 'demo-teacher',
    author: 'Вы',
    result: 'failed',
    score: 0,
    feedback: 'Нужно повторить тему.',
    updatedAt: new Date().toISOString(),
  };
  const checked = saveReview(demoAttempts[0], review);
  assert.equal(
    needsReview(checked, { practice: true, tests: true, policy: 'teacher' }),
    false,
  );
  assert.equal(checked.reviews.length, 1);
  assert.equal(
    saveReview(checked, { ...review, feedback: 'Изменённый отзыв' }).reviews
      .length,
    1,
  );
  assert.throws(() => saveReview(checked, { ...review, authorId: 'other' }));
  assert.throws(() => saveReview(demoAttempts[1], review));
});
void test('editing and archiving retain submitted answers and old assignment snapshots', async () => {
  const data = new Map<string, string>();
  Object.defineProperty(globalThis, 'sessionStorage', {
    configurable: true,
    value: {
      getItem: (key: string) => data.get(key) ?? null,
      setItem: (key: string, value: string) => data.set(key, value),
      removeItem: (key: string) => data.delete(key),
    },
  });
  const { useTeacherDemo } = await import('./store');
  useTeacherDemo.getState().reset();
  const original = useTeacherDemo.getState().assignments[1];
  const originalAnswer = structuredClone(useTeacherDemo.getState().attempts[0]);
  useTeacherDemo.getState().saveAssignment({
    ...original,
    version: 2,
    title: 'Новый вопрос',
    questions: [{ ...original.questions[0], text: 'Другой вопрос' }],
  });
  assert.equal(
    useTeacherDemo.getState().versions[`${original.id}:1`].title,
    original.title,
  );
  useTeacherDemo.getState().setStatus(original.id, 'archived');
  assert.deepEqual(useTeacherDemo.getState().attempts[0], originalAnswer);
  assert.equal(useTeacherDemo.getState().assignments[1].status, 'archived');
  useTeacherDemo.getState().setStatus('api-file', 'published');
  assert.equal(useTeacherDemo.getState().assignments[2].status, 'archived');
});
