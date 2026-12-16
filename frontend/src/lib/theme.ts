// Tema escuro/claro: escolha salva no navegador, senão a preferência do sistema. Aplicado em <html data-theme>.
export type Theme = "dark" | "light";

const KEY = "oncall-quest:theme";

/** Tema ativo no <html> (escuro se ainda não definido). */
export function currentTheme(): Theme {
  return document.documentElement.dataset.theme === "light" ? "light" : "dark";
}

/** Tema inicial: o salvo, senão a preferência do sistema. */
export function initialTheme(): Theme {
  const saved = localStorage.getItem(KEY);
  if (saved === "light" || saved === "dark") return saved;
  return window.matchMedia?.("(prefers-color-scheme: light)").matches ? "light" : "dark";
}

/** Aplica o tema no documento; `persist` grava a escolha explícita da pessoa. */
export function applyTheme(theme: Theme, persist: boolean) {
  document.documentElement.dataset.theme = theme;
  if (persist) localStorage.setItem(KEY, theme);
}
