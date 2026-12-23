import {
  formLabel,
  formSelect,
  primaryActionClass,
  secondaryActionClass,
} from '@/shared/ui/form-controls';
import { useEffect, useState } from 'react';
import { requestJson } from '@/shared/api';
import { toText } from '@/shared/lib/text';
import {
  latestVersion,
  createCourseDraft,
  saveSettings,
} from '../api/versions';
import {
  toCourseSettings,
  COURSE_SETTINGS_FIELDS,
  type CourseSettingsDraft,
  type CourseSetting,
} from '../model/course-settings';
import { CourseSettingsFields, settingsGrid } from './CourseSettingsFields';

export function VersionSettings({
  courseId,
  onSettingsSaved,
  initiallyOpen = false,
}: {
  initiallyOpen?: boolean;
  courseId: string;
  onSettingsSaved?: (changes: Record<string, unknown>) => void;
}) {
  const [open, setOpen] = useState(initiallyOpen);
  const [loaded, setLoaded] = useState<{
    id: string;
    editable: boolean;
    draft: CourseSettingsDraft;
    mode: string;
  } | null>(null);
  const [draft, setDraft] = useState<CourseSettingsDraft>({});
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
      const version = await latestVersion(courseId, { signal });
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
      });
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
  }, [open, path, courseId]);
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
      const current = await latestVersion(courseId);
      if (
        current.id !== loaded.id ||
        loaded.editable !== (current.status === 'draft')
      )
        throw new Error('Версия курса изменилась. Откройте настройки заново.');
      const settings = loaded.editable ? toCourseSettings(draft) : null;
      if (loaded.editable && !settings)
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
      if (mode !== loaded.mode) data.enrollmentMode = mode;
      await saveSettings(courseId, loaded.id, data);
      onSettingsSaved?.(data);
      setLoaded({ ...loaded, draft, mode });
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
      open={open}
      className="tw:min-w-0 tw:rounded-[20px] tw:bg-(--panel-bg) tw:p-[clamp(16px,2vw,26px)] tw:text-(--heading)"
      onToggle={(e) => setOpen(e.currentTarget.open)}
    >
      <summary className="tw:cursor-pointer tw:text-[19px] tw:font-bold">
        Доступ, программа и задания
      </summary>
      {open && loaded && (
        <div className="tw:grid tw:min-w-0 tw:gap-[22px] tw:mt-[18px] tw:pt-[20px] tw:border-0 tw:border-t tw:border-solid tw:border-(--line)">
          {loaded.editable ? (
            <CourseSettingsFields
              enrollment={enrollment}
              value={draft}
              onChange={setDraft}
              disabled={busy}
            />
          ) : (
            <div className={settingsGrid}>
              <label className={formLabel}>
                Видимость{' '}
                <select
                  className={formSelect}
                  value={draft.visibility}
                  disabled={busy}
                  onChange={(e) =>
                    setDraft({ ...draft, visibility: e.target.value })
                  }
                >
                  {Object.entries(COURSE_SETTINGS_FIELDS.visibility[1]).map(
                    ([value, label]) => (
                      <option key={value} value={value}>
                        {label}
                      </option>
                    ),
                  )}
                </select>
              </label>
              {enrollment}
            </div>
          )}

          <div className="tw:flex tw:flex-wrap tw:gap-[12px]">
            <button
              type="button"
              className={primaryActionClass}
              disabled={busy}
              onClick={() => void save()}
            >
              Сохранить настройки
            </button>
            {!loaded.editable && (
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
