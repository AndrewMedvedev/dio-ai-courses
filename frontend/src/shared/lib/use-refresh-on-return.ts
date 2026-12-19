import { useEffect, useState } from 'react';

/** Обновление по возвращению пользователя, без фонового опроса. */
export function useRefreshOnReturn(enabled = true): number {
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    if (!enabled) return;
    // Снимок экрана и диалоги выбора файла забирают фокус, но не скрывают вкладку.
    let hiddenAt: number | null = null;
    const refresh = () => setRevision((current) => current + 1);
    const onVisibilityChange = () => {
      if (document.visibilityState === 'hidden') {
        hiddenAt = Date.now();
        return;
      }
      if (hiddenAt !== null && Date.now() - hiddenAt >= 5000) refresh();
      hiddenAt = null;
    };
    window.addEventListener('online', refresh);
    document.addEventListener('visibilitychange', onVisibilityChange);
    return () => {
      window.removeEventListener('online', refresh);
      document.removeEventListener('visibilitychange', onVisibilityChange);
    };
  }, [enabled]);
  return revision;
}
