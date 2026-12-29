export { useCourseProgram } from './model/use-course-program';
export { lessonPolicy, lessonLocks } from './model/lesson-policy';
export {
  cancelAndResolveGeneration,
  type CancellationResolution,
} from './api/cancel-generation';
export {
  getStudentProgram,
  getPublishedProgram,
  publicCourseCard,
} from './api/course-api';
export {
  createCourseDraft,
  getCourseVersion,
  listCourseVersions,
  getProgramSnapshot,
  type ProgramSnapshot,
  type CourseVersionResponse,
} from './api/versions';
export {
  archiveCourse,
  assignLessonToModule,
  assignModuleToCourse,
  createCourse,
  createLesson,
  createModule,
  deleteLesson,
  deleteModule,
  fetchCourseStatus,
  fetchCourses,
  fetchCoursesPage,
  fetchMyCoursesPage,
  getCourse,
  getGenerationSession,
  cancelGenerationSession,
  type GenerationStatus,
  type GenerationSessionResponse,
  getCourseBasicInfo,
  getLessonBasicInfo,
  getLessonTheory,
  getModuleBasicInfo,
  publishCourse,
  setCourseInviteOnly,
  updateCourse,
  updateLesson,
  updateLessonContentBlocks,
  updateModule,
} from './api/course-api';
export {
  SUPPORTED_CONTENT_TYPES,
  contentBlockToMarkdown,
  lessonMarkdownFromBlocks,
  normalizeContentBlock,
  normalizeContentType,
  normalizeTheoryContentBlocks,
  sanitizeContentBlock,
} from './lib/content-blocks';
export { buildCoursePayload, mapCourseFromApi } from './lib/mappers';
export {
  COURSE_LEVELS,
  courseLevelToDifficulty,
  difficultyToCourseLevel,
  formatCourseLevel,
} from './model/levels';
export type {
  ContentBlock,
  ContentType,
  CourseStatusResult,
  CoursesPage,
  AssignmentType,
  LearningBlock,
  LearningCourse,
  LearningLesson,
  LearningPractice,
  PageParams,
  QuizQuestion,
  RawApiRecord,
} from './model/types';
export {
  EMPTY_BLOCK,
  EMPTY_COURSE,
  EMPTY_LESSON,
  applyEntityFields,
  createEmptyCourseBlock,
  getSelectedBlock,
  getSelectedCourse,
  getSelectedLesson,
  getSelectedPractice,
  mergeCourse,
  mergeCoursePage,
  mergeLesson,
  mergeModule,
  moveItem,
  upsertLesson,
  upsertModule,
} from './lib/course-state';
export {
  getBlockProgress,
  getCourseProgress,
  getLessonSequence,
  getOverallProgress,
} from './lib/local-progress';
export { getRouteState, type RouteSelection } from './lib/route-state';
export type {
  BlockNode,
  CourseNode,
  LessonNode,
  PracticeNode,
} from './model/tree';
export {
  fetchCourseMembersPage,
  getCourseStudents,
  getMyCourses,
  signCourse,
  type CourseStudent,
  type CourseStudentsPage,
} from './api/members-api';
export { printLessonSummary } from './lib/print-lesson-summary';
export {
  normalizeQuizQuestions,
  type NormalizedQuizQuestion,
} from './lib/quiz';
export {
  enrollUserToCourse,
  forgetCourseCache,
  forgetLessonTheory,
  getCachedCourse,
  getCachedCourseBasicInfo,
  loadProgramModules,
  getCourseLearningStructure,
  getLessonById,
  getLessonContentBlocks,
  getModuleById,
  isUserEnrolled,
} from './model/course-cache';
export { useStudentStore } from './model/student-store';
export {
  formatModulesCount,
  useCoursesModulesCount,
} from './model/use-courses-modules-count';
export {
  LessonTheoryTitle,
  ContentBlocks,
  type ContentBlocksProps,
} from './ui/ContentBlocks';
export { ContentBlockSources } from './ui/ContentBlockSources';
export {
  hasSources,
  normalizeSources,
  type SourceItem,
} from './ui/content-block-sources';
export {
  CourseBasicInfo,
  type CourseBasicInfoData,
} from './ui/CourseBasicInfo';
export {
  CourseNavigationTree,
  type CourseNavigationTreeProps,
} from './ui/CourseNavigationTree';
export { CollapsedCourseContents } from './ui/CollapsedCourseContents';
export {
  LessonBasicInfo,
  type LessonBasicInfoData,
} from './ui/LessonBasicInfo';
export { LessonList, type LessonListProps } from './ui/LessonList';
export {
  ModuleBasicInfo,
  type ModuleBasicInfoData,
} from './ui/ModuleBasicInfo';
export { ModuleList, type ModuleListProps } from './ui/ModuleList';
export {
  COURSE_ROLES,
  COURSE_ROLE_LABEL,
  type CourseMemberRole,
} from './model/member-roles';

export { CourseSettingsFields } from './ui/CourseSettingsFields';
export {
  COURSE_SETTINGS_FIELDS,
  toCourseSettings,
  type CourseSettingsDraft,
  type CourseSettingsInput,
} from './model/course-settings';

export { VersionSettings } from './ui/VersionSettings';
