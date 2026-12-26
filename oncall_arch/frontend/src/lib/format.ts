// Formatação direcional em português brasileiro (nunca mascara meta não cumprida).

/** Formata valor monetário inteiro (ex.: R$ 12.000). */
export function formatCurrency(value: number, symbol = "R$"): string {
  const rounded = Math.round(value);
  const abs = Math.abs(rounded).toLocaleString("pt-BR");
  return rounded < 0 ? `-${symbol} ${abs}` : `${symbol} ${abs}`;
}

/** Formata diferença monetária com sinal explícito (+R$ 3.000 / -R$ 2.000). */
export function formatCurrencyDelta(value: number, symbol = "R$"): string {
  const rounded = Math.round(value);
  if (rounded === 0) return `±${symbol} 0`;
  const prefix = rounded > 0 ? "+" : "-";
  return `${prefix}${symbol} ${Math.abs(rounded).toLocaleString("pt-BR")}`;
}

/** Formata tempo em milissegundos arredondando sempre para cima. */
export function formatMs(value: number): string {
  const ceiled = value > 0 ? Math.ceil(value - 1e-9) : 0;
  return `${ceiled.toLocaleString("pt-BR")} ms`;
}

/** Formata percentual a partir de uma fração entre 0 e 1 (ex.: 99,45%). */
export function formatPercent(ratio: number, decimals = 2): string {
  return `${(ratio * 100).toLocaleString("pt-BR", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  })}%`;
}

/** Formata taxa de falha arredondando sempre para cima com 1 casa decimal. */
export function formatErrorRate(ratio: number): string {
  const clamped = Math.max(0, ratio);
  const ceiledTenths = clamped > 0 ? Math.ceil(clamped * 1000 - 1e-9) : 0;
  return `${(ceiledTenths / 10).toLocaleString("pt-BR", {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  })}%`;
}

/** Formata disponibilidade arredondando sempre para baixo com 2 casas decimais. */
export function formatAvailability(ratio: number): string {
  const clamped = Math.max(0, Math.min(1, ratio));
  const flooredHundredths = Math.floor(clamped * 10000 + 1e-9);
  return `${(flooredHundredths / 100).toLocaleString("pt-BR", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}%`;
}

/** Formata número decimal curto (ex.: 86,5). */
export function formatScore(value: number): string {
  return value.toLocaleString("pt-BR", {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  });
}

/** Formata pedidos por segundo (ex.: 2.400/s). */
export function formatRps(value: number): string {
  return `${Math.round(value).toLocaleString("pt-BR")}/s`;
}

/** Calcula disponibilidade combinada de uma etapa com cópias independentes. */
export function stageAvailability(availability: number, replicas: number): number {
  return 1 - Math.pow(1 - availability, replicas);
}

/** Chave de localStorage com prefixo obrigatório do módulo. */
export const LAST_SESSION_KEY = "oncall-arch:last-session";
