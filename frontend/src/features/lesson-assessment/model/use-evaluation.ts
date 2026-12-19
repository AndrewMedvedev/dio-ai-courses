import { useEffect, useRef, useState } from 'react';
import { getEvaluation } from '../api/assessment-api';
import type { AssessmentResult } from './types';
export function useEvaluation(
  courseId: string | undefined,
  attemptId: string | null,
  pending: boolean,
  save: (result: AssessmentResult) => void,
) {
  const latest = useRef(save);
  latest.current = save;
  const [error, setError] = useState('');
  useEffect(() => {
    setError('');
    if (!pending || !courseId || !attemptId) return;
    const controller = new AbortController();
    let timer: number | undefined;
    let delay = 2000;
    const poll = async () => {
      try {
        const result = await getEvaluation(
          courseId,
          attemptId,
          controller.signal,
        );
        if (controller.signal.aborted) return;
        setError('');
        if (result) {
          latest.current(result);
          return;
        }
      } catch {
        if (controller.signal.aborted) return;
        setError('Не удалось загрузить оценку. Повторим запрос автоматически.');
      }
      timer = window.setTimeout(() => void poll(), delay);
      delay = Math.min(delay * 2, 60000);
    };
    void poll();
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [courseId, attemptId, pending]);
  return error;
}
