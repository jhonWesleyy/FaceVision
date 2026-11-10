/**
 * Hook para acesso à webcam e captura de frames como Base64.
 */

import { useCallback, useEffect, useRef, useState } from "react";

export interface UseCameraReturn {
  videoRef: React.RefObject<HTMLVideoElement>;
  canvasRef: React.RefObject<HTMLCanvasElement>;
  active: boolean;
  error: string | null;
  start: () => Promise<void>;
  stop: () => void;
  capture: (quality?: number) => string | null;
}

export function useCamera(): UseCameraReturn {
  const videoRef = useRef<HTMLVideoElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [active, setActive] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const start = useCallback(async (): Promise<void> => {
    setError(null);

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { width: 640, height: 480, facingMode: "user" },
        audio: false,
      });

      const video = videoRef.current;
      if (!video) return;

      video.srcObject = stream;
      await video.play();
      setActive(true);
    } catch (err) {
      const message = err instanceof Error ? err.message : "Sem acesso à câmera";
      setError(message);
    }
  }, []);

  const stop = useCallback((): void => {
    const video = videoRef.current;
    const source = video?.srcObject;

    // Sem `instanceof MediaStream`: a classe não existe em todos os ambientes (ex.: jsdom).
    if (video && source && "getTracks" in source) {
      source.getTracks().forEach((track) => {
        track.stop();
      });
      video.srcObject = null;
    }

    setActive(false);
  }, []);

  const capture = useCallback(
    (quality = 0.85): string | null => {
      const video = videoRef.current;
      const canvas = canvasRef.current;

      if (!video || !canvas || !active) return null;

      canvas.width = video.videoWidth;
      canvas.height = video.videoHeight;

      const ctx = canvas.getContext("2d");
      if (!ctx) return null;

      ctx.drawImage(video, 0, 0);
      return canvas.toDataURL("image/jpeg", quality);
    },
    [active],
  );

  // Cleanup ao desmontar
  useEffect(() => stop, [stop]);

  return { videoRef, canvasRef, active, error, start, stop, capture };
}
