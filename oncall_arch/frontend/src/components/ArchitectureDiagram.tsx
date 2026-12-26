// Desenho SVG da arquitetura gerado do estado atual (horizontal no desktop, vertical no celular).
import { formatPercent, formatRps } from "../lib/format";
import { strings } from "../strings";
import type {
  ComponentInfo,
  DecisionInfo,
  DecisionOption,
  FlowInfo,
  RoundSimulation,
  StageMetric,
} from "../types";

interface ArchitectureDiagramProps {
  components: ComponentInfo[];
  flows: FlowInfo[];
  decisions: DecisionInfo[];
  draftChoices: Record<string, string>;
  simulation?: RoundSimulation | null;
}

interface NodeSummary {
  component: ComponentInfo;
  optionLabel: string;
  passthrough: boolean;
  changed: boolean;
  lockedThrough: number | null;
  note: string;
  isBottleneck: boolean;
  worstUtil: number | null;
  droppedRps: number;
  saturated: boolean;
}

function findStageForComponent(
  decisions: DecisionInfo[],
  choices: Record<string, string>,
  componentId: string,
): { decision: DecisionInfo; option: DecisionOption; passthrough: boolean; note: string } | null {
  for (const dec of decisions) {
    const chosenId = choices[dec.id] ?? dec.current_option_id;
    const opt = dec.options.find((o) => o.id === chosenId);
    if (!opt) continue;
    const stage = opt.stages.find((s) => s.component_id === componentId);
    if (stage) {
      return { decision: dec, option: opt, passthrough: stage.passthrough, note: stage.note };
    }
  }
  return null;
}

function stageMetricsFor(simulation: RoundSimulation | null | undefined, componentId: string): StageMetric[] {
  if (!simulation) return [];
  const metrics: StageMetric[] = [];
  for (const flowRes of Object.values(simulation.flows)) {
    const match = flowRes.stages.find((s) => s.component_id === componentId && !s.passthrough);
    if (match) metrics.push(match);
  }
  return metrics;
}

function truncateText(text: string, maxLen: number): string {
  return text.length > maxLen ? `${text.slice(0, maxLen - 1)}…` : text;
}

/** Diagrama SVG reativo que acompanha cada escolha e destaca gargalos após a rodada. */
export function ArchitectureDiagram({
  components,
  flows,
  decisions,
  draftChoices,
  simulation,
}: ArchitectureDiagramProps) {
  const nodes: NodeSummary[] = [...components]
    .sort((a, b) => a.order - b.order)
    .map((component) => {
      const stageMatch = findStageForComponent(decisions, draftChoices, component.id);
      const metrics = stageMetricsFor(simulation, component.id);
      const worst = metrics.reduce<StageMetric | null>((acc, cur) => {
        if (!acc || cur.utilization > acc.utilization) return cur;
        return acc;
      }, null);
      const totalDropped = metrics.reduce((sum, m) => sum + m.dropped_rps, 0);
      return {
        component,
        optionLabel: stageMatch?.option.label ?? component.label,
        passthrough: stageMatch?.passthrough ?? false,
        changed: stageMatch ? draftChoices[stageMatch.decision.id] !== stageMatch.decision.current_option_id : false,
        lockedThrough: stageMatch?.decision.locked_through_round ?? null,
        note: stageMatch?.note ?? "",
        isBottleneck: simulation?.bottleneck?.component_id === component.id,
        worstUtil: worst && worst.capacity_rps !== null ? worst.utilization : null,
        droppedRps: totalDropped,
        saturated: metrics.some((m) => m.saturated),
      };
    });

  // Geometria horizontal para desktop (>= 768px).
  const hBoxW = 152;
  const hBoxH = 92;
  const hGap = 32;
  const hPad = 16;
  const hTotalW = hPad * 2 + nodes.length * hBoxW + Math.max(0, nodes.length - 1) * hGap;
  const hTotalH = 128;

  // Geometria vertical para celular (< 768px).
  const vBoxW = 296;
  const vBoxH = 62;
  const vGap = 20;
  const vPad = 12;
  const vTotalW = vBoxW + vPad * 2;
  const vTotalH = vPad * 2 + nodes.length * vBoxH + Math.max(0, nodes.length - 1) * vGap;

  function strokeColor(node: NodeSummary): string {
    if (node.saturated || (node.isBottleneck && simulation?.bottleneck?.saturated)) {
      return "var(--color-danger)";
    }
    if (node.isBottleneck) return "var(--color-warn)";
    if (node.changed) return "var(--color-accent)";
    if (node.passthrough) return "var(--color-border)";
    return "var(--color-border)";
  }

  const flowLabelById = Object.fromEntries(flows.map((f) => [f.id, f.label.split(" ")[0] ?? f.label]));
  const flowLabels = flows.map((f) => f.label.split(" ")[0]).join(" → ");

  return (
    <section aria-label={strings.diagramTitle} className="border border-line rounded-token bg-surface p-3 sm:p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-bold text-fg">{strings.diagramTitle}</h2>
          <p className="text-xs text-muted">
            Fluxos: {flowLabels} · Ordem das etapas da esquerda para a direita (ou de cima para baixo)
          </p>
        </div>
        <div className="flex flex-wrap gap-3 text-xs text-muted">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm border border-line bg-surface-2" />
            {strings.diagramLegendActive}
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm border border-dashed border-line" />
            {strings.diagramLegendBypass}
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm border border-accent bg-accent-soft" />
            {strings.diagramLegendChanged}
          </span>
          {simulation && (
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-sm border border-danger bg-danger-soft" />
              {strings.diagramLegendBottleneck}
            </span>
          )}
        </div>
      </div>

      {/* Desktop: pipeline horizontal */}
      <div className="hidden overflow-x-auto md:block">
        <svg
          viewBox={`0 0 ${hTotalW} ${hTotalH}`}
          className="h-auto w-full min-w-[680px]"
          role="img"
          aria-label={strings.diagramTitle}
        >
          {nodes.map((node, i) => {
            const x = hPad + i * (hBoxW + hGap);
            const y = 18;
            const stroke = strokeColor(node);
            const strokeDash = node.passthrough ? "5 4" : undefined;
            const fill = node.passthrough ? "var(--color-bg)" : "var(--color-surface-2)";
            const badgeText = node.saturated
              ? `SAT ${formatRps(node.droppedRps)}`
              : node.worstUtil !== null
                ? `u=${formatPercent(node.worstUtil, 0)}`
                : node.lockedThrough !== null
                  ? `R${node.lockedThrough}`
                  : node.changed
                    ? "Δ"
                    : "";
            const badgeColor = node.saturated
              ? "var(--color-danger)"
              : node.isBottleneck
                ? "var(--color-warn)"
                : "var(--color-accent)";

            return (
              <g key={node.component.id}>
                <rect
                  x={x}
                  y={y}
                  width={hBoxW}
                  height={hBoxH}
                  rx={8}
                  fill={fill}
                  stroke={stroke}
                  strokeWidth={node.isBottleneck || node.changed || node.saturated ? 2 : 1.25}
                  strokeDasharray={strokeDash}
                />
                <text
                  x={x + 10}
                  y={y + 20}
                  fill="var(--color-text-muted)"
                  fontSize="10"
                  fontFamily="var(--font-mono)"
                  fontWeight="700"
                >
                  {truncateText(node.component.label, 18)}
                </text>
                {badgeText && (
                  <text
                    x={x + hBoxW - 10}
                    y={y + 20}
                    textAnchor="end"
                    fill={badgeColor}
                    fontSize="10"
                    fontFamily="var(--font-mono)"
                    fontWeight="700"
                  >
                    {badgeText}
                  </text>
                )}
                <text
                  x={x + 10}
                  y={y + 44}
                  fill={node.passthrough ? "var(--color-text-muted)" : "var(--color-text)"}
                  fontSize="12"
                  fontFamily="var(--font-sans)"
                  fontWeight="600"
                >
                  {truncateText(node.optionLabel, 20)}
                </text>
                <text
                  x={x + 10}
                  y={y + 64}
                  fill="var(--color-text-muted)"
                  fontSize="10"
                  fontFamily="var(--font-sans)"
                >
                  {truncateText(node.note || (node.passthrough ? strings.passthrough : ""), 24)}
                </text>
                <text
                  x={x + 10}
                  y={y + 81}
                  fill="var(--color-accent)"
                  fontSize="9"
                  fontFamily="var(--font-mono)"
                >
                  {node.component.flows.map((fid) => flowLabelById[fid] ?? fid).join(" · ")}
                </text>
                {i < nodes.length - 1 && (
                  <g>
                    <line
                      x1={x + hBoxW + 4}
                      y1={y + hBoxH / 2}
                      x2={x + hBoxW + hGap - 10}
                      y2={y + hBoxH / 2}
                      stroke="var(--color-border)"
                      strokeWidth="1.5"
                    />
                    <polygon
                      points={`${x + hBoxW + hGap - 10},${y + hBoxH / 2 - 4} ${x + hBoxW + hGap - 2},${y + hBoxH / 2} ${x + hBoxW + hGap - 10},${y + hBoxH / 2 + 4}`}
                      fill="var(--color-accent)"
                    />
                  </g>
                )}
              </g>
            );
          })}
        </svg>
      </div>

      {/* Celular: pilha vertical sem rolagem horizontal */}
      <div className="md:hidden">
        <svg
          viewBox={`0 0 ${vTotalW} ${vTotalH}`}
          className="mx-auto h-auto w-full max-w-[330px]"
          role="img"
          aria-label={strings.diagramTitle}
        >
          {nodes.map((node, i) => {
            const x = vPad;
            const y = vPad + i * (vBoxH + vGap);
            const stroke = strokeColor(node);
            const fill = node.passthrough ? "var(--color-bg)" : "var(--color-surface-2)";
            const rightTag = node.saturated
              ? `SAT ${formatRps(node.droppedRps)}`
              : node.worstUtil !== null
                ? `u=${formatPercent(node.worstUtil, 0)}`
                : node.lockedThrough !== null
                  ? `Trava R${node.lockedThrough}`
                  : node.changed
                    ? "Alterado"
                    : "";
            return (
              <g key={node.component.id}>
                <rect
                  x={x}
                  y={y}
                  width={vBoxW}
                  height={vBoxH}
                  rx={8}
                  fill={fill}
                  stroke={stroke}
                  strokeWidth={node.isBottleneck || node.changed || node.saturated ? 2 : 1.25}
                  strokeDasharray={node.passthrough ? "5 4" : undefined}
                />
                <text
                  x={x + 12}
                  y={y + 20}
                  fill="var(--color-text-muted)"
                  fontSize="11"
                  fontFamily="var(--font-mono)"
                  fontWeight="700"
                >
                  {truncateText(node.component.label, 24)}
                </text>
                {rightTag && (
                  <text
                    x={x + vBoxW - 12}
                    y={y + 20}
                    textAnchor="end"
                    fill={node.saturated ? "var(--color-danger)" : node.isBottleneck ? "var(--color-warn)" : "var(--color-accent)"}
                    fontSize="10"
                    fontFamily="var(--font-mono)"
                    fontWeight="700"
                  >
                    {rightTag}
                  </text>
                )}
                <text
                  x={x + 12}
                  y={y + 42}
                  fill={node.passthrough ? "var(--color-text-muted)" : "var(--color-text)"}
                  fontSize="13"
                  fontFamily="var(--font-sans)"
                  fontWeight="600"
                >
                  {truncateText(node.optionLabel, 34)}
                </text>
                {i < nodes.length - 1 && (
                  <g>
                    <line
                      x1={x + vBoxW / 2}
                      y1={y + vBoxH + 2}
                      x2={x + vBoxW / 2}
                      y2={y + vBoxH + vGap - 7}
                      stroke="var(--color-border)"
                      strokeWidth="1.5"
                    />
                    <polygon
                      points={`${x + vBoxW / 2 - 4},${y + vBoxH + vGap - 7} ${x + vBoxW / 2 + 4},${y + vBoxH + vGap - 7} ${x + vBoxW / 2},${y + vBoxH + vGap - 1}`}
                      fill="var(--color-accent)"
                    />
                  </g>
                )}
              </g>
            );
          })}
        </svg>
      </div>
    </section>
  );
}
