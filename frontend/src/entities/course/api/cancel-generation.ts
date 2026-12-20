import {
  cancelGenerationSession,
  getGenerationSession,
  type GenerationSessionResponse,
} from './course-api';
import { ApiError } from '@/shared/api';

export interface CancellationResolution {
  session: GenerationSessionResponse;
  requestError: Error | null;
}

export async function cancelAndResolveGeneration(
  taskId: string,
): Promise<CancellationResolution> {
  try {
    return {
      session: await cancelGenerationSession(taskId),
      requestError: null,
    };
  } catch (requestError) {
    try {
      return {
        session: await getGenerationSession(taskId, { cache: 'no-store' }),
        requestError:
          requestError instanceof ApiError && requestError.status === 403
            ? new Error('У вас нет доступа для отмены этой генерации.')
            : requestError instanceof Error
              ? requestError
              : new Error('Ошибка отмены.'),
      };
    } catch {
      if (requestError instanceof ApiError && requestError.status === 403) {
        throw new Error('У вас нет доступа для отмены этой генерации.');
      }
      throw new Error(
        'Не удалось подтвердить состояние генерации. Проверьте подключение и повторите отмену.',
      );
    }
  }
}
