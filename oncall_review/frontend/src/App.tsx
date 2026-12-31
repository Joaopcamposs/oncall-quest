// Rotas do módulo sob `/review/`, com carregamento sob demanda da sala de revisão.
import { lazy, Suspense } from "react";
import { createBrowserRouter, RouterProvider, type RouteObject } from "react-router-dom";
import { Layout } from "./components/Layout";
import { HomePage } from "./pages/HomePage";
import { strings } from "./strings";

const LazyReviewPage = lazy(() =>
  import("./pages/ReviewPage").then((mod) => ({ default: mod.ReviewPage })),
);

/** Rotas exportadas também para os testes montarem um router em memória. */
export const routes: RouteObject[] = [
  {
    element: <Layout />,
    children: [
      { path: "/", element: <HomePage /> },
      {
        path: "/sessions/:sessionId",
        element: (
          <Suspense fallback={<p className="p-8 font-code text-sm text-muted">{strings.loadingSession}</p>}>
            <LazyReviewPage />
          </Suspense>
        ),
      },
      { path: "*", element: <p className="p-8 font-code text-sm text-muted">{strings.notFound}</p> },
    ],
  },
];

/** Raiz da aplicação. */
export function App() {
  return <RouterProvider router={createBrowserRouter(routes, { basename: import.meta.env.BASE_URL })} />;
}
