// Tipos estritos espelhando os payloads JSON da API /review/api.

export type Difficulty = "easy" | "medium" | "hard";
export type Severity = "high" | "medium" | "low";
export type Verdict = "approve" | "request_changes";
export type Grade = "S" | "A" | "B" | "C";
export type LineSide = "old" | "new";
export type DiffLineKind = "context" | "added" | "removed";
export type FileStatus = "modified" | "added" | "deleted" | "unchanged";

export interface ScenarioSummary {
  id: string;
  title: string;
  summary: string;
  difficulty: Difficulty;
  estimated_minutes: number;
  additions: number;
  deletions: number;
  changed_files: number;
  total_files: number;
  pr_number: number;
  author: string;
}

export interface CategoryDefinition {
  id: string;
  label: string;
  description: string;
}

export interface GradeThreshold {
  grade: Grade;
  min_score: number;
}

export interface ScoringRules {
  total_issue_points: number;
  wrong_category_factor: number;
  false_positive_penalty: number;
  duplicate_wrong_after_hit_penalty: number;
  approve_with_severe_penalty: number;
  min_score: number;
  max_comments: number;
  line_tolerance: number;
  grades: GradeThreshold[];
}

export interface CategoriesPayload {
  categories: CategoryDefinition[];
  scoring_rules: ScoringRules;
}

export interface PrMetadata {
  number: number;
  author: string;
  source_branch: string;
  target_branch: string;
  commits: number;
}

export interface DiffLine {
  kind: DiffLineKind;
  old_line: number | null;
  new_line: number | null;
  content: string;
}

export interface DiffHunk {
  old_start: number;
  old_count: number;
  new_start: number;
  new_count: number;
  lines: DiffLine[];
}

export interface ScenarioFile {
  path: string;
  language: string;
  status: FileStatus;
  additions: number;
  deletions: number;
  hunks: DiffHunk[];
  head_content: string;
}

export interface LineRef {
  file: string;
  side: LineSide;
  line: number;
}

export interface ReviewCommentInput {
  file: string;
  side: LineSide;
  line: number;
  category: string;
  note: string;
}

export interface IssueResult {
  id: string;
  title: string;
  severity: Severity;
  weight: number;
  earned_points: number;
  status: "hit" | "wrong_category" | "missed";
  accepted_categories: string[];
  chosen_category: string | null;
  primary_line: LineRef;
  matched_line: LineRef | null;
  accepted_lines: LineRef[];
  explanation: string;
  production_impact: string;
  fix: string;
}

export interface CommentEvaluation {
  file: string;
  side: LineSide;
  line: number;
  category: string;
  note: string;
  line_content: string;
  outcome:
    | "hit"
    | "wrong_category"
    | "duplicate_accepted"
    | "duplicate_wrong_penalty"
    | "minor_note"
    | "false_positive";
  points_delta: number;
  issue_id: string | null;
  issue_title: string | null;
  accepted_categories: string[];
  explanation: string;
}

export interface ScoreBreakdown {
  issues_earned: number;
  false_positive_penalties: number;
  duplicate_penalties: number;
  verdict_penalty: number;
  raw_score: number;
  final_score: number;
  approved_with_severe: boolean;
}

export interface ReviewResult {
  verdict: Verdict;
  score: number;
  grade: Grade;
  breakdown: ScoreBreakdown;
  issues: IssueResult[];
  comments: CommentEvaluation[];
}

export interface SessionDetail {
  session_id: string;
  scenario_id: string;
  title: string;
  summary: string;
  difficulty: Difficulty;
  estimated_minutes: number;
  pr: PrMetadata;
  description: string;
  context: string;
  additions: number;
  deletions: number;
  files: ScenarioFile[];
  created_at: string;
  submitted_at: string | null;
  result: ReviewResult | null;
}

export interface DraftState {
  verdict: Verdict;
  comments: ReviewCommentInput[];
}
