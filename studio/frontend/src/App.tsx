import {
  Bot,
  ArrowLeftRight,
  ChartNoAxesCombined,
  Building2,
  BookOpen,
  Box,
  ClipboardCheck,
  History,
  MessageSquare,
  GitBranch,
  KeyRound,
  LibraryBig,
  LayoutDashboard,
  Play,
  ShieldCheck,
  Users,
} from 'lucide-react';
import { lazy, Suspense, useEffect, useState } from 'react';
import { Link, NavLink, Navigate, Route, Routes, useLocation } from 'react-router';
import { useWorkspace } from './api/queries';
import { DraftsContext } from './drafts';
import { Agents } from './pages/Agents';
import { AgentEditorPage } from './pages/AgentEditor';
import { CreateAgentPage } from './pages/CreateAgent';
import { Overview } from './pages/Overview';
import { KnowledgePage } from './pages/Knowledge';
import { EvaluationsPage } from './pages/Evaluations';
import { Loading } from './components/ui';
import { ProvidersPage } from './pages/Providers';
import { ReadinessPage } from './pages/Readiness';
import { WorkflowsPage } from './pages/Workflows';

const groups = [
  {
    label: 'Workspace',
    links: [
      { to: '/', label: 'Overview', icon: LayoutDashboard },
      { to: '/agents', label: 'Agents', icon: Bot },
      { to: '/skills', label: 'Skills', icon: LibraryBig },
      { to: '/organizations', label: 'Organizations', icon: Building2 },
      { to: '/providers', label: 'Providers', icon: KeyRound },
      { to: '/bundles', label: 'Import & export', icon: ArrowLeftRight },
    ],
  },
  {
    label: 'Interact',
    links: [
      { to: '/conversations', label: 'Conversations', icon: MessageSquare },
      { to: '/collaboration', label: 'Collaboration', icon: Users },
      { to: '/playground', label: 'Playground', icon: Play },
      { to: '/knowledge', label: 'Knowledge', icon: BookOpen },
    ],
  },
  {
    label: 'Analyze',
    links: [
      { to: '/workflows', label: 'Workflows', icon: GitBranch },
      { to: '/evaluations', label: 'Evaluations', icon: ClipboardCheck },
      { to: '/history', label: 'History', icon: History },
      { to: '/analytics', label: 'Analytics', icon: ChartNoAxesCombined },
    ],
  },
  { label: 'System', links: [{ to: '/readiness', label: 'Readiness', icon: ShieldCheck }] },
];

function pageTitle(path: string) {
  const link = groups
    .flatMap((group) => group.links)
    .find(({ to }) => path === to || (to !== '/' && path.startsWith(`${to}/`)));
  return link ? `${link.label} · Agent Studio` : 'Agent Studio';
}

const ConversationsPage = lazy(() =>
  import('./pages/Conversations').then((module) => ({ default: module.ConversationsPage })),
);
const PlaygroundPage = lazy(() =>
  import('./pages/Playground').then((module) => ({ default: module.PlaygroundPage })),
);
const HistoryPage = lazy(() =>
  import('./pages/History').then((module) => ({ default: module.HistoryPage })),
);
const AnalyticsPage = lazy(() =>
  import('./pages/Analytics').then((module) => ({ default: module.AnalyticsPage })),
);
const WorkspaceBundlesPage = lazy(() =>
  import('./pages/WorkspaceBundles').then((module) => ({ default: module.WorkspaceBundlesPage })),
);
const CollaborationPage = lazy(() =>
  import('./pages/Collaboration').then((module) => ({ default: module.CollaborationPage })),
);
const OrganizationsPage = lazy(() =>
  import('./pages/Organizations').then((module) => ({ default: module.OrganizationsPage })),
);
const SkillsPage = lazy(() =>
  import('./pages/Skills').then((module) => ({ default: module.SkillsPage })),
);

export function App() {
  const location = useLocation();
  const query = useWorkspace();
  const [drafts] = useState(() => new Map<string, string>());
  useEffect(() => {
    document.title = pageTitle(location.pathname);
  }, [location.pathname]);
  return (
    <DraftsContext value={drafts}>
      <div className="app-shell">
        <button
          type="button"
          className="skip-link"
          onClick={() => {
            document.getElementById('main-content')?.focus();
          }}
        >
          Skip to content
        </button>
        <aside className="sidebar">
          <Link to="/" className="brand" aria-label="Agent Studio home">
            <Box size={20} strokeWidth={1.75} aria-hidden="true" />
            <strong>Agent Studio</strong>
          </Link>
          <nav aria-label="Main navigation">
            {groups.map((group) => (
              <section className="sidebar-group" key={group.label} aria-label={group.label}>
                <div className="sidebar-section-label">{group.label}</div>
                {group.links.map(({ to, label, icon: Icon }) => (
                  <NavLink
                    to={to}
                    end={to === '/'}
                    key={to}
                    aria-label={label}
                    className={({ isActive }) => `nav-link${isActive ? ' active' : ''}`}
                  >
                    <Icon size={16} strokeWidth={1.5} aria-hidden="true" />
                    <span>{label}</span>
                  </NavLink>
                ))}
              </section>
            ))}
          </nav>
          <div className="sidebar-bottom" role="status">
            <span
              className={`status-dot ${query.isSuccess ? 'online' : query.isError ? 'offline' : 'pending'}`}
            />
            <span className="sidebar-status">
              {query.isSuccess
                ? 'Connected locally'
                : query.isError
                  ? 'Backend unavailable'
                  : 'Connecting…'}
            </span>
            <code>v0.8</code>
          </div>
        </aside>
        <div className="main-shell">
          <main id="main-content" tabIndex={-1} className="content">
            <Routes>
              <Route path="/" element={<Overview />} />
              <Route path="/agents" element={<Agents />} />
              <Route path="/agents/new" element={<CreateAgentPage />} />
              <Route
                path="/skills"
                element={
                  <Suspense fallback={<Loading />}>
                    <SkillsPage />
                  </Suspense>
                }
              />
              <Route
                path="/agents/:name/edit"
                element={<AgentEditorPage key={location.pathname} />}
              />
              <Route path="/readiness" element={<ReadinessPage />} />
              <Route
                path="/analytics"
                element={
                  <Suspense fallback={<Loading />}>
                    <AnalyticsPage />
                  </Suspense>
                }
              />
              <Route path="/providers" element={<ProvidersPage />} />
              <Route
                path="/bundles"
                element={
                  <Suspense fallback={<Loading />}>
                    <WorkspaceBundlesPage />
                  </Suspense>
                }
              />
              <Route
                path="/organizations"
                element={
                  <Suspense fallback={<Loading />}>
                    <OrganizationsPage />
                  </Suspense>
                }
              />
              <Route
                path="/playground"
                element={
                  <Suspense fallback={<Loading />}>
                    <PlaygroundPage />
                  </Suspense>
                }
              />
              <Route path="/knowledge" element={<KnowledgePage />} />
              <Route
                path="/collaboration"
                element={
                  <Suspense fallback={<Loading />}>
                    <CollaborationPage />
                  </Suspense>
                }
              />
              <Route path="/workflows" element={<WorkflowsPage />} />
              <Route path="/evaluations" element={<EvaluationsPage />} />
              <Route
                path="/history"
                element={
                  <Suspense fallback={<Loading />}>
                    <HistoryPage />
                  </Suspense>
                }
              />
              <Route
                path="/conversations"
                element={
                  <Suspense fallback={<Loading />}>
                    <ConversationsPage />
                  </Suspense>
                }
              />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </main>
        </div>
      </div>
    </DraftsContext>
  );
}
