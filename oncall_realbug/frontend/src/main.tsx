// Ponto de entrada: tema, React Query e rotas.
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import "./styles/index.css";
import "../../../brand/tokens.css";
import { ApiError } from "./api/client";
import { App } from "./App";
import { applyTheme, initialTheme } from "./lib/theme";

// Uma nova tentativa quando o servidor falha; missão que não existe não melhora insistindo.
const retry = (failures: number, error: Error) => failures < 1 && !(error instanceof ApiError && error.status === 404);
const queryClient = new QueryClient({ defaultOptions: { queries: { retry, refetchOnWindowFocus: false } } });

applyTheme(initialTheme(), false);

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <App />
    </QueryClientProvider>
  </StrictMode>,
);
