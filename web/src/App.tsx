import { lazy } from 'react';
import { createBrowserRouter, RouterProvider } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { Layout } from './components/Layout';

const ControlTower = lazy(() => import('./screens/ControlTower'));
const Investigation = lazy(() => import('./screens/Investigation'));
const Report = lazy(() => import('./screens/Report'));
const Replay = lazy(() => import('./screens/Replay'));
const Safety = lazy(() => import('./screens/Safety'));
const Chaos = lazy(() => import('./screens/Chaos'));
const Scoreboard = lazy(() => import('./screens/Scoreboard'));
const Level2 = lazy(() => import('./screens/Level2'));

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } },
});

const router = createBrowserRouter([
  {
    path: '/',
    element: <Layout />,
    children: [
      { index: true, element: <ControlTower /> },
      { path: 'investigate/:incidentId?', element: <Investigation /> },
      { path: 'report/:incidentId?', element: <Report /> },
      { path: 'replay/:incidentId?', element: <Replay /> },
      { path: 'safety', element: <Safety /> },
      { path: 'chaos', element: <Chaos /> },
      { path: 'scoreboard', element: <Scoreboard /> },
      { path: 'level2/:incidentId?', element: <Level2 /> },
      { path: '*', element: <ControlTower /> },
    ],
  },
], { future: { v7_relativeSplatPath: true, v7_fetcherPersist: true, v7_normalizeFormMethod: true, v7_partialHydration: true, v7_skipActionErrorRevalidation: true } });

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} future={{ v7_startTransition: true }} />
    </QueryClientProvider>
  );
}

