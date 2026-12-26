// Rotas do módulo, sob /realbug/.
import { createBrowserRouter, RouterProvider, type RouteObject } from "react-router-dom";
import { Page } from "./components/Page";
import { DebriefPage } from "./pages/DebriefPage";
import { HomePage } from "./pages/HomePage";
import { MissionPage } from "./pages/MissionPage";
import { strings } from "./strings";

/** Rotas, exportadas também para os testes montarem um router em memória. */
export const routes: RouteObject[] = [
  { path: "/", element: <HomePage /> },
  { path: "/missions/:id", element: <MissionPage /> },
  { path: "/missions/:id/debrief", element: <DebriefPage /> },
  {
    path: "*",
    element: (
      <Page back={{ to: "/", label: strings.allMissions }}>
        <p>{strings.notFound}</p>
      </Page>
    ),
  },
];

const router = createBrowserRouter(routes, { basename: import.meta.env.BASE_URL });

/** Raiz do app. */
export function App() {
  return <RouterProvider router={router} />;
}
