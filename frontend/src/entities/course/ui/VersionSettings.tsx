import {
  formLabel,
  formControl,
  formSelect,
  primaryActionClass,
  secondaryActionClass,
} from '@/shared/ui/form-controls';
import { useEffect, useState } from 'react';
import { requestJson } from '@/shared/api';
import { toText } from '@/shared/lib/text';
import {
  latestVersion,
  getCourseVersion,
  createCourseDraft,
  saveSettings,
} from '../api/versions';
import {
  toCourseSettings,
  COURSE_SETTINGS_FIELDS,
  type CourseSettingsDraft,
  type CourseSetting,
} from '../model/course-settings';
import { CourseSettingsFields } from './CourseSettingsFields';

export function VersionSettings({
  courseId,
  selectedVersionId,
  section = 'all',
  onSettingsSaved,
  initiallyOpen = false,
}: {
  initiallyOpen?: boolean;
  courseId: string;
  selectedVersionId?: string;
  section?: 'all' | 'course' | 'version';
  onSettingsSaved?: (changes: Record<string, unknown>) => void;
}) {
  const [open, setOpen] = useState(section === 'version' || initiallyOpen);
  const [loaded, setLoaded] = useState<{
    id: string;
    editable: boolean;
    draft: CourseSettingsDraft;
    mode: string;
    pool: string;
  } | null>(null);
  const [draft, setDraft] = useState<CourseSettingsDraft>({});
  const [pool, setPool] = useState('');
  const [mode, setMode] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const path = '/courses/' + encodeURIComponent(courseId) + '/settings';
  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    const signal = controller.signal;
    async function load() {
      const version = selectedVersionId
        ? await getCourseVersion(selectedVersionId, { signal })
        : await latestVersion(courseId, { signal });
      if (selectedVersionId && version.courseId !== courseId)
        throw new Error('Неверный курс');
      const id = toText(version.id);
      const prefix = '/versions/' + encodeURIComponent(id);
      const [access, course, assignment] = await Promise.all(
        [path, prefix + '/settings', prefix + '/assignment-settings'].map(
          (route) => requestJson(route, { signal }),
        ),
      );
      if (signal.aborted) return;
      const all = { ...access, ...course, ...assignment };
      const values: CourseSettingsDraft = {};
      for (const key of Object.keys(COURSE_SETTINGS_FIELDS) as CourseSetting[])
        values[key] = toText(all[key]);
      setLoaded({
        id,
        editable: version.status === 'draft',
        draft: values,
        mode: toText(access.enrollmentMode),
        pool: toText(assignment.poolSize),
      });
      setPool(toText(assignment.poolSize));
      setMode(toText(access.enrollmentMode));
      setDraft(values);
    }
    setError('');
    setLoaded(null);
    setNotice('');
    void load().catch(() => {
      if (!signal.aborted)
        setError(
          'Не удалось загрузить параметры курса. Закройте настройки и откройте их ещё раз.',
        );
    });
    return () => controller.abort();
  }, [open, path, courseId, selectedVersionId]);
  async function save(copy = false) {
    if (!loaded || busy) return;
    setBusy(true);
    setError('');
    setNotice('');
    try {
      if (copy) {
        await createCourseDraft(courseId, loaded.id);
        setNotice(
          'Черновик создан. Откройте курс заново, чтобы работать с новой программой.',
        );
        setLoaded(null);
        return;
      }
      const current = selectedVersionId
        ? await getCourseVersion(loaded.id)
        : await latestVersion(courseId);
      if (
        current.id !== loaded.id ||
        loaded.editable !== (current.status === 'draft')
      )
        throw new Error('Версия курса изменилась. Откройте настройки заново.');
      const settings =
        loaded.editable && section !== 'course'
          ? toCourseSettings(draft)
          : null;
      if (loaded.editable && section !== 'course' && !settings)
        throw new Error('Заполните настройки программы.');
      const data: Record<string, unknown> = {};
      if (settings) {
        const { visibility, ...courseSettings } = settings.courseSettings;
        if (visibility !== loaded.draft.visibility)
          data.visibility = visibility;
        if (
          Object.entries(courseSettings).some(
            ([k, v]) => String(v) !== loaded.draft[k as CourseSetting],
          )
        )
          data.courseSettings = courseSettings;
        if (
          Object.entries(settings.assignmentSettings).some(
            ([k, v]) => String(v) !== loaded.draft[k as CourseSetting],
          )
        )
          data.assignmentSettings = settings.assignmentSettings;
      } else if (draft.visibility !== loaded.draft.visibility)
        data.visibility = draft.visibility;
      if (loaded.editable && pool !== loaded.pool) {
        if (
          !pool.trim() ||
          !Number.isSafeInteger(Number(pool)) ||
          Number(pool) < 0
        )
          throw new Error('Укажите целое число от нуля.');
        data.assignmentSettings = {
          ...(data.assignmentSettings ?? {}),
          poolSize: Number(pool),
        };
      }
      if (mode !== loaded.mode) data.enrollmentMode = mode;
      await saveSettings(courseId, loaded.id, data);
      onSettingsSaved?.(data);
      setLoaded({ ...loaded, draft, mode, pool });
      setNotice('Настройки сохранены.');
    } catch (e) {
      setError(
        e instanceof Error ? e.message : 'Не удалось сохранить настройки.',
      );
    } finally {
      setBusy(false);
    }
  }
  const enrollment = (
    <label className={formLabel}>
      Запись на курс{' '}
      <select
        className={formSelect}
        value={mode}
        disabled={busy}
        onChange={(e) => setMode(e.target.value)}
      >
        <option value="open">Открытая</option>
        <option value="invite_only">По приглашению</option>
      </select>
    </label>
  );
  return (
    <details
      open={section === 'version' || open}
      aria-label={section === 'version' ? 'Настройки версии' : undefined}
      className="tw:min-w-0 tw:rounded-[20px] tw:bg-(--panel-bg) tw:p-[clamp(16px,2vw,26px)] tw:text-[15px] tw:[font-family:inherit] tw:text-(--heading)"
      onToggle={(e) => {
        if (section !== 'version') setOpen(e.currentTarget.open);
      }}
    >
      {section === 'version' ? (
        <summary hidden aria-hidden="true" />
      ) : (
        <summary className="tw:cursor-pointer tw:text-[18px] tw:font-bold tw:leading-[1.4]">
          {section === 'course'
            ? 'Настройки курса'
            : 'Доступ, программа и задания'}
        </summary>
      )}
      {open && loaded && (
        <div
          className={
            section === 'version'
              ? 'tw:grid tw:min-w-0 tw:gap-[22px]'
              : 'tw:grid tw:min-w-0 tw:gap-[22px] tw:mt-[18px] tw:pt-[20px] tw:border-0 tw:border-t tw:border-solid tw:border-(--line)'
          }
        >
          {!loaded.editable && section !== 'course' && (
            <p>
              Доступ и запись действуют на весь курс. Чтобы изменить программу
              или правила заданий, откройте черновик в разделе «Версии».
            </p>
          )}
          <CourseSettingsFields
            section={section}
            enrollment={enrollment}
            value={draft}
            onChange={setDraft}
            disabled={busy}
            locked={!loaded.editable}
            pool={
              loaded.pool !== '' && (
                <label className={formLabel}>
                  Размер пула заданий
                  <input
                    className={formControl}
                    type="number"
                    min="0"
                    step="1"
                    disabled={busy || !loaded.editable}
                    value={pool}
                    onChange={(e) => setPool(e.target.value)}
                  />
                </label>
              )
            }
          />
          <div className="tw:flex tw:flex-wrap tw:gap-[12px]">
            <button
              type="button"
              className={primaryActionClass}
              disabled={busy || (section === 'version' && !loaded.editable)}
              onClick={() => void save()}
            >
              Сохранить настройки
            </button>
            {!loaded.editable && !selectedVersionId && (
              <button
                type="button"
                className={secondaryActionClass}
                disabled={busy}
                onClick={() => void save(true)}
              >
                Создать черновик с копиями заданий
              </button>
            )}
          </div>
        </div>
      )}
      {error && (
        <p className="tw:text-(--heading) tw:font-semibold" role="alert">
          {error}
        </p>
      )}
      {notice && <p role="status">{notice}</p>}
    </details>
  );
}
