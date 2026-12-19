const YES_NO = { true: 'Да', false: 'Нет' } as const;

export const COURSE_SETTINGS_FIELDS = {
  visibility: [
    'Видимость',
    { public: 'Публичный', unlisted: 'По ссылке', private: 'Приватный' },
  ],
  navigationPolicy: [
    'Навигация',
    {
      free: 'Свободная',
      sequential: 'По порядку',
      require_completion: 'После завершения предыдущего урока',
    },
  ],
  completionPolicy: [
    'Условие завершения',
    {
      all_lessons: 'Все уроки',
      all_assignments: 'Все задания',
      all_required: 'Уроки и обязательные задания',
    },
  ],
  mentorEnabled: ['Включить ментора', YES_NO],
  creationPolicy: [
    'Кто создаёт задания',
    {
      teacher_only: 'Преподаватель',
      ai_only: 'ИИ',
      hybrid: 'Преподаватель и ИИ',
    },
  ],
  evaluationPolicy: [
    'Кто проверяет задания',
    {
      teacher_only: 'Преподаватель',
      ai_only: 'ИИ',
      hybrid: 'ИИ, затем преподаватель',
    },
  ],
  autoGenerateMissing: ['Генерировать недостающие задания', YES_NO],
  practiceEnabled: ['Включить практику', YES_NO],
  testsEnabled: ['Включить тесты', YES_NO],
} as const;

export type CourseSetting = keyof typeof COURSE_SETTINGS_FIELDS;
export type CourseSettingsDraft = Partial<Record<CourseSetting, string>>;

export function toCourseSettings(draft: CourseSettingsDraft) {
  const fields = Object.keys(COURSE_SETTINGS_FIELDS) as CourseSetting[];
  if (
    !fields.every((name) =>
      Object.hasOwn(COURSE_SETTINGS_FIELDS[name][1], draft[name] ?? ''),
    )
  ) {
    return null;
  }

  const value = (name: CourseSetting) => draft[name] ?? '';
  return {
    courseSettings: {
      visibility: value('visibility'),
      navigationPolicy: value('navigationPolicy'),
      completionPolicy: value('completionPolicy'),
      mentorEnabled: value('mentorEnabled') === 'true',
    },
    assignmentSettings: {
      creationPolicy: value('creationPolicy'),
      evaluationPolicy: value('evaluationPolicy'),
      autoGenerateMissing: value('autoGenerateMissing') === 'true',
      practiceEnabled: value('practiceEnabled') === 'true',
      testsEnabled: value('testsEnabled') === 'true',
    },
  };
}

export type CourseSettingsInput = NonNullable<
  ReturnType<typeof toCourseSettings>
>;
