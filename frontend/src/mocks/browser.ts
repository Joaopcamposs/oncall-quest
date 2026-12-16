// Worker do MSW para o navegador (modo `pnpm dev:mock`).
import { setupWorker } from "msw/browser";
import { handlers } from "./handlers";

export const worker = setupWorker(...handlers);
