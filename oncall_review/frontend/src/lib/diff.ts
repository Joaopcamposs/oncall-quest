// Utilitários de endereçamento de linhas no diff.
import type { DiffLine, LineRef, LineSide, ScenarioFile } from "../types";

/** Chave textual única de uma linha comentável. */
export function lineKey(file: string, side: LineSide, line: number): string {
  return `${file}::${side}::${line}`;
}

/** Referência usada para comentar uma linha do diff unificado. */
export function diffLineRef(filePath: string, diffLine: DiffLine): LineRef {
  if (diffLine.kind === "removed") {
    return { file: filePath, side: "old", line: diffLine.old_line ?? 1 };
  }
  return { file: filePath, side: "new", line: diffLine.new_line ?? 1 };
}

/** Conjunto de números de linha do `head_content` que aparecem no diff. */
export function diffNewLinesForFile(file: ScenarioFile): Set<number> {
  const result = new Set<number>();
  for (const hunk of file.hunks) {
    for (const line of hunk.lines) {
      if (line.kind !== "removed" && line.new_line !== null) {
        result.add(line.new_line);
      }
    }
  }
  return result;
}
