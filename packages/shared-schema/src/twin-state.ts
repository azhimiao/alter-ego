// ALTER EGO — Core Shared Schema (Psychosomatic Dynamics State Space)
// X_t = (B_t, N_t, P_t, C_t, A_t, S_t, E_t)

export type EvidenceGrade = "measured" | "inferred" | "general_mechanism" | "self_report" | "record";

export type DomainLayer =
  | "biological"
  | "neural"
  | "psychological"
  | "cognitive"
  | "behavioral"
  | "social"
  | "environmental";

export type XRayLayer = "surface" | "muscle" | "neural" | "visceral";

export interface SpatialAnchor {
  regionId: string; // e.g. "left_trapezius", "stomach", "prefrontal"
  label: string;
  position: [number, number, number];
  recommendedLayer: XRayLayer;
}

export interface PsychosomaticNode {
  id: string;
  label: string;
  domain: DomainLayer;
  role: "initial_trigger" | "maintaining_factor" | "leverage_node" | "symptom_manifestation";
  evidenceGrade: EvidenceGrade;
  confidence: number; // 0.0 - 1.0 (1.0 for direct measured signals)
  spatialAnchor?: SpatialAnchor;
  metricDisplay?: string;
  userOverrideStatus?: "accepted" | "disputed" | "revised";
}

export interface CausalEdge {
  id: string;
  fromNodeId: string;
  toNodeId: string;
  channel: "psycho_to_soma" | "soma_to_psycho" | "intra_domain";
  mechanismSummary: string;
  evidenceGrade: EvidenceGrade;
  confidence: number;
  lagHours?: number;
}

export interface MindBodyMismatch {
  id: string;
  subjectiveNarrative: string;
  objectiveSignal: string;
  hypothesis: string;
  confidence: number;
  disputedByUser: boolean;
}

export interface DualChannelIntervention {
  id: string;
  channel: "psychological" | "physiological" | "combined";
  title: string;
  targetNodeId: string;
  actionDescription: string;
  predictedSomaticDelta: string;
  predictedPsychoDelta: string;
  evidenceGrade: EvidenceGrade;
}

export interface ClinicalAuditEntry {
  id: string;
  date: string;
  institution: string;
  department: string;
  diagnosis: string;
  evidenceAtTime: string[];
  prescriptionOrPlan: string;
  longitudinalStatus: "aligned" | "diverging_needs_review" | "resolved";
  divergenceNote?: string;
}

export interface TwinCheckpoint {
  id: string;
  timestamp: string;
  title: string;
  snapshotVersion: string;
  immutableHash: string;
  stateSummary: Record<DomainLayer, Record<string, number | string>>;
  clinicalRecords: ClinicalAuditEntry[];
  isSimulatedPersonaAllowed: boolean;
}

export interface DirectorCommand {
  cameraPreset: "full" | "shoulder" | "brain" | "heart" | "visceral" | "ghost_compare" | "region";
  activeXRayLayer: XRayLayer;
  highlightRegionIds: string[];
  toggleGhostCheckpointId?: string | null;
}

export interface OrchestratorResponse {
  assistantReply: string;
  directorCommand: DirectorCommand;
  updatedNodes: PsychosomaticNode[];
  updatedEdges: CausalEdge[];
  mismatches: MindBodyMismatch[];
  interventions: DualChannelIntervention[];
}
