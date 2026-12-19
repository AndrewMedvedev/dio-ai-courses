import { secondaryActionClass } from '@/shared/ui/form-controls';
import { useEffect, useState } from 'react';
import {
  getMyCourses,
  fetchMyCoursesPage,
  type LearningCourse,
} from '@/entities/course';
import { CourseCatalog } from '@/widgets/course-catalog';
import { useTrainingStore } from '@/features/create-course-chat';
import { useSessionStore } from '@/entities/session';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { getErrorMessage } from '@/shared/lib/errors';

interface MyCoursesPageProps {
  openCourse: (courseId: string) => void;
  openCreator: () => void;
  canCreateCourse: boolean;
  canReadCourse: boolean;
}

export function MyCoursesPage({
  openCourse,
  openCreator,
  canCreateCourse,
  canReadCourse,
}: MyCoursesPageProps) {
  const navigate = useNavigate();
  const owner = useSessionStore((state) => String(state.user?.id || ''));
  const trainingCourse = useTrainingStore((state) => state.courses[owner]);
  const [search, setSearch] = useSearchParams();
  const created = canCreateCourse && search.get('view') !== 'learning';
  const page = Math.max(1, Math.floor(Number(search.get('page')) || 1));
  const setPage = (value: number) =>
    setSearch((current) => {
      const next = new URLSearchParams(current);
      next.set('page', String(value));
      return next;
    });
  const [courses, setCourses] = useState<LearningCourse[]>([]);
  const [totalPages, setTotalPages] = useState(1);
  const [total, setTotal] = useState(0);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState('');
  const pageSize = 6;

  useEffect(() => {
    const controller = new AbortController();
    setIsLoading(true);
    setError('');
    const fetchPage = created ? fetchMyCoursesPage : getMyCourses;
    setCourses([]);
    setTotal(0);
    setTotalPages(1);
    void fetchPage({ page, size: pageSize }, { signal: controller.signal })
      .then((response) => {
        if (controller.signal.aborted) return;
        setCourses(response.items);
        setTotalPages(response.total_pages || 1);
        setTotal(response.total);
      })
      .catch((cause: unknown) => {
        if (controller.signal.aborted) return;
        setCourses([]);
        setError(
          getErrorMessage(cause, 'Не удалось загрузить ваши курсы.') ||
            'Не удалось загрузить ваши курсы.',
        );
      })
      .finally(() => {
        if (!controller.signal.aborted) setIsLoading(false);
      });
    return () => controller.abort();
  }, [page, created, owner]);

  return (
    <CourseCatalog
      title="Мои курсы"
      intro={
        created
          ? 'Программы, которые вы создали.'
          : 'Курсы, на которые вы записаны, и ваш прогресс.'
      }
      emptyMessage={
        created
          ? 'Вы пока не создали ни одного курса.'
          : 'Здесь появятся курсы, на которые вы запишетесь.'
      }
      sections={
        canCreateCourse && (
          <div
            role="group"
            aria-label="Разделы моих курсов"
            className="tw:mt-[20px] tw:flex tw:flex-wrap tw:gap-[10px]"
          >
            {(['created', 'learning'] as const).map((view) => (
              <button
                type="button"
                key={view}
                aria-pressed={created === (view === 'created')}
                className={
                  secondaryActionClass +
                  ' tw:aria-pressed:bg-(--cta)! tw:aria-pressed:text-(--text-solid)!'
                }
                onClick={() => setSearch({ view })}
              >
                {view === 'created' ? 'Созданные мной' : 'Прохожу'}
              </button>
            ))}
          </div>
        )
      }
      showCreateCta={false}
      coursesData={
        trainingCourse && page === 1 && (!canCreateCourse || created)
          ? [
              {
                id: 'training-example',
                title: trainingCourse.title,
                difficulty: 'beginner',
                tags: ['python', 'backend'],
                badge: 'Пробный курс',
              },
              ...courses,
            ]
          : courses
      }
      openCourse={(id) => {
        if (id === 'training-example')
          void navigate('/quick-start/training?training=creator&lesson=1');
        else openCourse(id);
      }}
      openCreator={openCreator}
      canCreateCourse={canCreateCourse}
      canReadCourse={canReadCourse}
      isLoading={isLoading}
      error={error}
      page={page}
      pageSize={pageSize}
      totalPages={totalPages}
      totalItems={total}
      onPageChange={setPage}
    />
  );
}
