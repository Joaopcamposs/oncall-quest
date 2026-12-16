// Servidor do MSW para o Node (testes com Vitest).
import { setupServer } from "msw/node";
import { handlers } from "./handlers";

export const server = setupServer(...handlers);
