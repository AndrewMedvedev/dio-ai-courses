export type NotificationType =
  'course_invited' | 'organization_invited' | 'invited_in_system';

export interface UserNotification {
  id: string;
  email: string;
  user_id: string | null;
  title: string;
  message: string;
  type: NotificationType;
  read: boolean;
  created_at: string;
  data: Record<string, unknown>;
}
