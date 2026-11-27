/**
 * Página de rastreamento de landmarks faciais e estimativa de pose da cabeça.
 */

import { useState } from "react";
import { CameraFeed } from "@/components/CameraFeed";
import { ResultPanel } from "@/components/ResultPanel";
import { useAnalysis } from "@/hooks/useAnalysis";
import { useCamera } from "@/hooks/useCamera";
import { useInterval } from "@/hooks/useInterval";
import { api } from "@/services/api";
import type { TrackingResult } from "@/types/api";

const POSE_EMOJI: Record<string, string> = {
  Frente: "😐",
  "Virado para esquerda": "👈",
  "Virado para direita": "👉",
  "Olhando para cima": "☝️",
  "Olhando para baixo": "👇",
};

export function TrackingPage(): React.JSX.Element {
  const { videoRef, canvasRef, active, error, start, stop, capture } = useCamera();
  const { result, loading, error: apiError, run, cancel, reset } = useAnalysis<TrackingResult>();
  const [autoMode, setAutoMode] = useState(false);

  const analyze = (fromInterval = false): Promise<void> =>
    run(
      () => {
        const img = capture();
        return img ? api.getLandmarks(img) : null;
      },
      { fromInterval },
    );

  useInterval(() => void analyze(true), autoMode && active ? 700 : null);

  const toggleAuto = (): void => {
    // Desligar o contínuo descarta a resposta pendente.
    if (autoMode) cancel();
    setAutoMode((v) => !v);
  };

  return (
    <div className="page-layout">
      <div className="page-left">
        <CameraFeed
          videoRef={videoRef}
          canvasRef={canvasRef}
          active={active}
          error={error}
          annotatedImage={result?.annotated_image}
          onStart={() => void start()}
          onStop={() => {
            stop();
            reset();
          }}
        />

        <div className="page-actions">
          <button
            className="btn-secondary"
            onClick={() => void analyze()}
            disabled={!active || loading}
            type="button"
          >
            {loading ? "Analisando..." : "📍 Capturar Landmarks"}
          </button>
          <button
            className={`btn-toggle ${autoMode ? "active" : ""}`}
            onClick={toggleAuto}
            disabled={!active}
            type="button"
          >
            {autoMode ? "⏸ Pausar" : "▶ Contínuo"}
          </button>
        </div>
      </div>

      <div className="page-right">
        <ResultPanel
          title="Landmarks & Pose"
          loading={loading && !result}
          error={apiError}
          stats={
            result
              ? [
                  { label: "Rostos", value: result.faces.length },
                  { label: "Landmarks", value: result.landmarks_available ? "68 pts" : "N/D" },
                ]
              : []
          }
        >
          {/* Aviso discreto: o resultado do fallback (caixas dos rostos) continua abaixo. */}
          {result?.landmarks_status && (
            <p className="info-box" role="note">
              ℹ️ {result.landmarks_status}
            </p>
          )}

          {result?.faces.map((face, i) => (
            <div key={i} className="face-card">
              <div className="face-card-title">Rosto #{i + 1}</div>

              {face.head_pose && (
                <div className="pose-display">
                  <div className="pose-emoji">{POSE_EMOJI[face.head_pose.direction] ?? "🙂"}</div>
                  <div>
                    <div className="pose-label">{face.head_pose.direction}</div>
                    <div className="pose-angles">
                      <div className="angle-chip">
                        <span>Pitch</span>
                        <strong>{face.head_pose.pitch}°</strong>
                      </div>
                      <div className="angle-chip">
                        <span>Yaw</span>
                        <strong>{face.head_pose.yaw}°</strong>
                      </div>
                      <div className="angle-chip">
                        <span>Roll</span>
                        <strong>{face.head_pose.roll}°</strong>
                      </div>
                    </div>
                  </div>
                </div>
              )}

              {face.landmarks.length > 0 && (
                <p className="landmark-count">✓ {face.landmarks.length} pontos detectados</p>
              )}
            </div>
          ))}

          {result?.faces.length === 0 && <p className="no-result">Nenhum rosto detectado.</p>}
        </ResultPanel>
      </div>
    </div>
  );
}
