import { createBrowserRouter, RouterProvider, type RouteObject } from "react-router-dom";
import { Layout } from "./components/Layout";
import { HomePage } from "./pages/HomePage";
import { RoundPage } from "./pages/RoundPage";
import { SummaryPage } from "./pages/SummaryPage";

export const routes: RouteObject[] = [
  {
    element: <Layout />,
    children: [
      { path: "/", element: <HomePage /> },
      { path: "/play", element: <RoundPage /> },
      { path: "/summary", element: <SummaryPage /> },
      { path: "*", element: <p className="p-8">Página não encontrada.</p> },
    ],
  },
];

export function App() {
  return <RouterProvider router={createBrowserRouter(routes)} />;
}
