import { lazy, StrictMode, Suspense } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import { App } from './App';
import './theme-bootstrap';
import './styles/tailwind.css';
import './styles/index.css';

const root = document.getElementById('root');
if (!root) throw new Error('Не найден контейнер #root');

const TeacherPreview =
  import.meta.env.DEV && window.location.pathname === '/teacher-preview'
    ? lazy(() =>
        import('@/pages/teacher-assignments').then((module) => ({
          default: module.TeacherAssignmentsPreview,
        })),
      )
    : null;

createRoot(root).render(
  <StrictMode>
    {TeacherPreview ? (
      <Suspense fallback={<p>Открываем учительский раздел…</p>}>
        <BrowserRouter>
          <TeacherPreview />
        </BrowserRouter>
      </Suspense>
    ) : (
      <App />
    )}
  </StrictMode>,
);
