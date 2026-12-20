import { requestJson } from '@/shared/api';
import type {
  FeedbackFilters,
  FeedbackPage,
  FeedbackResponse,
} from '../model/types';

export function fetchFeedbacks(filters: FeedbackFilters, signal: AbortSignal) {
  const query = new URLSearchParams();
  query.set('page', String(filters.page));
  query.set('size', String(filters.size ?? 20));
  if (filters.rating !== undefined) query.set('rating', String(filters.rating));
  if (filters.createdAfter) query.set('createdAfter', filters.createdAfter);
  if (filters.createdBefore) query.set('createdBefore', filters.createdBefore);
  query.set('sort', filters.sort ?? 'created_at:desc');
  return requestJson<FeedbackPage>(`/feedbacks?${query}`, { signal });
}

export function submitFeedback(
  rating: number,
  comment: string,
  signal?: AbortSignal,
) {
  return requestJson<FeedbackResponse>(
    '/feedbacks',
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ rating, comment }),
      signal,
    },
    { clearOnUnauthorized: false },
  );
}
