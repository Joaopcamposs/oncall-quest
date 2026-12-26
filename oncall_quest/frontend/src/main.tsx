// Ponto de entrada: tema, React Query e (só no modo mock) o worker do MSW.
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import "./styles/index.css";
import "../../../brand/tokens.css";
import { App } from "./App";
import { ApiError } from "./api/client";
import { applyTheme, initialTheme } from "./lib/theme";

// 404 não melhora com nova tentativa (sessão perdida); o resto tenta mais uma vez.
const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: (count, error) => !(error instanceof ApiError && error.status === 404) && count < 1,
      refetchOnWindowFocus: false,
    },
  },
});

applyTheme(initialTheme(), false);

async function bootstrap() {
  if (import.meta.env.VITE_USE_MOCKS === "true") {
    const { worker } = await import("./mocks/browser");
    await worker.start({
      onUnhandledFrame: "bypass",
      serviceWorker: { url: `${import.meta.env.BASE_URL}mockServiceWorker.js` },
    });
  }
  createRoot(document.getElementById("root")!).render(
    <StrictMode>
      <QueryClientProvider client={queryClient}>
        <App />
      </QueryClientProvider>
    </StrictMode>,
  );
}
void bootstrap();
