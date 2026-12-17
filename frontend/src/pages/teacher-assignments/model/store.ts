import { create } from 'zustand';
import { createJSONStorage, persist } from 'zustand/middleware';
import { demoAssignments, demoAttempts } from './demo';
import { saveReview, validateAssignment } from './rules';
import type { Assignment, AssignmentSettings, Attempt, Review } from './types';

interface DemoState {
  assignments: Assignment[];
  versions: Record<string, Assignment>;
  attempts: Attempt[];
  settings: AssignmentSettings;
  draft: Assignment | null;
  setDraft: (draft: Assignment | null) => void;
  saveAssignment: (assignment: Assignment) => void;
  setStatus: (id: string, status: Assignment['status']) => void;
  review: (id: string, review: Review) => void;
  setSettings: (settings: AssignmentSettings) => void;
  reset: () => void;
}
const initial = () => ({
  assignments: structuredClone(demoAssignments),
  versions: Object.fromEntries(
    demoAssignments.map((a) => [`${a.id}:${a.version}`, structuredClone(a)]),
  ),
  attempts: structuredClone(demoAttempts),
  settings: { practice: true, tests: true, policy: 'hybrid' as const },
  draft: null,
});
export const useTeacherDemo = create<DemoState>()(
  persist(
    (set) => ({
      ...initial(),
      setDraft: (draft) => set({ draft }),
      saveAssignment: (assignment) => {
        const errors = validateAssignment(assignment);
        if (errors.length) throw new Error(errors.join(' '));
        set((state) => ({
          assignments: state.assignments.some((a) => a.id === assignment.id)
            ? state.assignments.map((a) =>
                a.id === assignment.id ? structuredClone(assignment) : a,
              )
            : [...state.assignments, structuredClone(assignment)],
          versions: {
            ...state.versions,
            [`${assignment.id}:${assignment.version}`]:
              structuredClone(assignment),
          },
          draft: null,
        }));
      },
      setStatus: (id, status) =>
        set((state) => ({
          assignments: state.assignments.map((a) =>
            a.id === id &&
            (status !== 'published' ||
              (a.courseVersion === 3 && !validateAssignment(a).length))
              ? { ...a, status }
              : a,
          ),
        })),
      review: (id, review) =>
        set((state) => ({
          attempts: state.attempts.map((a) =>
            a.id === id ? saveReview(a, review) : a,
          ),
        })),
      setSettings: (settings) => set({ settings }),
      reset: () => set(initial()),
    }),
    {
      name: 'teacher-assignment-demo-v1',
      version: 1,
      storage: createJSONStorage(() => sessionStorage),
      partialize: ({ assignments, versions, attempts, settings, draft }) => ({
        assignments,
        versions,
        attempts,
        settings,
        draft,
      }),
    },
  ),
);
