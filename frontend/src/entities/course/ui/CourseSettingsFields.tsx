import {
  COURSE_SETTINGS_FIELDS,
  type CourseSetting,
  type CourseSettingsDraft,
} from '../model/course-settings';

export function CourseSettingsFields({
  value,
  onChange,
  disabled,
}: {
  value: CourseSettingsDraft;
  onChange: (value: CourseSettingsDraft) => void;
  disabled?: boolean;
}) {
  return (
    <fieldset
      disabled={disabled}
      className="tw:grid tw:min-w-0 tw:gap-[8px] tw:grid-cols-[repeat(auto-fit,minmax(150px,1fr))]"
    >
      <legend>Настройки курса и заданий</legend>
      {(Object.keys(COURSE_SETTINGS_FIELDS) as CourseSetting[]).map((field) => {
        const [label, choices] = COURSE_SETTINGS_FIELDS[field];
        return (
          <label key={field} className="tw:grid tw:gap-[4px] tw:text-[13px]">
            {label}
            <select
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
          </label>
        );
      })}
    </fieldset>
  );
}
