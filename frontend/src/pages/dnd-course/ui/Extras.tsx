import { useEffect } from 'react';
import { getProgress } from '../model/selectors';
import { useDndCourseStore } from '../model/store';

export function CourseReadyNotice() {
  const percent = useDndCourseStore((state) => getProgress(state).percent);
  const readyNoticeShown = useDndCourseStore((state) => state.celebrated);
  const markReadyNoticeShown = useDndCourseStore(
    (state) => state.markCelebrated,
  );
  const toast = useDndCourseStore((state) => state.toast);

  useEffect(() => {
    if (
      percent < 100 ||
      readyNoticeShown ||
      useDndCourseStore.getState().celebrated
    )
      return;
    markReadyNoticeShown();
    toast('success', 'Структура курса собрана — можно проверить и завершить.');
  }, [percent, readyNoticeShown, markReadyNoticeShown, toast]);

  return null;
}
