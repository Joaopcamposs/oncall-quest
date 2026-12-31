// Rotas do app, sob /quest/: / (cenários), /play (rodada), /summary (resumo) e /replay/:sessionId (gravação).
import { createBrowserRouter, RouterProvider, type RouteObject } from "react-router-dom";
import { Layout } from "./components/Layout";
import { HomePage } from "./pages/HomePage";
import { ReplayPage } from "./pages/ReplayPage";
import { RoundPage } from "./pages/RoundPage";
import { SummaryPage } from "./pages/SummaryPage";

/** Rotas, exportadas também para os testes montarem um router em memória. */
export const routes: RouteObject[] = [
  {
    element: <Layout />,
    children: [
      { path: "/", element: <HomePage /> },
      { path: "/play", element: <RoundPage /> },
      { path: "/summary", element: <SummaryPage /> },
      { path: "/replay/:sessionId", element: <ReplayPage /> },
      { path: "*", element: <p className="p-8">Página não encontrada.</p> },
    ],
  },
];

/** Raiz do app. */
export function App() {
  return <RouterProvider router={createBrowserRouter(routes, { basename: import.meta.env.BASE_URL })} />;
}
