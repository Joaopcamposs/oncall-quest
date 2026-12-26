// Tipos TypeScript espelhando os payloads públicos da API `/arch/api`.

export type Difficulty = "medium" | "hard";
export type Grade = "S" | "A" | "B" | "C";
export type RequirementKind =
  | "latency_max"
  | "availability_min"
  | "cost_max"
  | "error_rate_max"
  | "boolean_tag";
export type DiagramRole = "edge" | "app" | "cache" | "queue" | "db" | "failover" | "generic";

export interface GlossaryEntry {
  term: string;
  definition: string;
  example: string;
}

export interface ScenarioSummary {
  id: string;
  title: string;
  subtitle: string;
  difficulty: Difficulty;
  difficulty_label: string;
  duration: string;
  summary: string;
  round_count: number;
  decision_count: number;
}

export interface FlowInfo {
  id: string;
  label: string;
  description: string;
  order: number;
}

export interface RegionInfo {
  id: string;
  label: string;
}

export interface ComponentInfo {
  id: string;
  label: string;
  description: string;
  flows: string[];
  order: number;
  diagram_role: DiagramRole;
}

export interface StageSpec {
  component_id: string;
  passthrough: boolean;
  capacity: Record<string, number>;
  base_latency_ms: Record<string, number>;
  latency_cap_ms: number;
  availability: number;
  replicas: number;
  absorb_fraction: Record<string, number>;
  region_rtt_reduction_ms: Record<string, number>;
  note: string;
}

export interface DecisionOption {
  id: string;
  label: string;
  summary: string;
  badge: string;
  monthly_cost: number;
  cost_multiplier: number;
  discountable: boolean;
  contract_rounds: number;
  commit_floor_ratio: number;
  auto_revert_to_initial: boolean;
  remove_reason: string;
  effort_to_adopt: number;
  effort_per_data_level: number;
  base_effort_from_current: number;
  data_extra_from_current: number;
  total_effort_from_current: number;
  is_current: boolean;
  exceeds_game_end: boolean;
  disabled_reason: string;
  tags: string[];
  tag_labels: Record<string, string>;
  region_rtt_reduction_ms: Record<string, number>;
  stages: StageSpec[];
}

export interface DecisionInfo {
  id: string;
  title: string;
  description: string;
  structural: boolean;
  current_option_id: string;
  is_locked: boolean;
  locked_through_round: number | null;
  options: DecisionOption[];
}

export interface RoundRegionLoad {
  region_id: string;
  region_label: string;
  traffic_share: number;
  rtt_ms: number;
}

export interface RequirementBrief {
  id: string;
  kind: RequirementKind;
  label: string;
  description: string;
  weight: number;
  flow_id: string | null;
  region_id: string | null;
  target_display: string;
  zero_at_display: string;
  use_cash_balance: boolean;
  required_tag: string | null;
  forbidden_tag: string | null;
  eliminatory_cap: number | null;
  eliminatory_note: string;
}

export interface RoundBrief {
  number: number;
  id: string;
  title: string;
  briefing: string;
  change_summary: string;
  effort_limit: number;
  data_level: number;
  data_label: string;
  budget_monthly: number;
  use_cash_balance: boolean;
  cash_carryover_cap_ratio: number;
  applied_cash: number;
  cash_cap_amount: number;
  effective_budget: number;
  flows_rps: Record<string, number>;
  regions: RoundRegionLoad[];
  requirements: RequirementBrief[];
}

export interface EffortItem {
  decision_id: string;
  decision_title: string;
  from_option_id: string;
  from_option_label: string;
  to_option_id: string;
  to_option_label: string;
  base_effort: number;
  data_extra: number;
  total_effort: number;
}

export interface StageLoadPreview {
  flow_id: string;
  flow_label: string;
  component_id: string;
  component_label: string;
  passthrough: boolean;
  load_in_rps: number;
  capacity_rps: number | null;
  utilization: number;
  absorb_fraction: number;
  dropped_rps: number;
  saturated: boolean;
}

export interface QuoteResponse {
  base_cost: number;
  discount_amount: number;
  calculated_cost: number;
  committed_floor: number;
  proposed_contract_floor: number;
  proposed_contract_end_round: number | null;
  proposed_contract_label: string | null;
  discountable_cap: number | null;
  monthly_cost: number;
  cost_multiplier: number;
  budget_monthly: number;
  cash_balance: number;
  applied_cash: number;
  cash_cap_amount: number;
  effective_budget: number;
  effort_used: number;
  effort_limit: number;
  effort_breakdown: EffortItem[];
  stage_loads: StageLoadPreview[];
  violations: string[];
  is_valid: boolean;
  active_tags: string[];
  cost_target_effective: number | null;
  cost_zero_at_effective: number | null;
  exceeds_cost_target: boolean;
  exceeds_cost_zero_at: boolean;
  missing_to_estimate: string[];
}

export interface RehearsalResponse {
  round_number: number;
  choices: Record<string, string>;
  calculated_cost: number;
  committed_floor: number;
  monthly_cost: number;
  infra_availability: number;
  saturation_error_rate: number;
  effective_availability: number;
  active_tags: string[];
  flows: Record<string, FlowResult>;
}

export interface StageMetric {
  component_id: string;
  component_label: string;
  flow_id: string;
  passthrough: boolean;
  load_in_rps: number;
  capacity_rps: number | null;
  utilization: number;
  base_latency_ms: number;
  stage_latency_ms: number;
  absorb_fraction: number;
  dropped_rps: number;
  saturated: boolean;
  stage_availability: number;
  replicas: number;
}

export interface FlowResult {
  flow_id: string;
  flow_label: string;
  initial_rps: number;
  dropped_rps: number;
  error_rate: number;
  stage_latency_ms: number;
  region_rtt_ms: Record<string, number>;
  region_latency_ms: Record<string, number>;
  weighted_latency_ms: number;
  stages: StageMetric[];
}

export interface RequirementResult {
  id: string;
  kind: RequirementKind;
  label: string;
  description: string;
  weight: number;
  earned_points: number;
  ratio: number;
  met: boolean;
  eliminatory_cap: number | null;
  eliminatory_triggered: boolean;
  target_display: string;
  actual_display: string;
  actual_value: number | null;
  target_value: number | null;
  unit: string;
}

export interface BottleneckInfo {
  component_id: string;
  component_label: string;
  flow_id: string;
  flow_label: string;
  utilization: number;
  stage_latency_ms: number;
  dropped_rps: number;
  saturated: boolean;
}

export interface RoundSimulation {
  round_number: number;
  round_id: string;
  round_title: string;
  raw_score: number;
  score: number;
  capped_by: string | null;
  grade: Grade;
  calculated_cost: number;
  committed_floor: number;
  monthly_cost: number;
  budget_monthly: number;
  cash_balance_before: number;
  applied_cash: number;
  cash_cap_amount: number;
  cash_delta: number;
  cash_balance_after: number;
  effective_budget: number;
  effort_used: number;
  effort_limit: number;
  infra_availability: number;
  saturation_error_rate: number;
  effective_availability: number;
  flows: Record<string, FlowResult>;
  region_rtt_ms: Record<string, number>;
  requirements: RequirementResult[];
  bottleneck: BottleneckInfo | null;
  active_tags: string[];
  new_locks: Record<string, number>;
  new_commitments: Record<string, number>;
}

export interface TradeoffResult {
  available: boolean;
  has_better_neighbor: boolean;
  headline: string;
  summary: string;
  decision_id: string | null;
  decision_title: string | null;
  from_option_id: string | null;
  from_option_label: string | null;
  to_option_id: string | null;
  to_option_label: string | null;
  cost_from: number | null;
  cost_to: number | null;
  cost_delta: number | null;
  latency_flow_label: string | null;
  latency_from_ms: number | null;
  latency_to_ms: number | null;
  latency_delta_ms: number | null;
  availability_from: number | null;
  availability_to: number | null;
  contract_rounds: number | null;
  contract_floor: number | null;
  effort_used: number | null;
  editorial_comment: string | null;
}

export interface HistoryEntry {
  round_number: number;
  round_id: string;
  choices: Record<string, string>;
  result: RoundSimulation;
  tradeoff: TradeoffResult;
}

export interface ExamplePathSummary {
  id: string;
  title: string;
  summary: string;
  final_score: number;
  grade: Grade;
}

export interface FinalSummary {
  final_score: number;
  grade: Grade;
  total_rounds: number;
  final_cash_balance: number;
  trap_note: string;
  example_paths: ExamplePathSummary[];
}

export interface SessionState {
  session_id: string;
  scenario_id: string;
  scenario_title: string;
  scenario_subtitle: string;
  difficulty: Difficulty;
  difficulty_label: string;
  situation: string;
  currency: string;
  total_rounds: number;
  current_round_number: number;
  finished: boolean;
  cash_balance: number;
  current_monthly_cost: number;
  current_choices: Record<string, string>;
  current_locks: Record<string, number>;
  current_commitments: Record<string, number>;
  committed_floor: number;
  discountable_cap: number | null;
  expired_notices: string[];
  current_rehearsal: RehearsalResponse | null;
  tags_legend: Record<string, string>;
  glossary: GlossaryEntry[];
  flows: FlowInfo[];
  regions: RegionInfo[];
  components: ComponentInfo[];
  decisions: DecisionInfo[];
  current_round: RoundBrief | null;
  history: HistoryEntry[];
  final_summary: FinalSummary | null;
}

export interface SubmitRoundResponse {
  result: RoundSimulation;
  tradeoff: TradeoffResult;
  session: SessionState;
}
