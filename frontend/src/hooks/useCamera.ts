/**
 * Hook para acesso à webcam e captura de frames como Base64.
 *
 * Ciclo de vida: cada `start()` abre uma "geração"; `stop()` e o desmonte a encerram. Se o
 * `getUserMedia` resolver depois disso (ex.: troca de aba enquanto o navegador pedia
 * permissão), o stream que chegou é parado na hora, para a câmera não ficar ligada sem
 * ninguém usando. O mesmo vale quando `video.play()` falha.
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

/** Para todas as tracks. Sem `instanceof MediaStream`: a classe não existe no jsdom. */
function stopTracks(stream: Pick<MediaStream, "getTracks">): void {
  stream.getTracks().forEach((track) => {
    track.stop();
  });
}

export function useCamera(): UseCameraReturn {
  const videoRef = useRef<HTMLVideoElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [active, setActive] = useState(false);
  const [error, setError] = useState<string | null>(null);
  /** Avança a cada start/stop/desmonte; um start só vale enquanto a geração for a dele. */
  const generation = useRef(0);

  const start = useCallback(async (): Promise<void> => {
    generation.current += 1;
    const gen = generation.current;
    setError(null);

    let stream: MediaStream | null = null;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        video: { width: 640, height: 480, facingMode: "user" },
        audio: false,
      });

      const video = videoRef.current;
      if (gen !== generation.current || !video) {
        // Parado ou desmontado enquanto a permissão era pedida: ninguém vai usar o stream.
        stopTracks(stream);
        return;
      }

      video.srcObject = stream;
      await video.play();

      if (gen !== generation.current) {
        stopTracks(stream);
        if (video.srcObject === stream) video.srcObject = null;
        return;
      }
      setActive(true);
    } catch (err) {
      if (stream) {
        // play() falhou (ou foi interrompido): o stream não pode ficar ligado.
        stopTracks(stream);
        const video = videoRef.current;
        if (video?.srcObject === stream) video.srcObject = null;
      }
      if (gen !== generation.current) return;
      setActive(false);
      setError(err instanceof Error ? err.message : "Sem acesso à câmera");
    }
  }, []);

  const stop = useCallback((): void => {
    generation.current += 1;
    const video = videoRef.current;
    const source = video?.srcObject;

    if (video && source && "getTracks" in source) {
      stopTracks(source);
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
