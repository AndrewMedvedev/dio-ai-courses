import { useEffect, useState } from 'react';
import {
  fetchCourseMembersPage,
  listCourseVersions,
  type CourseVersionResponse,
} from '@/entities/course';
import { listCourseAttempts } from '@/features/lesson-assessment';

async function studentCount(id: string, signal: AbortSignal) {
  let cursor: string | undefined;
  const seen = new Set<string>();
  const students = new Set<string>();
  do {
    const result = await fetchCourseMembersPage(
      id,
      { size: 100, cursor },
      { signal },
    );
    for (const m of result.items)
      if (!m.deletedAt && m.role === 'member') students.add(m.userId || m.id);
    if (!result.hasNext) break;
    if (!result.nextCursor || seen.has(result.nextCursor))
      throw new Error('Не удалось получить всех участников');
    cursor = result.nextCursor;
    seen.add(cursor);
  } while (!signal.aborted);
  return students.size;
}

export function useWorkspaceData(
  id: string,
  edit: boolean,
  review: boolean,
  revision: number,
) {
  const [versions, setVersions] = useState<CourseVersionResponse[] | null>(
    null,
  );
  const [failed, setFailed] = useState(false);
  const [students, setStudents] = useState<number | null>(null);
  const [pending, setPending] = useState<number | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    setFailed(false);
    setVersions(null);
    setStudents(null);
    setPending(null);
    if (edit) {
      void listCourseVersions(id, signal)
        .then((rows) => {
          if (!signal.aborted) setVersions(rows);
        })
        .catch(() => {
          if (!signal.aborted) setFailed(true);
        });
      void studentCount(id, signal)
        .then((n) => {
          if (!signal.aborted) setStudents(n);
        })
        .catch(() => {});
    }
    if (review)
      void listCourseAttempts(id, 1, 1, true, signal)
        .then((data) => {
          if (!signal.aborted)
            setPending(data.meta?.total ?? data.total ?? null);
        })
        .catch(() => {});
    return () => controller.abort();
  }, [id, edit, review, revision]);
  return { versions, failed, students, pending };
}
