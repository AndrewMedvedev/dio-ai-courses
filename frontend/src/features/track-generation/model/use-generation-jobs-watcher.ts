import { useEffect, useRef } from 'react';
import { usePersistenceScope } from '@/entities/session';
import {
  forgetCourseCache,
  getCourseBasicInfo,
  getGenerationSession,
  getLessonBasicInfo,
  getModuleBasicInfo,
  type LearningBlock,
  type LearningLesson,
} from '@/entities/course';
import {
  useGenerationJobsStore,
  type GenerationJob,
} from '@/entities/generation-job';
import { isAgentMockEnabled } from '@/shared/lib/agent-mock';

type UpdateJob = (key: string, patch: Partial<GenerationJob>) => void;
type OnModule = (courseId: string, module: LearningBlock) => void;
type OnLesson = (
  courseId: string,
  moduleId: string,
  lesson: LearningLesson | { id?: string; title?: string; order?: number },
) => void;

export interface GenerationJobsWatcherOptions {
  enabled?: boolean;
  onModule?: OnModule;
  onLesson?: OnLesson;
  onDone?: (job: GenerationJob) => void;
}

interface OrderedItem {
  id?: string;
  order?: number;
  title?: string;
}

// В демо-режиме (?ai-mock=1) «генерация» идёт секунды, поэтому опрашиваем чаще.
const POLL_INTERVAL_MS = isAgentMockEnabled() ? 3000 : 8000;
// Модуль сохраняется до уроков, уроки дописываются по одному. Считаем модуль готовым,
// когда в нём есть уроки и их число не меняется заданное время.
const MODULE_STABLE_MS = isAgentMockEnabled() ? 12_000 : 90_000;
const JOB_TIMEOUT_MS = 45 * 60 * 1000;

function elapsedSince(iso: string | null | undefined): number {
  const time = Date.parse(iso || '');
  return Number.isFinite(time) ? Date.now() - time : 0;
}

function pickNewItem<T extends OrderedItem>(
  items: T[] | null | undefined,
  knownIds: string[] | null | undefined,
  order: number | undefined,
): T | null {
  const known = new Set(knownIds || []);
  const fresh = (items || []).filter((item) => item?.id && !known.has(item.id));
  if (!fresh.length) return null;
  return (
    fresh.find((item) => Number(item.order) === Number(order)) ||
    fresh[fresh.length - 1]
  );
}

async function checkModuleJob(
  job: GenerationJob,
  {
    updateJob,
    onModule,
    completed,
  }: { updateJob: UpdateJob; onModule?: OnModule; completed?: boolean },
): Promise<void> {
  let moduleId = job.resultId;
  if (!moduleId) {
    const course = await getCourseBasicInfo(job.courseId);
    const created = pickNewItem(course?.blocks, job.knownIds, job.order);
    if (!created) {
      if (elapsedSince(job.startedAt) > JOB_TIMEOUT_MS) {
        updateJob(job.key, {
          status: 'error',
          error:
            'Модуль так и не появился. Проверьте курс позже или запустите генерацию заново.',
        });
      }
      return;
    }
    moduleId = created.id;
  }

  const module = await getModuleBasicInfo(moduleId);
  const lessonsCount = (module?.lessons || []).length;
  const changed = lessonsCount !== job.lessonsCount || !job.resultId;
  forgetCourseCache(job.courseId, [moduleId]);
  onModule?.(job.courseId, module);

  const lastChangeAt = changed ? new Date().toISOString() : job.lastChangeAt;
  const isStable =
    lessonsCount > 0 && elapsedSince(lastChangeAt) >= MODULE_STABLE_MS;
  const isTimedOut = elapsedSince(job.startedAt) > JOB_TIMEOUT_MS;
  updateJob(job.key, {
    resultId: moduleId,
    resultTitle: module?.title || '',
    lessonsCount,
    lastChangeAt,
    status: completed || isStable || isTimedOut ? 'done' : 'running',
  });
}

async function checkLessonJob(
  job: GenerationJob,
  { updateJob, onLesson }: { updateJob: UpdateJob; onLesson?: OnLesson },
): Promise<void> {
  const moduleId = job.moduleId as string;
  const module = await getModuleBasicInfo(moduleId);
  const created = pickNewItem(module?.lessons, job.knownIds, job.order);
  if (!created) {
    if (elapsedSince(job.startedAt) > JOB_TIMEOUT_MS) {
      updateJob(job.key, {
        status: 'error',
        error:
          'Урок так и не появился. Проверьте модуль позже или запустите генерацию заново.',
      });
    }
    return;
  }
  const createdId = created.id;
  const lesson = await getLessonBasicInfo(createdId).catch(() => created);
  forgetCourseCache(job.courseId, [moduleId], [createdId]);
  onLesson?.(job.courseId, moduleId, lesson);
  updateJob(job.key, {
    resultId: createdId,
    resultTitle: lesson?.title || created.title || '',
    status: 'done',
  });
}

/**
 * Следит за запущенными генерациями модулей и уроков и передаёт созданные данные
 * в интерфейс через onModule / onLesson. Подключается один раз в приложении.
 */
export function useGenerationJobsWatcher({
  enabled = true,
  onModule,
  onLesson,
  onDone,
}: GenerationJobsWatcherOptions): void {
  const callbacksRef = useRef({ onModule, onLesson, onDone });
  callbacksRef.current = { onModule, onLesson, onDone };
  const scope = usePersistenceScope();
  const hasRunningJobs = useGenerationJobsStore((state) =>
    Object.values(state.jobs).some(
      (job) =>
        ['running', 'cancelling'].includes(job.status) &&
        job.key.startsWith(`${scope}:`),
    ),
  );

  useEffect(() => {
    if (!enabled || !hasRunningJobs) return undefined;
    let cancelled = false;
    let inFlight = false;

    const tick = async () => {
      if (inFlight || cancelled) return;
      inFlight = true;
      const store = useGenerationJobsStore.getState();
      const running = Object.values(store.jobs).filter(
        (job) =>
          ['running', 'cancelling'].includes(job.status) &&
          job.key.startsWith(`${scope}:`),
      );
      for (const job of running) {
        if (cancelled) break;
        const before = job.status;
        try {
          let completed = false;
          if (job.taskId && !isAgentMockEnabled()) {
            const session = await getGenerationSession(job.taskId, {
              cache: 'no-store',
            });
            if (cancelled) continue;
            const latestJob = useGenerationJobsStore.getState().jobs[job.key];
            if (
              !latestJob ||
              latestJob.taskId !== job.taskId ||
              latestJob.chatKey !== job.chatKey ||
              latestJob.startedAt !== job.startedAt ||
              session.generationKey !== job.taskId
            )
              continue;
            if (session.status === 'cancelled') {
              store.updateJob(job.key, { status: 'cancelled', error: '' });
              callbacksRef.current.onDone?.(
                useGenerationJobsStore.getState().jobs[job.key],
              );
              continue;
            }
            if (session.status === 'failed') {
              store.updateJob(job.key, {
                status: 'error',
                error:
                  'Генерация завершилась без результата. Повторите запуск.',
              });
              callbacksRef.current.onDone?.(
                useGenerationJobsStore.getState().jobs[job.key],
              );
              continue;
            }
            if (session.status === 'cancelling') {
              store.updateJob(job.key, { status: 'cancelling' });
              continue;
            }
            if (session.status === 'running' || session.status === 'pending') {
              if (latestJob.status === 'cancelling') continue;
              if (latestJob.status !== 'running') {
                store.updateJob(job.key, { status: 'running' });
              }
              if (elapsedSince(job.startedAt) > JOB_TIMEOUT_MS) {
                store.updateJob(job.key, {
                  status: 'error',
                  error:
                    'Генерация занимает слишком долго. Проверьте результат позже.',
                });
                callbacksRef.current.onDone?.(
                  useGenerationJobsStore.getState().jobs[job.key],
                );
              }
              continue;
            }
            completed = session.status === 'completed';
            if (!completed) {
              if (elapsedSince(job.startedAt) > JOB_TIMEOUT_MS)
                store.updateJob(job.key, {
                  status: 'error',
                  error:
                    'Генерация занимает слишком долго. Проверьте результат позже.',
                });
              continue;
            }
          }
          const isCurrentJob = () => {
            const current = useGenerationJobsStore.getState().jobs[job.key];
            return Boolean(
              !cancelled &&
              current &&
              current.taskId === job.taskId &&
              current.chatKey === job.chatKey &&
              current.startedAt === job.startedAt &&
              current.status !== 'cancelled',
            );
          };
          const updateCurrentJob: UpdateJob = (key, patch) => {
            if (key === job.key && isCurrentJob()) store.updateJob(key, patch);
          };
          if (job.kind === 'module') {
            await checkModuleJob(job, {
              updateJob: updateCurrentJob,
              onModule: (courseId, module) => {
                if (isCurrentJob())
                  callbacksRef.current.onModule?.(courseId, module);
              },
              completed,
            });
          } else if (job.kind === 'lesson') {
            await checkLessonJob(job, {
              updateJob: updateCurrentJob,
              onLesson: (courseId, moduleId, lesson) => {
                if (isCurrentJob())
                  callbacksRef.current.onLesson?.(courseId, moduleId, lesson);
              },
            });
          }
        } catch (error) {
          // Сетевые сбои не прерывают ожидание: проверим ещё раз на следующем шаге.
          const status = Number((error as { status?: unknown } | null)?.status);
          const latest = useGenerationJobsStore.getState().jobs[job.key];
          if (
            !cancelled &&
            (status === 403 || status === 404) &&
            latest?.taskId === job.taskId &&
            latest.chatKey === job.chatKey &&
            latest.startedAt === job.startedAt &&
            latest.status !== 'cancelled'
          ) {
            store.updateJob(job.key, {
              status: 'error',
              error:
                'Нет доступа к курсу или модулю, генерацию отследить нельзя.',
            });
          }
        }
        const after = useGenerationJobsStore.getState().jobs[job.key];
        if (
          (before === 'running' || before === 'cancelling') &&
          after &&
          after.taskId === job.taskId &&
          after.chatKey === job.chatKey &&
          after.startedAt === job.startedAt &&
          (after.status === 'done' ||
            after.status === 'error' ||
            after.status === 'cancelled')
        ) {
          callbacksRef.current.onDone?.(after);
        }
      }
      inFlight = false;
    };

    void tick();
    const timer = window.setInterval(() => {
      void tick();
    }, POLL_INTERVAL_MS);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [enabled, hasRunningJobs, scope]);
}
