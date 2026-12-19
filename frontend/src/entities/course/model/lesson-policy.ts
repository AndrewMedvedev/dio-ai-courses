import { asRecord } from '@/shared/api';
export function lessonPolicy(course: unknown, lesson?: unknown) {
  const data = asRecord(course),
    unit = asRecord(lesson);
  const settings = asRecord(
    data.assignmentSettings ?? data.assignment_settings,
  );
  const rules = asRecord(data.courseSettings ?? data.course_settings);
  const types = unit.assignmentTypes ?? unit.assignment_types;
  const enabled = (kind: string) =>
    !Array.isArray(types) ||
    types.includes(kind) ||
    settings.autoGenerateMissing === true;
  const tests =
    (settings.testsEnabled ?? settings.tests_enabled) !== false &&
    enabled('test');
  const practice =
    (settings.practiceEnabled ?? settings.practice_enabled) !== false &&
    enabled('practice');
  const mentor = (rules.mentorEnabled ?? rules.mentor_enabled) !== false;
  const manual =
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
  const policy = lessonPolicy(course);
  let previous: string | undefined;
  for (const block of course.blocks)
    for (const lesson of block.lessons) {
      if (previous) {
        const state = asRecord(progress[previous]);
        if (!progress[previous])
          locks.set(lesson.id, 'Сначала откройте предыдущий урок');
        else if (navigation === 'require_completion') {
          if (!state.theoryCompletedAt)
            locks.set(lesson.id, 'Прочитайте теорию предыдущего урока');
          else if (policy.practice && !state.practiceCompletedAt)
            locks.set(lesson.id, 'Завершите практику предыдущего урока');
          else if (policy.tests && !state.testCompletedAt)
            locks.set(lesson.id, 'Пройдите тест предыдущего урока');
        }
      }
      previous = lesson.id;
    }
  return locks;
}
