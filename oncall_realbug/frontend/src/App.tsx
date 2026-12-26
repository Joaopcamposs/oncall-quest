// Rotas do módulo, sob /realbug/.
import { createBrowserRouter, RouterProvider, type RouteObject } from "react-router-dom";
import { HomePage } from "./pages/HomePage";
import { strings } from "./strings";

/** Rotas, exportadas também para os testes montarem um router em memória. */
export const routes: RouteObject[] = [
  { path: "/", element: <HomePage /> },
  { path: "*", element: <p className="p-8">{strings.notFound}</p> },
];

/** Raiz do app. */
export function App() {
  return <RouterProvider router={createBrowserRouter(routes, { basename: import.meta.env.BASE_URL })} />;
}
