/**
 * Página de análise de expressões faciais com barras de probabilidade.
 */

import { useState } from "react";
import { CameraFeed } from "@/components/CameraFeed";
import { ResultPanel } from "@/components/ResultPanel";
import { useCamera } from "@/hooks/useCamera";
import { useInterval } from "@/hooks/useInterval";
import { api, uiErrorMessage } from "@/services/api";
import type { ExpressionsResponse } from "@/types/api";

const EXPRESSION_EMOJI: Record<string, string> = {
  Feliz: "😄",
  Triste: "😢",
  Raiva: "😡",
  Surpresa: "😲",
  Medo: "😨",
  Nojo: "🤢",
  Neutro: "😐",
};

const EXPRESSION_COLOR: Record<string, string> = {
  Feliz: "#00e676",
  Triste: "#42a5f5",
  Raiva: "#ef5350",
  Surpresa: "#ffee58",
  Medo: "#ab47bc",
  Nojo: "#66bb6a",
  Neutro: "#90a4ae",
};

export function ExpressionsPage(): React.JSX.Element {
  const { videoRef, canvasRef, active, error, start, stop, capture } = useCamera();
  const [result, setResult] = useState<ExpressionsResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [apiError, setApiError] = useState<string | null>(null);
  const [autoMode, setAutoMode] = useState(false);

  const analyze = async (fromInterval = false): Promise<void> => {
    const img = capture();
    if (!img) return;

    setLoading(true);
    setApiError(null);

    try {
      const data = await api.analyzeExpressions(img);
      setResult(data);
    } catch (err) {
      const message = uiErrorMessage(err, fromInterval);
      if (message !== null) setApiError(message);
    } finally {
      setLoading(false);
    }
  };

  useInterval(() => void analyze(true), autoMode && active ? 900 : null);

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
            {loading ? "Analisando..." : "😶 Analisar Expressão"}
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

        {result?.method_used && <p className="method-badge">🔬 {result.method_used}</p>}
      </div>

      <div className="page-right">
        <ResultPanel
          title="Expressões Faciais"
          loading={loading && !result}
          error={apiError}
          stats={result ? [{ label: "Rostos", value: result.faces.length }] : []}
        >
          {result?.faces.map((face, i) => (
            <div key={i} className="face-card">
              <div className="expression-hero">
                <span className="expression-big-emoji">
                  {EXPRESSION_EMOJI[face.expression] ?? "🙂"}
                </span>
                <div>
                  <div
                    className="expression-name"
                    style={{ color: EXPRESSION_COLOR[face.expression] }}
                  >
                    {face.expression}
                  </div>
                  <div className="expression-confidence">
                    {(face.confidence * 100).toFixed(1)}% confiança
                  </div>
                </div>
              </div>

              <div className="expression-bars">
                {Object.entries(face.scores)
                  .sort(([, a], [, b]) => b - a)
                  .map(([expr, score]) => (
                    <div key={expr} className="expr-bar-row">
                      <span className="expr-bar-label">
                        {EXPRESSION_EMOJI[expr] ?? "🙂"} {expr}
                      </span>
                      <div className="expr-bar-track">
                        <div
                          className="expr-bar-fill"
                          style={{
                            width: `${String(score * 100)}%`,
                            background: EXPRESSION_COLOR[expr] ?? "#666",
                          }}
                        />
                      </div>
                      <span className="expr-bar-pct">{(score * 100).toFixed(0)}%</span>
                    </div>
                  ))}
              </div>
            </div>
          ))}

          {result?.faces.length === 0 && <p className="no-result">Nenhum rosto detectado.</p>}
        </ResultPanel>
      </div>
    </div>
  );
}
