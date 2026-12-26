// A tela inicial mostra o jogo e o caminho de volta para a home do site.
import { render, screen } from "@testing-library/react";
import { HomePage } from "./HomePage";
import { strings } from "../strings";

test("mostra o título e o link para todos os jogos", () => {
  render(<HomePage />);
  expect(screen.getByRole("heading", { name: strings.title })).toBeVisible();
  expect(screen.getByRole("link", { name: new RegExp(strings.allGames) })).toHaveAttribute("href", "/");
});
