/**
 * Tipos TypeScript que espelham os schemas Pydantic do backend FaceVision.
 * Mantidos em sincronia com backend/models/schemas.py
 */

// ── Compartilhados ────────────────────────────────────────────────────────────

/** Corpo das rotas de análise (ImagePayload em models/schemas.py). */
export interface ImagePayload {
  /** Imagem em Base64, com ou sem prefixo data URL. */
  image: string;
  /**
   * O cliente exibe a imagem anotada espelhada (modo selfie): o backend inverte os rótulos
   * para ficarem legíveis depois do espelhamento. Caixas, coordenadas e pose não mudam.
   * Padrão no backend: false.
   */
  mirrored?: boolean;
}

/** Corpo de /api/recognition/recognize (RecognizePayload em models/schemas.py). */
export interface RecognizePayload extends ImagePayload {
  /** Tolerância de comparação, de 0.1 a 1.0. Padrão no backend: 0.6. */
  tolerance?: number;
}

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
  /**
   * Tamanho relativo (heurística, não é probabilidade): área do rosto ÷ 8% da área do
   * quadro, limitada a 0,5–1,0. O Haar Cascade não dá confiança; o nome do campo foi
   * mantido por compatibilidade. Exibir como "Tamanho relativo".
   */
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
  /**
   * Similaridade = 1 − distância euclidiana entre os embeddings (rosto da imagem × cadastro
   * mais próximo). Não é probabilidade de a identificação estar correta. Nome do campo
   * mantido por compatibilidade. Exibir como "Similaridade".
   */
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

/**
 * Pose da cabeça no referencial da pessoa filmada (imagem não espelhada), em graus:
 * pitch > 0 = olhando para cima; yaw > 0 = virado para a direita DA PESSOA;
 * roll > 0 = giro horário na imagem.
 */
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
  /**
   * Motivo de os landmarks estarem indisponíveis (dlib ausente, modelo ausente ou falha ao
   * carregar), em português e sem caminhos locais; `null` quando disponíveis.
   */
  landmarks_status: string | null;
  faces: TrackedFace[];
  annotated_image: string;
}

// ── Expressions ──────────────────────────────────────────────────────────────

export interface ExpressionResult {
  expression: string;
  /**
   * `method === "deepface"`: scores de saída do modelo por expressão (0–1), não são
   * probabilidades calibradas. Exibir em decimal, sem "%".
   * `method === "heuristic"`: valores fixos escolhidos por brilho e contraste, uma estimativa
   * aproximada; não são probabilidades nem medida estatística.
   */
  scores: Record<string, number>;
  /** Score da expressão dominante, com o mesmo significado de `scores` (não é confiança). */
  confidence: number;
  /** `"deepface"` ou `"heuristic"`. */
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
