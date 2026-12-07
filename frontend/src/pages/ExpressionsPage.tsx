/**
 * Página de análise de expressões faciais.
 *
 * Com DeepFace mostra os scores do modelo por expressão em decimal (0–1), sem "%": são a saída
 * do modelo, não probabilidades calibradas. Com a heurística (valores fixos por brilho e
 * contraste) mostra só a expressão dominante marcada como estimativa aproximada, sem números
 * nem barras.
 */

import { useState } from "react";
import { CameraFeed } from "@/components/CameraFeed";
import { ResultPanel } from "@/components/ResultPanel";
import { useAnalysis } from "@/hooks/useAnalysis";
import { useCamera } from "@/hooks/useCamera";
import { useInterval } from "@/hooks/useInterval";
import { api } from "@/services/api";
import type { ExpressionsResponse } from "@/types/api";
import { formatDecimal } from "@/utils/format";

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
  const {
    result,
    loading,
    error: apiError,
    run,
    cancel,
    reset,
  } = useAnalysis<ExpressionsResponse>();
  const [autoMode, setAutoMode] = useState(false);

  const analyze = (fromInterval = false): Promise<void> =>
    run(
      () => {
        const img = capture();
        return img ? api.analyzeExpressions(img) : null;
      },
      { fromInterval },
    );

  useInterval(() => void analyze(true), autoMode && active ? 900 : null);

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
            {loading ? "Analisando..." : "😶 Analisar Expressão"}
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
                  {face.method === "heuristic" ? (
                    <span className="estimate-badge">estimativa aproximada</span>
                  ) : (
                    <div className="expression-confidence">
                      score do modelo: {formatDecimal(face.confidence)}
                    </div>
                  )}
                </div>
              </div>

              {face.method !== "heuristic" && (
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
                        <span className="expr-bar-pct">{formatDecimal(score)}</span>
                      </div>
                    ))}
                </div>
              )}
            </div>
          ))}

          {result?.faces.length === 0 && <p className="no-result">Nenhum rosto detectado.</p>}
        </ResultPanel>
      </div>
    </div>
  );
}
