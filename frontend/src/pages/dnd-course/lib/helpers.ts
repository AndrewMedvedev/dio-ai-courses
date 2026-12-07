import { asArray, asRecords } from '@/shared/api';
import { toText } from '@/shared/lib/text';
import { MAX_CONTENT_BLOCKS } from '@/features/edit-lesson-content';
import type { RawApiRecord } from '@/shared/api';
import type {
  DndCourse,
  DndLesson,
  DndMaterial,
  DndModule,
} from '../model/types';

export { MAX_CONTENT_BLOCKS };

export const isFreeMaterial = (
  material: Pick<DndMaterial, 'lessonId' | 'attachToLessonId'>,
) => !material.lessonId && !material.attachToLessonId;

export const nodeId = {
  course: () => 'course',
  material: (id: string) => `material:${id}`,
  lesson: (id: string) => `lesson:${id}`,
  module: (id: string) => `module:${id}`,
};

export function parseNodeId(id: string | null | undefined): {
  type: string | null;
  entityId: string | null;
} {
  if (!id) return { type: null, entityId: null };
  if (id === 'course') return { type: 'course', entityId: 'course' };
  const index = id.indexOf(':');
  if (index < 0) return { type: null, entityId: null };
  return { type: id.slice(0, index), entityId: id.slice(index + 1) };
}

export function createLocalId(prefix: string): string {
  const random =
    typeof crypto !== 'undefined' && crypto.randomUUID
      ? crypto.randomUUID()
      : `${Date.now()}-${Math.random().toString(16).slice(2)}`;
  return `${prefix}-${random}`;
}

export function parseObjectives(value: unknown): string[] {
  return toText(value || '')
    .split('\n')
    .map((item) => item.trim())
    .filter(Boolean);
}

export function objectivesToText(value: unknown): string {
  return Array.isArray(value) ? value.join('\n') : toText(value || '');
}

export function parseTags(value: unknown): string[] {
  return toText(value || '')
    .split(',')
    .map((tag) => tag.trim())
    .filter(Boolean);
}

export function tagsToText(tags: unknown): string {
  return Array.isArray(tags) ? tags.join(', ') : toText(tags || '');
}

export function materialToContentBlock(
  material: Pick<DndMaterial, 'markdown'> | null | undefined,
) {
  return {
    content_type: 'text',
    ai_generated: false,
    md_content: material?.markdown || '',
  };
}

export function materialsToContentBlocks(
  materials: Pick<DndMaterial, 'markdown'>[],
) {
  return materials
    .map(materialToContentBlock)
    .filter((block) => block.md_content.trim());
}

export function getLessonBlocks(
  lesson:
    | { contentBlocks?: RawApiRecord[]; content_blocks?: RawApiRecord[] }
    | null
    | undefined,
): RawApiRecord[] {
  return lesson?.contentBlocks || lesson?.content_blocks || [];
}

export function getFileKind(fileName: string = ''): string {
  const match = /\.([a-z0-9]+)$/i.exec(fileName);
  return match ? match[1].toUpperCase() : 'Файл';
}

export function formatBytes(bytes: number | null | undefined): string {
  if (typeof bytes !== 'number' || !Number.isFinite(bytes) || bytes <= 0)
    return '';
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} КБ`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} МБ`;
}

export function markdownExcerpt(markdown: unknown, limit = 150): string {
  const text = toText(markdown || '')
    .replace(/```[\s\S]*?```/g, ' ')
    .replace(/!\[[^\]]*]\([^)]*\)/g, ' ')
    .replace(/\[([^\]]*)]\([^)]*\)/g, '$1')
    .replace(/[#>*_`|~-]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
  return text.length > limit ? `${text.slice(0, limit).trimEnd()}…` : text;
}

export type WordForms = readonly [string, string, string];

export function pluralize(count: number, [one, few, many]: WordForms): string {
  const mod10 = count % 10;
  const mod100 = count % 100;
  if (mod10 === 1 && mod100 !== 11) return one;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return few;
  return many;
}

export function countLabel(count: number, forms: WordForms): string {
  return `${count} ${pluralize(count, forms)}`;
}

export const WORDS: Record<
  'module' | 'lesson' | 'material' | 'block' | 'item',
  WordForms
> = {
  module: ['модуль', 'модуля', 'модулей'],
  lesson: ['урок', 'урока', 'уроков'],
  material: ['материал', 'материала', 'материалов'],
  block: ['блок', 'блока', 'блоков'],
  item: ['элемент', 'элемента', 'элементов'],
};

interface ApiErrorLike {
  validationErrors?: Record<string, string>;
  payload?: { error?: { details?: unknown }; details?: unknown };
  userMessage?: string;
  message?: string;
}

export function getApiErrorMessage(
  rawError: unknown,
  fallback: string,
): string {
  const error = rawError as ApiErrorLike | null | undefined;
  const validationMessage = error?.validationErrors
    ? Object.entries(error.validationErrors)
        .map(([field, message]) => `${field}: ${message}`)
        .join('; ')
    : '';
  const backendDetails =
    error?.payload?.error?.details || error?.payload?.details;
  const detailsMessage = backendDetails
    ? typeof backendDetails === 'string'
      ? backendDetails
      : JSON.stringify(backendDetails)
    : '';

  return (
    validationMessage ||
    error?.userMessage ||
    error?.message ||
    detailsMessage ||
    fallback
  );
}

type Loose = Record<string, unknown>; // поля урока/модуля приходят в разных регистрах

export function normalizeLesson(
  lesson: Loose | null | undefined,
  fallback: Loose = {},
): DndLesson {
  const contentBlocks =
    lesson?.contentBlocks ||
    lesson?.content_blocks ||
    fallback.contentBlocks ||
    [];
  const learningObjectives =
    lesson?.learningObjectives ||
    lesson?.learning_objectives ||
    fallback.learningObjectives ||
    [];
  const estimated =
    lesson?.estimatedTimeMinutes ??
    lesson?.estimated_time_minutes ??
    fallback.estimatedTimeMinutes ??
    null;
  return {
    id: toText(lesson?.id || fallback.id),
    title: toText(lesson?.title || fallback.title || 'Урок без названия'),
    description: toText(
      lesson?.description || lesson?.summary || fallback.description || '',
    ),
    order: Number(
      Number.isFinite(lesson?.order)
        ? lesson?.order
        : Number.isFinite(fallback.order)
          ? fallback.order
          : 1,
    ),
    learningObjectives: asArray(learningObjectives).map(toText),
    estimatedTimeMinutes:
      Number.isFinite(Number(estimated)) && estimated !== null
        ? Number(estimated)
        : null,
    contentBlocks: asRecords(contentBlocks),
    materialIds: asArray(lesson?.materialIds || fallback.materialIds).map(
      toText,
    ),
    moduleId: toText(lesson?.moduleId ?? fallback.moduleId ?? null) || null,
    isLocal: Boolean(lesson?.isLocal ?? fallback.isLocal),
  };
}

export function normalizeModule(
  module: Loose | null | undefined,
  fallback: Loose = {},
): DndModule {
  const learningObjectives =
    module?.learningObjectives ||
    module?.learning_objectives ||
    fallback.learningObjectives ||
    [];
  return {
    id: toText(module?.id || fallback.id),
    title: toText(module?.title || fallback.title || 'Модуль без названия'),
    description: toText(module?.description || fallback.description || ''),
    order: Number(
      Number.isFinite(module?.order)
        ? module?.order
        : Number.isFinite(fallback.order)
          ? fallback.order
          : 1,
    ),
    learningObjectives: asArray(learningObjectives).map(toText),
    lessonIds: asArray(module?.lessonIds || fallback.lessonIds).map(toText),
  };
}

export function normalizeCourse(
  course: Loose | null | undefined,
  fallback: Loose = {},
): DndCourse | null {
  if (!course?.id && !fallback.id) return null;
  return {
    id: toText(course?.id || fallback.id),
    title: toText(course?.title || fallback.title || ''),
    description: toText(course?.description || fallback.description || ''),
    difficulty: toText(
      ['beginner', 'intermediate', 'advanced', 'expert'].find(
        (value) => value === course?.difficulty,
      ) ||
        fallback.difficulty ||
        'beginner',
    ),
    tags: asArray(course?.tags || fallback.tags).map(toText),
  };
}

/** Урок «заполнен», если у него есть контент и описание отличается от автоматического. */
export function getLessonFill(lesson: DndLesson | null | undefined): number {
  const checks = [
    getLessonBlocks(lesson).length > 0,
    Boolean(lesson?.description) &&
      !/^Материалы урока \d+$/.test(lesson?.description ?? ''),
    (lesson?.learningObjectives || []).length > 0,
    typeof lesson?.estimatedTimeMinutes === 'number' &&
      Number.isFinite(lesson.estimatedTimeMinutes) &&
      lesson.estimatedTimeMinutes > 0,
  ];
  return Math.round((checks.filter(Boolean).length / checks.length) * 100);
}

export function getModuleFill(module: DndModule | null | undefined): number {
  const checks = [
    Boolean(module?.title),
    Boolean(module?.description),
    (module?.learningObjectives || []).length > 0,
    (module?.lessonIds || []).length > 0,
  ];
  return Math.round((checks.filter(Boolean).length / checks.length) * 100);
}
