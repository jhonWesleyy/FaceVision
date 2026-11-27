/**
 * Página de detecção de rostos com bounding boxes.
 */

import { useState } from "react";
import { CameraFeed } from "@/components/CameraFeed";
import { ResultPanel } from "@/components/ResultPanel";
import { useAnalysis } from "@/hooks/useAnalysis";
import { useCamera } from "@/hooks/useCamera";
import { useInterval } from "@/hooks/useInterval";
import { api } from "@/services/api";
import type { DetectionResult } from "@/types/api";
import { formatDecimal } from "@/utils/format";

const SIZE_HINT =
  "Heurística: área do rosto em relação ao quadro. Não é probabilidade nem confiabilidade.";

export function DetectionPage(): React.JSX.Element {
  const { videoRef, canvasRef, active, error, start, stop, capture } = useCamera();
  const { result, loading, error: apiError, run, cancel, reset } = useAnalysis<DetectionResult>();
  const [autoMode, setAutoMode] = useState(false);

  const analyze = (fromInterval = false): Promise<void> =>
    run(
      () => {
        const img = capture();
        return img ? api.detectFaces(img) : null;
      },
      { fromInterval },
    );

  useInterval(() => void analyze(true), autoMode && active ? 800 : null);

  const handleStop = (): void => {
    stop();
    reset();
  };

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
          onStop={handleStop}
        />

        <div className="page-actions">
          <button
            className="btn-secondary"
            onClick={() => void analyze()}
            disabled={!active || loading}
            type="button"
          >
            {loading ? "Analisando..." : "📸 Capturar"}
          </button>
          <button
            className={`btn-toggle ${autoMode ? "active" : ""}`}
            onClick={toggleAuto}
            disabled={!active}
            type="button"
          >
            {autoMode ? "⏸ Pausar Auto" : "▶ Modo Contínuo"}
          </button>
        </div>
      </div>

      <div className="page-right">
        <ResultPanel
          title="Detecção de Rostos"
          loading={loading && !result}
          error={apiError}
          stats={
            result
              ? [
                  { label: "Rostos", value: result.face_count },
                  { label: "Tempo", value: `${String(result.processing_time_ms)}ms` },
                ]
              : []
          }
        >
          {result?.faces.length === 0 && <p className="no-result">Nenhum rosto detectado.</p>}

          {result?.faces.map((face, i) => (
            <div key={i} className="face-card">
              <div className="face-card-title">Rosto #{i + 1}</div>
              <div className="face-card-grid">
                <span>Posição</span>
                <span>
                  X:{face.x} Y:{face.y}
                </span>
                <span>Dimensão</span>
                <span>
                  {face.width}×{face.height}px
                </span>
                <span title={SIZE_HINT}>Tamanho relativo</span>
                <span title={SIZE_HINT}>
                  <div className="confidence-bar">
                    <div
                      className="confidence-fill"
                      style={{ width: `${String(face.confidence * 100)}%` }}
                    />
                    <span>{formatDecimal(face.confidence)}</span>
                  </div>
                </span>
              </div>
            </div>
          ))}
        </ResultPanel>
      </div>
    </div>
  );
}
