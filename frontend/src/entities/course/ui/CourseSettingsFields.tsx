import { useId, type ReactNode } from 'react';
import { formLabel, formSelect } from '@/shared/ui/form-controls';
import {
  COURSE_SETTINGS_FIELDS,
  type CourseSetting,
  type CourseSettingsDraft,
} from '../model/course-settings';

export const settingsGrid =
  'tw:grid tw:min-w-0 tw:gap-[16px] tw:[&>*:last-child:nth-child(3)]:col-span-full tw:grid-cols-[repeat(auto-fit,minmax(min(100%,320px),1fr))]';

export function CourseSettingsFields({
  value,
  onChange,
  disabled,
  enrollment,
  locked = false,
  section = 'all',
  pool,
}: {
  value: CourseSettingsDraft;
  onChange: (value: CourseSettingsDraft) => void;
  disabled?: boolean;
  enrollment?: ReactNode;
  locked?: boolean;
  section?: 'all' | 'course' | 'version';
  pool?: ReactNode;
}) {
  const uid = useId();
  function choice(field: CourseSetting) {
    const [label, choices] = COURSE_SETTINGS_FIELDS[field];
    return (
      <label className={formLabel}>
        {label}
        <span className="tw:relative tw:block tw:min-w-0 tw:rounded-[12px] tw:focus-within:outline-2 tw:focus-within:outline-(--ink-accent)">
          <span
            aria-hidden="true"
            className={
              formSelect + ' tw:block tw:wrap-anywhere tw:whitespace-normal '
            }
          >
            {Object.entries(choices).find(
              ([key]) => key === value[field],
            )?.[1] ?? 'Выберите значение'}
          </span>
          <select
            disabled={locked && field !== 'visibility'}
            aria-label={label}
            className="tw:absolute tw:inset-0 tw:w-full tw:h-full tw:opacity-0 tw:cursor-pointer tw:bg-(--bg) tw:text-(--heading) tw:text-[16px]"
            required
            value={value[field] ?? ''}
            onChange={(event) =>
              onChange({ ...value, [field]: event.target.value })
            }
          >
            <option value="" disabled>
              Выберите значение
            </option>
            {Object.entries(choices).map(([key, text]) => (
              <option key={key} value={key}>
                {text}
              </option>
            ))}
          </select>
        </span>
      </label>
    );
  }
  function toggle(
    field:
      | 'mentorEnabled'
      | 'autoGenerateMissing'
      | 'practiceEnabled'
      | 'testsEnabled',
  ) {
    const [label, choices] = COURSE_SETTINGS_FIELDS[field];
    return (
      <div
        role="group"
        aria-labelledby={uid + field}
        className="tw:flex tw:flex-wrap tw:items-center tw:justify-between tw:gap-[10px] tw:rounded-[14px] tw:bg-(--surface) tw:p-[12px_16px]"
      >
        <span
          id={uid + field}
          className="tw:flex-[1_1_140px] tw:text-[15px] tw:font-semibold"
        >
          {label}
        </span>
        <div className="tw:flex tw:rounded-full tw:bg-(--panel-bg) tw:p-[3px]">
          {Object.entries(choices).map(([key, text]) => (
            <label key={key} className="tw:relative tw:cursor-pointer">
              <input
                className="tw:peer tw:sr-only"
                disabled={locked}
                type="radio"
                name={uid + field}
                value={key}
                checked={value[field] === key}
                required
                onChange={() => onChange({ ...value, [field]: key })}
              />
              <span className="tw:block tw:rounded-full tw:px-[14px] tw:py-[7px] tw:text-[14px] tw:font-bold tw:text-(--muted) tw:peer-checked:bg-(--cta) tw:peer-checked:text-(--text-solid) tw:peer-focus-visible:outline-2 tw:peer-focus-visible:outline-(--ink-accent) tw:hover:text-(--heading)">
                {text}
              </span>
            </label>
          ))}
        </div>
      </div>
    );
  }
  const group =
    'tw:grid tw:min-w-0 tw:gap-[14px] tw:border-0 tw:border-t tw:border-solid tw:border-(--line) tw:pt-[20px]';
  const heading = 'tw:m-0 tw:text-[18px] tw:font-bold tw:leading-[1.4]';
  return (
    <fieldset
      disabled={disabled}
      className="tw:m-0 tw:grid tw:min-w-0 tw:gap-[22px] tw:border-0 tw:p-0 tw:text-(--heading) tw:disabled:opacity-70"
    >
      <legend className="tw:sr-only">Настройки курса и заданий</legend>
      {section !== 'version' && (
        <section className="tw:grid tw:min-w-0 tw:gap-[14px]">
          <h3 className={heading}>Доступ к курсу</h3>
          <div className={settingsGrid}>
            {choice('visibility')}
            {enrollment}
          </div>
        </section>
      )}
      {section !== 'course' && (
        <section className={section === 'all' ? group : 'tw:grid tw:gap-4'}>
          <h3 className={heading}>Прохождение курса</h3>
          <div className={settingsGrid}>
            {choice('navigationPolicy')}
            {choice('completionPolicy')}
          </div>
          {toggle('mentorEnabled')}
        </section>
      )}
      {section === 'version' && (
        <section className={group}>
          <h3 className={heading}>Создание заданий</h3>
          <div className={settingsGrid}>
            {choice('creationPolicy')}
            {pool}
          </div>
          {toggle('autoGenerateMissing')}
        </section>
      )}
      {section === 'all' && (
        <section className={group}>
          <h3 className={heading}>Задания и проверка</h3>
          <div className={settingsGrid}>
            {choice('creationPolicy')}
            {choice('evaluationPolicy')}
          </div>
          <div className={settingsGrid}>
            {toggle('testsEnabled')}
            {toggle('practiceEnabled')}
            {toggle('autoGenerateMissing')}
            {pool}
          </div>
        </section>
      )}
    </fieldset>
  );
}
