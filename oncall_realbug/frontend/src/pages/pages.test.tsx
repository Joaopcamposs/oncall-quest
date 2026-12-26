// Fluxo das telas contra uma API falsa: lista, comandos da missão e a trava da explicação.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter, RouterProvider } from "react-router-dom";
import { routes } from "../App";
import { strings } from "../strings";

const summary = { id: "m1", title: "Missão um", summary: "Resumo.", difficulty: "media", minutes: [30, 60] };
const detail = {
  ...summary,
  story: "História com **ênfase**.",
  requirements: ["Docker"],
  rules: ["Não mude o `banco`."],
  recovered: ["Sem erro."],
  ports: { central: 18080, api: 18081 },
  apply_command: "docker compose up -d --force-recreate api worker",
  archive_name: "oncall-m1.tar.gz",
  folder_name: "oncall-m1",
};
const debrief = {
  solved: false,
  explanation: "A explicação.",
  timeline: [{ time: "12:00", text: "Começou." }],
  fixes: [{ title: "Correção", text: "Texto.", tradeoff: "Custa." }],
  shortcuts: [{ title: "Atalho", text: "Não resolve." }],
  review: "Revisão.",
};

const posted: unknown[] = [];

beforeEach(() => {
  posted.length = 0;
  vi.stubGlobal("fetch", async (url: string, init?: RequestInit) => {
    const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
    if (init?.method === "POST") {
      const body = JSON.parse(String(init.body));
      posted.push(body);
      return body.code === "ERRADO"
        ? json({ error: "Esse não é o código desta missão." }, 422)
        : json(debrief);
    }
    return url.endsWith("/missions") ? json([summary]) : json(detail);
  });
});

afterEach(() => vi.unstubAllGlobals());

function open(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={createMemoryRouter(routes, { initialEntries: [path] })} />
    </QueryClientProvider>,
  );
}

test("a tela inicial lista as missões e volta para todos os jogos", async () => {
  open("/");
  expect(await screen.findByRole("heading", { name: "Missão um" })).toBeVisible();
  expect(screen.getByRole("link", { name: new RegExp(strings.allGames) })).toHaveAttribute("href", "/");
});

test("a missão monta o comando de download com o endereço do site e copia", async () => {
  const user = userEvent.setup();
  open("/missions/m1");
  const command = await screen.findByText(/^curl -fsSL/);
  expect(command).toHaveTextContent(`${window.location.origin}/api/missions/m1/download`.replace("/api", `${import.meta.env.BASE_URL}api`));
  expect(command).toHaveTextContent("tar -xzf oncall-m1.tar.gz && cd oncall-m1");
  await user.click(screen.getAllByRole("button", { name: strings.copy })[0]!);
  expect(await navigator.clipboard.readText()).toBe(command.textContent);
});

test("código errado mostra a mensagem e não abre a explicação", async () => {
  const user = userEvent.setup();
  open("/missions/m1/debrief");
  await user.type(screen.getByLabelText(strings.codeLabel), "ERRADO");
  await user.click(screen.getByRole("button", { name: strings.submitCode }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Esse não é o código");
  expect(screen.queryByText("A explicação.")).not.toBeInTheDocument();
});

test("desistir pede confirmação antes de chamar a API", async () => {
  const user = userEvent.setup();
  open("/missions/m1/debrief");
  await user.click(screen.getByRole("button", { name: strings.giveUp }));
  expect(posted).toEqual([]);
  await user.click(screen.getByRole("button", { name: strings.giveUpConfirm }));
  expect(await screen.findByText("A explicação.")).toBeVisible();
  expect(posted).toEqual([{ give_up: true }]);
});
