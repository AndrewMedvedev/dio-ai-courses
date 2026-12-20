import { asRecord } from '@/shared/api';

export function lessonPolicy(course: unknown, unit?: unknown) {
  const data = asRecord(course),
    node = asRecord(unit);
  const settings = asRecord(
    data.assignmentSettings ?? data.assignment_settings,
  );
  const rules = asRecord(data.courseSettings ?? data.course_settings);
  const rawTypes = node.assignmentTypes ?? node.assignment_types;
  const types = Array.isArray(rawTypes)
    ? rawTypes.map((value) => String(value).toUpperCase())
    : [];
  const tests =
    (settings.testsEnabled ?? settings.tests_enabled) !== false &&
    types.includes('TEST');
  const practice =
    (settings.practiceEnabled ?? settings.practice_enabled) !== false &&
    types.includes('PRACTICE');
  const mentor = (rules.mentorEnabled ?? rules.mentor_enabled) !== false;
  const manual =
    (settings.creationPolicy ?? settings.creation_policy) !== 'AI_ONLY' &&
    (settings.creationPolicy ?? settings.creation_policy) !== 'ai_only';
  return {
    tests,
    practice,
    mentor,
    manual,
    allows: (tab: string) =>
      tab === 'theory' ||
      (tab === 'questions' ? tests : tab === 'practice' && practice),
  };
}

/** Mirrors the API check for the immediately preceding lesson. */
export function lessonLocks(
  course: { blocks: { lessons: { id: string }[] }[] } | null,
  progress: Record<string, unknown>,
) {
  const locks = new Map<string, string>();
  const data = asRecord(course);
  const rules = asRecord(data.courseSettings ?? data.course_settings);
  const navigation = rules.navigationPolicy ?? rules.navigation_policy;
  if (
    !course ||
    (navigation !== 'sequential' && navigation !== 'require_completion')
  )
    return locks;
  let previous: { id: string; assignmentTypes?: string[] } | undefined;
  for (const block of course.blocks)
    for (const lesson of block.lessons) {
      if (previous) {
        const state = asRecord(progress[previous.id]);
        if (!progress[previous.id])
          locks.set(lesson.id, 'Сначала откройте предыдущий урок');
        else if (navigation === 'require_completion') {
          if (!state.theoryCompletedAt)
            locks.set(lesson.id, 'Прочитайте теорию предыдущего урока');
          else if (
            lessonPolicy(course, previous).practice &&
            !state.practiceCompletedAt
          )
            locks.set(lesson.id, 'Завершите практику предыдущего урока');
          else if (
            lessonPolicy(course, previous).tests &&
            !state.testCompletedAt
          )
            locks.set(lesson.id, 'Пройдите тест предыдущего урока');
        }
      }
      previous = lesson;
    }
  return locks;
}
