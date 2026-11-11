/**
 * Página de reconhecimento facial com cadastro e identificação de pessoas.
 */

import { useCallback, useEffect, useState } from "react";
import { ApiKeyField } from "@/components/ApiKeyField";
import { CameraFeed } from "@/components/CameraFeed";
import { FaceList } from "@/components/FaceList";
import { RegisterModal } from "@/components/RegisterModal";
import { ResultPanel } from "@/components/ResultPanel";
import { useCamera } from "@/hooks/useCamera";
import { useInterval } from "@/hooks/useInterval";
import { ApiRequestError, api, hasApiKey, uiErrorMessage } from "@/services/api";
import type { RecognizeResult } from "@/types/api";

export function RecognitionPage(): React.JSX.Element {
  const { videoRef, canvasRef, active, error, start, stop, capture } = useCamera();
  const [result, setResult] = useState<RecognizeResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [apiError, setApiError] = useState<string | null>(null);
  const [autoMode, setAutoMode] = useState(false);
  const [showModal, setShowModal] = useState(false);
  const [lastCapture, setLastCapture] = useState<string | null>(null);
  const [refreshList, setRefreshList] = useState(0);
  const [tolerance, setTolerance] = useState(0.6);
  const [keyConfigured, setKeyConfigured] = useState(hasApiKey);

  /** Relê a sessão: um 401 descarta a chave salva. */
  const refreshKeyState = useCallback((): void => {
    setKeyConfigured(hasApiKey());
  }, []);

  // Sem chave não há como reconhecer: desliga o modo contínuo (ex.: um 401 a descartou).
  useEffect(() => {
    if (!keyConfigured) setAutoMode(false);
  }, [keyConfigured]);

  const analyze = async (fromInterval = false): Promise<void> => {
    const img = capture();
    if (!img) return;

    setLoading(true);
    setApiError(null);

    try {
      const data = await api.recognizeFaces(img, tolerance);
      setResult(data);
    } catch (err) {
      const message = uiErrorMessage(err, fromInterval);
      if (message !== null) setApiError(message);
      if (err instanceof ApiRequestError && err.status === 401) refreshKeyState();
    } finally {
      setLoading(false);
    }
  };

  const handleCapture = (): void => {
    const img = capture();
    if (img) setLastCapture(img);
    void analyze();
  };

  const handleOpenModal = (): void => {
    const img = capture();
    setLastCapture(img);
    setShowModal(true);
  };

  useInterval(() => void analyze(true), autoMode && active ? 1000 : null);

  return (
    <div className="page-layout">
      {showModal && (
        <RegisterModal
          capturedImage={lastCapture}
          onClose={() => {
            setShowModal(false);
          }}
          onSuccess={() => {
            setRefreshList((v) => v + 1);
          }}
          onAuthChange={refreshKeyState}
        />
      )}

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
            onClick={handleCapture}
            disabled={!active || loading || !keyConfigured}
            type="button"
          >
            {loading ? "Analisando..." : "🔍 Reconhecer"}
          </button>
          <button
            className="btn-primary"
            onClick={handleOpenModal}
            disabled={!active}
            type="button"
          >
            + Registrar
          </button>
          <button
            className={`btn-toggle ${autoMode ? "active" : ""}`}
            onClick={() => {
              setAutoMode((v) => !v);
            }}
            disabled={!active || !keyConfigured}
            type="button"
          >
            {autoMode ? "⏸ Pausar" : "▶ Contínuo"}
          </button>
        </div>

        {!keyConfigured && (
          <p className="info-box" role="status">
            Configure a chave de API acima para reconhecer.
          </p>
        )}

        <div className="tolerance-control">
          <label htmlFor="tolerance-range">
            Tolerância: <strong>{tolerance.toFixed(2)}</strong>
          </label>
          <input
            id="tolerance-range"
            type="range"
            min="0.3"
            max="0.9"
            step="0.05"
            value={tolerance}
            onChange={(e) => {
              setTolerance(parseFloat(e.target.value));
            }}
          />
          <span className="hint">Menor = mais restrito</span>
        </div>
      </div>

      <div className="page-right">
        <ResultPanel
          title="Reconhecimento"
          loading={loading && !result}
          error={apiError}
          stats={
            result
              ? [
                  { label: "Reconhecidos", value: result.recognized.length },
                  { label: "Desconhecidos", value: result.unknown_count },
                ]
              : []
          }
        >
          {result?.recognized.map((face, i) => (
            <div key={i} className="face-card recognized">
              <div className="face-card-title">✓ {face.name}</div>
              <div className="face-card-grid">
                <span>Confiança</span>
                <span>
                  <div className="confidence-bar green">
                    <div
                      className="confidence-fill"
                      style={{ width: `${String(face.confidence * 100)}%` }}
                    />
                    <span>{(face.confidence * 100).toFixed(0)}%</span>
                  </div>
                </span>
              </div>
            </div>
          ))}

          {(result?.unknown_count ?? 0) > 0 && (
            <div className="face-card unknown">
              <div className="face-card-title">⚠ {result?.unknown_count} desconhecido(s)</div>
            </div>
          )}

          {result?.recognized.length === 0 && result.unknown_count === 0 && (
            <p className="no-result">Nenhum rosto encontrado.</p>
          )}
        </ResultPanel>

        <ApiKeyField configured={keyConfigured} onChange={setKeyConfigured} />

        <FaceList
          refreshTrigger={refreshList}
          keyConfigured={keyConfigured}
          onAuthChange={refreshKeyState}
        />
      </div>
    </div>
  );
}
