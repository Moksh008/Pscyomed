import React from 'react';
import { Route, Routes } from 'react-router-dom';
import { RequireAuth } from './lib/auth';
import { Layout } from './components/Layout';
import LoginPage from './pages/LoginPage';
import RegisterPage from './pages/RegisterPage';
import DashboardPage from './pages/DashboardPage';
import ProjectsPage from './pages/ProjectsPage';
import ProjectDetailPage from './pages/ProjectDetailPage';
import WorkspacePage from './pages/WorkspacePage';
import PsychometricsPage from './pages/PsychometricsPage';
import EvidencePage from './pages/EvidencePage';
import QuickTranslatorPage from './pages/QuickTranslatorPage';
import ExperimentsPage from './pages/ExperimentsPage';
import NotFoundPage from './pages/NotFoundPage';
import AdminUsersPage from './pages/AdminUsersPage';

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route element={<RequireAuth />}>
        <Route element={<Layout />}>
          <Route index element={<DashboardPage />} />
          <Route path="projects" element={<ProjectsPage />} />
          <Route path="projects/:id" element={<ProjectDetailPage />} />
          <Route path="projects/:id/workspace" element={<WorkspacePage />} />
          <Route path="projects/:id/psychometrics" element={<PsychometricsPage />} />
          <Route path="evidence" element={<EvidencePage />} />
          <Route path="custom-translator" element={<QuickTranslatorPage />} />
          <Route path="experiments" element={<ExperimentsPage />} />
          <Route path="admin/users" element={<AdminUsersPage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Route>
    </Routes>
  );
}
