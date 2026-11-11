/**
 * Página de rastreamento de landmarks faciais e estimativa de pose da cabeça.
 */

import { useState } from "react";
import { CameraFeed } from "@/components/CameraFeed";
import { ResultPanel } from "@/components/ResultPanel";
import { useCamera } from "@/hooks/useCamera";
import { useInterval } from "@/hooks/useInterval";
import { api, uiErrorMessage } from "@/services/api";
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
  const [result, setResult] = useState<TrackingResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [apiError, setApiError] = useState<string | null>(null);
  const [autoMode, setAutoMode] = useState(false);

  const analyze = async (fromInterval = false): Promise<void> => {
    const img = capture();
    if (!img) return;

    setLoading(true);
    setApiError(null);

    try {
      const data = await api.getLandmarks(img);
      setResult(data);
    } catch (err) {
      const message = uiErrorMessage(err, fromInterval);
      if (message !== null) setApiError(message);
    } finally {
      setLoading(false);
    }
  };

  useInterval(() => void analyze(true), autoMode && active ? 700 : null);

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
            setResult(null);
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
            onClick={() => {
              setAutoMode((v) => !v);
            }}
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
          {!result?.landmarks_available && result && (
            <div className="info-box">
              ℹ️ Instale <code>dlib</code> e baixe o modelo{" "}
              <code>shape_predictor_68_face_landmarks.dat</code> para landmarks completos.
            </div>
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
