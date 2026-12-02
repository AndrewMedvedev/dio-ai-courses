import type { DndLesson, DndModule } from '../model/types';

export function pairCards(targetId: string, sourceId: string): string[] {
  return targetId && sourceId && targetId !== sourceId
    ? [targetId, sourceId]
    : [];
}

export function freeLessons<T extends { id: string }>(
  lessons: T[],
  modules: Pick<DndModule, 'lessonIds'>[],
): T[] {
  const assigned = new Set(modules.flatMap((module) => module.lessonIds));
  return lessons.filter((lesson) => !assigned.has(lesson.id));
}

export function moveInList<T>(items: T[], from: number, to: number): T[] {
  if (
    from < 0 ||
    from >= items.length ||
    to < 0 ||
    to >= items.length ||
    from === to
  )
    return items;
  const next = [...items];
  const [moved] = next.splice(from, 1);
  next.splice(to, 0, moved);
  return next;
}

/** Convert the insertion boundary shown on the canvas to the final, zero-based position. */
export function lessonInsertion(
  targetIds: string[],
  lessonId: string,
  boundary: number,
): { index: number; changed: boolean } {
  const sourceIndex = targetIds.indexOf(lessonId);
  const position = Math.max(0, Math.min(boundary, targetIds.length));
  const index =
    sourceIndex >= 0 && sourceIndex < position ? position - 1 : position;
  return { index, changed: sourceIndex !== index };
}

/** Includes lessons parked locally: the API still keeps them in their source module. */
export function serverLessonIds(
  module: DndModule,
  lessons: DndLesson[],
): string[] {
  return [
    ...new Set([
      ...module.lessonIds,
      ...lessons
        .filter((lesson) => !lesson.isLocal && lesson.moduleId === module.id)
        .map((lesson) => lesson.id),
    ]),
  ];
}
