export interface FeedbackResponse {
  id: string;
  createdAt: string;
  updatedAt: string;
  userId: string;
  email: string;
  rating: number;
  comment: string;
}

export interface FeedbackPage {
  items: FeedbackResponse[];
  total: number;
  page?: number;
  size?: number;
  totalPages?: number;
  has_next?: boolean;
  hasNext?: boolean;
}

export interface FeedbackFilters {
  page: number;
  size?: number;
  rating?: number;
  createdAfter?: string;
  createdBefore?: string;
  sort?: 'created_at:desc' | 'created_at:asc';
}
