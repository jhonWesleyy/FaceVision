/**
 * Tipos TypeScript que espelham os schemas Pydantic do backend FaceVision.
 * Mantidos em sincronia com backend/models/schemas.py
 */

// ── Compartilhados ────────────────────────────────────────────────────────────

export interface BoundingBox {
  top: number;
  right: number;
  bottom: number;
  left: number;
}

// ── Detection ────────────────────────────────────────────────────────────────

export interface FaceBox {
  x: number;
  y: number;
  width: number;
  height: number;
  confidence: number;
}

export interface DetectionResult {
  faces: FaceBox[];
  face_count: number;
  processing_time_ms: number;
  annotated_image: string;
}

// ── Recognition ──────────────────────────────────────────────────────────────

export interface RecognizedFace {
  name: string;
  confidence: number;
  location: BoundingBox;
}

export interface RecognizeResult {
  recognized: RecognizedFace[];
  unknown_count: number;
  annotated_image: string;
}

export interface RegisterResult {
  success: boolean;
  message: string;
  /**
   * Nome como foi gravado: o backend aplica strip + NFC e recusa (422) nome vazio,
   * com "/" ou com caracteres de controle (RegisterPayload em models/schemas.py).
   */
  name: string;
}

export interface RegisteredList {
  names: string[];
  total: number;
}

export interface DeleteResult {
  success: boolean;
  message: string;
}

// ── Tracking ─────────────────────────────────────────────────────────────────

export interface LandmarkPoint {
  x: number;
  y: number;
}

export interface HeadPose {
  pitch: number;
  yaw: number;
  roll: number;
  direction: string;
}

export interface TrackedFace {
  landmarks: LandmarkPoint[];
  head_pose: HeadPose | null;
  box: BoundingBox;
}

export interface TrackingResult {
  landmarks_available: boolean;
  faces: TrackedFace[];
  annotated_image: string;
}

// ── Expressions ──────────────────────────────────────────────────────────────

export interface ExpressionResult {
  expression: string;
  scores: Record<string, number>;
  confidence: number;
  method: string;
  face_box: BoundingBox;
}

export interface ExpressionsResponse {
  faces: ExpressionResult[];
  annotated_image: string;
  method_used: string;
}

// ── Health ───────────────────────────────────────────────────────────────────

export interface HealthResponse {
  status: string;
  version: string;
}
