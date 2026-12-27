// Testes do histórico local de partidas em lib/storage.ts (migração, limite e descarte).
import {
  clearSession,
  loadHistory,
  loadSession,
  markHistoryFinished,
  migrateSessionToHistory,
  recordHistory,
  removeHistory,
  saveSession,
} from "./storage";

describe("histórico local", () => {
  it("migra a partida salva antes do histórico sem apagá-la", () => {
    localStorage.setItem("oncall-quest:session", JSON.stringify({ sessionId: "legada-1", scenarioId: "natal-2026" }));
    const migrated = migrateSessionToHistory();
    expect(migrated).toHaveLength(1);
    expect(migrated[0]).toMatchObject({
      sessionId: "legada-1",
      scenarioId: "natal-2026",
      stack: null,
      practiceRoundId: null,
    });
    expect(loadSession()?.sessionId).toBe("legada-1");
  });

  it("mantém no máximo 50 entradas, mais nova primeiro e sem duplicar sessionId", () => {
    for (let i = 1; i <= 55; i++) {
      recordHistory({
        sessionId: `s-${i}`,
        scenarioId: "natal-2026",
        stack: "python",
        startedAt: `2026-12-27T10:${String(i % 60).padStart(2, "0")}:00Z`,
        practiceRoundId: null,
      });
    }
    const list = loadHistory();
    expect(list).toHaveLength(50);
    expect(list[0]?.sessionId).toBe("s-55");
    expect(list[49]?.sessionId).toBe("s-6");

    recordHistory({
      sessionId: "s-10",
      scenarioId: "natal-2026",
      stack: "java",
      startedAt: "2026-12-27T12:00:00Z",
      practiceRoundId: "r02",
    });
    const updated = loadHistory();
    expect(updated).toHaveLength(50);
    expect(updated[0]?.sessionId).toBe("s-10");
    expect(updated[0]?.stack).toBe("java");
    expect(updated.filter((e) => e.sessionId === "s-10")).toHaveLength(1);
  });

  it("clearSession apaga só a partida em andamento e preserva o histórico", () => {
    saveSession({ sessionId: "ativa", scenarioId: "natal-2026", stack: "python" });
    recordHistory({
      sessionId: "ativa",
      scenarioId: "natal-2026",
      stack: "python",
      startedAt: "2026-12-27T13:00:00Z",
      practiceRoundId: null,
    });
    clearSession();
    expect(loadSession()).toBeNull();
    expect(loadHistory().map((e) => e.sessionId)).toEqual(["ativa"]);
  });

  it("removeHistory e markHistoryFinished atualizam só a entrada alvo", () => {
    recordHistory({
      sessionId: "a",
      scenarioId: "natal-2026",
      stack: "python",
      startedAt: "2026-12-27T13:00:00Z",
      practiceRoundId: null,
    });
    recordHistory({
      sessionId: "b",
      scenarioId: "natal-2026",
      stack: "python",
      startedAt: "2026-12-27T13:05:00Z",
      practiceRoundId: null,
    });
    markHistoryFinished("a");
    expect(loadHistory().find((e) => e.sessionId === "a")?.finished).toBe(true);
    expect(loadHistory().find((e) => e.sessionId === "b")?.finished).toBeUndefined();

    removeHistory("b");
    expect(loadHistory().map((e) => e.sessionId)).toEqual(["a"]);
  });
});
