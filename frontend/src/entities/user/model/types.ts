export interface User {
  id: string;
  email?: string;
  username?: string;
  full_name?: string;
  [key: string]: unknown;
}

export interface UserSearchPage {
  items: UserProfile[];
  page: number;
  size: number;
  total: number;
  total_pages: number;
  has_next: boolean;
  has_prev: boolean;
}

export interface UserSearchFilters {
  email?: string;
  username?: string;
  fullName?: string;
  page?: number;
  size?: number;
}

export interface UserProfile extends User {
  id: string;
  fullName: string;
  avatarUrl: string;
  email: string;
  username: string;
  isActive: boolean;
  createdAt: string;
  updatedAt: string;
}
