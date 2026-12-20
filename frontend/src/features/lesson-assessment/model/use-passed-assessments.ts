import { useEffect, useState } from 'react';
import type { LearningCourse } from '@/entities/course';
import { asRecord, asRecords } from '@/shared/api';
import { toText } from '@/shared/lib/text';
import {
  getEvaluation,
  listAssessmentAttempts,
  type AssessmentUnitContext,
} from '../api/assessment-api';

async function hasPassed(context: AssessmentUnitContext, signal: AbortSignal) {
  for (let page = 1; !signal.aborted; page++) {
    const data = await listAssessmentAttempts(context, page, 10, signal);
    for (const attempt of asRecords(data.items)) {
      if (
        attempt.status !== 'submitted' ||
        !attempt.id ||
        attempt.unitId !== context.unitId ||
        attempt.unitType !== context.unitType.toLowerCase() ||
        attempt.courseVersionId !== context.courseVersionId
      )
        continue;
      const grade = await getEvaluation(
        context.courseId,
        toText(attempt.id),
        signal,
      );
      if (grade?.is_passed) return true;
    }
    const meta = asRecord(data.meta);
    if (!(meta.hasNext ?? meta.has_next ?? Number(meta.pages) > page)) break;
  }
  return false;
}

export function usePassedAssessments(
  course: LearningCourse | null,
  scope: string,
  revision: number,
  lesson?: { id: string; assignmentTypes?: readonly string[] } | null,
) {
  const [passed, setPassed] = useState<ReadonlySet<string>>(new Set());
  const courseId = course?.id;
  const courseVersionId = course?.versionId;
  const targets = [course, ...(course?.blocks ?? [])]
    .flatMap((unit) =>
      (unit?.assignmentTypes ?? []).map(
        (type) => `${unit === course ? courseVersionId : unit?.id}:${type}`,
      ),
    )
    .join(',');
  const lessonTargets =
    lesson?.assignmentTypes?.map((type) => `${lesson.id}:${type}`).join(',') ??
    '';
  const prefix = `${scope}:${courseId}:${courseVersionId}:`;
  function markPassed(unitId: string, type: string) {
    const key = prefix + unitId + ':' + type;
    setPassed((previous) =>
      previous.has(key) ? previous : new Set(previous).add(key),
    );
  }
  usePassHistory(
    courseId,
    courseVersionId,
    prefix,
    targets,
    revision,
    false,
    setPassed,
  );
  usePassHistory(
    courseId,
    courseVersionId,
    prefix,
    lessonTargets,
    revision,
    true,
    setPassed,
  );
  return {
    markPassed,
    isPassed: (unitId: string, type: string) =>
      passed.has(prefix + unitId + ':' + type),
  };
}

function usePassHistory(
  courseId: string | undefined,
  courseVersionId: string | undefined,
  prefix: string,
  targets: string,
  revision: number,
  lesson: boolean,
  setPassed: React.Dispatch<React.SetStateAction<ReadonlySet<string>>>,
) {
  useEffect(() => {
    if (!courseId || !courseVersionId || !targets) return;
    const controller = new AbortController();
    const queue = targets.split(',');
    async function worker() {
      while (queue.length && !controller.signal.aborted) {
        const target = queue.shift()!;
        const [unitId, assignmentType] = target.split(':');
        if (assignmentType !== 'TEST' && assignmentType !== 'PRACTICE')
          continue;
        const done = await hasPassed(
          {
            courseId: courseId!,
            courseVersionId: courseVersionId!,
            unitId,
            unitType: lesson
              ? 'LESSON'
              : unitId === courseVersionId
                ? 'COURSE_VERSION'
                : 'MODULE',
            assignmentType,
          },
          controller.signal,
        ).catch(() => null);
        if (done === null || controller.signal.aborted) continue;
        setPassed((previous) => {
          const key = prefix + target;
          if (previous.has(key) === done) return previous;
          const next = new Set(previous);
          if (done) next.add(key);
          else next.delete(key);
          return next;
        });
      }
    }
    void Promise.all(Array.from({ length: Math.min(3, queue.length) }, worker));
    return () => controller.abort();
  }, [courseId, courseVersionId, prefix, targets, revision, lesson, setPassed]);
}
