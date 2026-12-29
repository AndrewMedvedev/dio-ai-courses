import { useEffect, useState } from 'react';
import { isUuid } from '@/shared/lib/uuid';
import { fetchMyCoursesPage, getStudentProgram } from '../api/course-api';
import { getMyCourses } from '../api/members-api';
import { getCachedCourseBasicInfo } from './course-cache';
import type { LearningCourse } from './types';

type Mode = 'editor' | 'viewer';

async function findCourse(
  fetchPage: typeof getMyCourses,
  courseId: string,
  signal: AbortSignal,
) {
  for (let page = 1; !signal.aborted; page++) {
    const result = await fetchPage({ page, size: 100 }, { signal });
    const course = result.items.find((item) => item.id === courseId);
    if (course || !result.has_next || !result.items.length) return course;
  }
}

async function loadProgram(courseId: string, mode: Mode, signal: AbortSignal) {
  if (mode === 'viewer') {
    const member = await findCourse(getMyCourses, courseId, signal);
    if (member) {
      const course = await getStudentProgram(courseId, {
        signal,
        cache: 'no-store',
      });
      return { course, enrolled: true };
    }
    const authored = await findCourse(fetchMyCoursesPage, courseId, signal);
    if (!authored) return null;
    const program = await getCachedCourseBasicInfo(courseId, true);
    return { course: { ...authored, ...program }, enrolled: false };
  }
  return {
    course: await getCachedCourseBasicInfo(courseId, true),
    enrolled: false,
  };
}

export function useCourseProgram(
  courseId: string | null,
  mode: Mode,
  revision = 0,
) {
  const key =
    courseId && isUuid(courseId) ? `${mode}:${courseId}:${revision}` : '';
  const [result, setResult] = useState<{
    key: string;
    course?: LearningCourse;
    enrolled?: boolean;
    failed?: boolean;
  }>();
  useEffect(() => {
    if (!courseId || !key) return;
    const controller = new AbortController();
    const { signal } = controller;
    void loadProgram(courseId, mode, signal)
      .then((program) => {
        if (signal.aborted) return;
        if (program && !isUuid(program.course.versionId ?? ''))
          throw new Error('Не найдена версия программы курса');
        setResult({ key, ...program });
      })
      .catch(() => {
        if (!signal.aborted) setResult({ key, failed: true });
      });
    return () => controller.abort();
  }, [courseId, key, mode]);
  const current = result?.key === key ? result : null;
  return {
    pending: !!key && !current,
    failed: current?.failed,
    course: current?.course,
    enrolled: !!current?.enrolled,
  };
}
