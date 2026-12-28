// Загрузка документов: материалы для генерации курса и импорт в урок.
import { ApiError, createApiError } from './api-error';
import { apiFetch, requestJson } from './backend';

export const DOCUMENT_MAX_SIZE_BYTES = 30 * 1024 * 1024;
export const DOCUMENT_ALLOWED_EXTENSION =
  /\.(pdf|docx|pptx|xlsx|md|html|txt|json)$/i;
export const DOCUMENT_ALLOWED_EXTENSIONS_LABEL =
  '.pdf, .docx, .pptx, .xlsx, .md, .html, .txt и .json';

function validateDocumentFile(
  file: File | null | undefined,
): asserts file is File {
  if (!file) {
    throw new ApiError('Выберите файл для загрузки.', { status: 400 });
  }
  if (!DOCUMENT_ALLOWED_EXTENSION.test(file.name || '')) {
    throw new ApiError(
      `Поддерживаются файлы ${DOCUMENT_ALLOWED_EXTENSIONS_LABEL}.`,
      { status: 400 },
    );
  }
  if (file.size > DOCUMENT_MAX_SIZE_BYTES) {
    throw new ApiError('Размер файла не должен превышать 30 МБ.', {
      status: 413,
    });
  }
}

async function sendDocument<T = unknown>(
  path: string,
  file: File | null | undefined,
): Promise<T> {
  validateDocumentFile(file);
  const formData = new FormData();
  formData.append('file', file);

  const response = await apiFetch(path, {
    method: 'POST',
    body: formData,
  });

  if (!response.ok) {
    throw await createApiError(response, 'Ошибка загрузки документа');
  }

  const contentType = response.headers.get('content-type') || '';
  return (
    contentType.includes('application/json') ? response.json() : response.text()
  ) as Promise<T>;
}

export async function uploadDocument(
  file: File | null | undefined,
): Promise<unknown> {
  return sendDocument('/documents/to/markdown', file);
}

/** Документ → markdown (для вставки в урок). */
export async function convertDocumentToMarkdown(
  file: File | null | undefined,
): Promise<unknown> {
  return sendDocument('/documents/to/markdown', file);
}

/** Загружает документ как материал для генерации курса. */
export type DocumentPurpose =
  | 'general'
  | 'theory'
  | 'practice'
  | 'requirements'
  | 'curriculum'
  | 'assessment'
  | 'reference';

export interface LibraryItem {
  documentId: string;
  title: string | null;
  purpose: DocumentPurpose;
  priority: number;
  isRequired: boolean;
}

interface LibraryItemDto {
  document_id: string;
  title: string | null;
  purpose: DocumentPurpose;
  priority: number;
  is_required: boolean;
}

export interface UploadDocumentResponse {
  message: string;
  document_id: string;
  warning: string;
}

export interface DocumentsLibraryParams {
  offset?: number;
  limit?: number;
  signal?: AbortSignal;
}

export async function getDocumentsLibrary({
  offset = 0,
  limit = 50,
  signal,
}: DocumentsLibraryParams = {}): Promise<LibraryItem[]> {
  const query = new URLSearchParams({
    offset: String(offset),
    limit: String(limit),
  });
  const items = await requestJson<LibraryItemDto[]>(`/documents/?${query}`, {
    signal,
  });
  return items.map(
    ({ document_id, title, purpose, priority, is_required }) => ({
      documentId: document_id,
      title,
      purpose,
      priority,
      isRequired: is_required,
    }),
  );
}

export async function saveDocument(
  file: File | null | undefined,
): Promise<UploadDocumentResponse> {
  return sendDocument<UploadDocumentResponse>('/documents/upload', file);
}
