// Testes do diagrama SVG reativo da arquitetura.
import { render, screen } from "@testing-library/react";
import { ArchitectureDiagram } from "../components/ArchitectureDiagram";
import { strings } from "../strings";
import type { ComponentInfo, DecisionInfo, FlowInfo } from "../types";

const components: ComponentInfo[] = [
  {
    id: "app",
    label: "Aplicação",
    description: "Servidores",
    flows: ["read"],
    order: 0,
    diagram_role: "app",
  },
  {
    id: "db",
    label: "Banco",
    description: "Dados",
    flows: ["read"],
    order: 1,
    diagram_role: "db",
  },
];

const flows: FlowInfo[] = [
  { id: "read", label: "Leitura", description: "Consultas", order: 0 },
];

const decisions: DecisionInfo[] = [
  {
    id: "app_tier",
    title: "Servidores",
    description: "Máquinas",
    structural: false,
    current_option_id: "small",
    is_locked: false,
    locked_through_round: null,
    options: [
      {
        id: "small",
        label: "Enxuto",
        summary: "Pequeno",
        badge: "",
        monthly_cost: 4000,
        cost_multiplier: 1,
        discountable: true,
        contract_rounds: 0,
        commit_floor_ratio: 0,
        auto_revert_to_initial: false,
        remove_reason: "",
        effort_to_adopt: 1,
        effort_per_data_level: 0,
        base_effort_from_current: 0,
        data_extra_from_current: 0,
        total_effort_from_current: 0,
        is_current: true,
        exceeds_game_end: false,
        disabled_reason: "",
        tags: [],
        tag_labels: {},
        region_rtt_reduction_ms: {},
        stages: [
          {
            component_id: "app",
            passthrough: false,
            capacity: { read: 500 },
            base_latency_ms: { read: 10 },
            latency_cap_ms: 5000,
            availability: 0.99,
            replicas: 1,
            absorb_fraction: {},
            region_rtt_reduction_ms: {},
            note: "500/s",
          },
        ],
      },
      {
        id: "medium",
        label: "Médio",
        summary: "Folga",
        badge: "",
        monthly_cost: 9000,
        cost_multiplier: 1,
        discountable: true,
        contract_rounds: 0,
        commit_floor_ratio: 0,
        auto_revert_to_initial: false,
        remove_reason: "",
        effort_to_adopt: 2,
        effort_per_data_level: 0,
        base_effort_from_current: 2,
        data_extra_from_current: 0,
        total_effort_from_current: 2,
        is_current: false,
        exceeds_game_end: false,
        disabled_reason: "",
        tags: [],
        tag_labels: {},
        region_rtt_reduction_ms: {},
        stages: [
          {
            component_id: "app",
            passthrough: false,
            capacity: { read: 2000 },
            base_latency_ms: { read: 8 },
            latency_cap_ms: 5000,
            availability: 0.999,
            replicas: 2,
            absorb_fraction: {},
            region_rtt_reduction_ms: {},
            note: "2000/s",
          },
        ],
      },
    ],
  },
];

test("desenha os componentes e atualiza o rótulo ao trocar uma escolha", () => {
  render(
    <ArchitectureDiagram
      components={components}
      flows={flows}
      decisions={decisions}
      draftChoices={{ app_tier: "medium" }}
    />,
  );
  expect(screen.getByRole("region", { name: strings.diagramTitle })).toBeVisible();
  expect(screen.getAllByText("Médio").length).toBeGreaterThan(0);
  expect(screen.getAllByText("2000/s").length).toBeGreaterThan(0);
});
