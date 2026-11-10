/**
 * Componente de visualização da webcam com overlay de resultados anotados.
 */

interface Props {
  videoRef: React.RefObject<HTMLVideoElement>;
  canvasRef: React.RefObject<HTMLCanvasElement>;
  active: boolean;
  error: string | null;
  annotatedImage?: string | null | undefined;
  onStart: () => void;
  onStop: () => void;
}

export function CameraFeed({
  videoRef,
  canvasRef,
  active,
  error,
  annotatedImage,
  onStart,
  onStop,
}: Props): React.JSX.Element {
  return (
    <div className="camera-wrap">
      <div className="camera-viewport">
        {!active && !error && (
          <div className="camera-placeholder">
            <div className="cam-icon">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
                <path d="M15 10l4.553-2.069A1 1 0 0121 8.82v6.362a1 1 0 01-1.447.894L15 14M3 8a2 2 0 012-2h10a2 2 0 012 2v8a2 2 0 01-2 2H5a2 2 0 01-2-2V8z" />
              </svg>
            </div>
            <p>Câmera inativa</p>
          </div>
        )}

        {error && (
          <div className="camera-error">
            <span className="error-icon">⚠</span>
            <p>{error}</p>
          </div>
        )}

        <video
          ref={videoRef}
          className={`camera-video ${active ? "visible" : ""}`}
          muted
          playsInline
        />
        <canvas ref={canvasRef} style={{ display: "none" }} />

        {annotatedImage && active && (
          <img
            className="annotated-overlay"
            src={`data:image/jpeg;base64,${annotatedImage}`}
            alt="Resultado anotado"
          />
        )}

        {active && (
          <>
            <div className="scanline" />
            <div className="corner tl" />
            <div className="corner tr" />
            <div className="corner bl" />
            <div className="corner br" />
          </>
        )}
      </div>

      <div className="camera-controls">
        {!active ? (
          <button className="btn-primary" onClick={onStart} type="button">
            <span className="btn-icon">◉</span> Iniciar Câmera
          </button>
        ) : (
          <button className="btn-danger" onClick={onStop} type="button">
            <span className="btn-icon">◼</span> Parar
          </button>
        )}
      </div>
    </div>
  );
}
