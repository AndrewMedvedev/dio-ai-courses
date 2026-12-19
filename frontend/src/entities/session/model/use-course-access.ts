import { useEffect, useState } from 'react';
import { normalizePermissionCode } from './permissions';
import { usePermissionStore } from './permission-store';
import { usePersistenceScope } from './persistence-scope';
import { requestJson } from '@/shared/api';
import { isUuid } from '@/shared/lib/uuid';

export function useCourseAccess(id?: string | null, revision = 0) {
  const scope = usePersistenceScope();
  const global = usePermissionStore((s) => s.permissions);
  const key =
    id && isUuid(id) ? [scope, id, revision, global.join(',')].join('|') : '';
  const [resolved, setResolved] = useState<{
    key: string;
    grants: string[];
    failed?: boolean;
  }>();
  useEffect(() => {
    if (!key || !id) return;
    const controller = new AbortController();
    void requestJson<unknown>(
      '/members/' + encodeURIComponent(id) + '/permissions',
      { signal: controller.signal, cache: 'no-store' },
    )
      .then((data) => {
        if (!Array.isArray(data))
          throw new Error('Некорректный ответ о правах курса');
        if (!controller.signal.aborted)
          setResolved({ key, grants: data.map(normalizePermissionCode) });
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted)
          setResolved({
            key,
            grants: [],
            failed: ![403, 404].includes(
              Number((error as { status?: number })?.status),
            ),
          });
      });
    return () => controller.abort();
  }, [id, key]);
  const result = resolved?.key === key ? resolved : null;
  const can = (code: string) =>
    global.includes(code) && (!key || !!result?.grants.includes(code));
  return {
    pending: !!key && !result,
    failed: result?.failed,
    canEdit: can('course:update'),
    canDelete: can('course:delete'),
    canInvite: can('course-invitations:invite'),
    canReview: can('assessment:review'),
    canReadReviews: can('assessment:read_review'),
  };
}
