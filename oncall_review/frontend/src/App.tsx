// Rotas do módulo sob `/review/`.
import { createBrowserRouter, RouterProvider, type RouteObject } from "react-router-dom";
import { Layout } from "./components/Layout";
import { HomePage } from "./pages/HomePage";
import { ReviewPage } from "./pages/ReviewPage";
import { strings } from "./strings";

/** Rotas exportadas também para os testes montarem um router em memória. */
export const routes: RouteObject[] = [
  {
    element: <Layout />,
    children: [
      { path: "/", element: <HomePage /> },
      { path: "/sessions/:sessionId", element: <ReviewPage /> },
      { path: "*", element: <p className="p-8 font-code text-sm text-muted">{strings.notFound}</p> },
    ],
  },
];

/** Raiz da aplicação. */
export function App() {
  return <RouterProvider router={createBrowserRouter(routes, { basename: import.meta.env.BASE_URL })} />;
}
