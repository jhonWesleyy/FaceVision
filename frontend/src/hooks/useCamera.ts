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

const MSG_PERMISSAO = "Permissão para usar a câmera negada. Libere o acesso nas configurações do navegador.";
const MSG_SEM_CAMERA = "Nenhuma câmera encontrada neste dispositivo.";
const MSG_OCUPADA = "A câmera está em uso por outro aplicativo ou indisponível.";
const MSG_SEM_HTTPS = "Câmera indisponível: o navegador só libera a câmera em HTTPS ou em localhost.";
const MSG_REPRODUCAO = "Não foi possível exibir o vídeo da câmera.";
const MSG_GENERICA = "Sem acesso à câmera.";

/** Mensagem em português por `name` do erro do `getUserMedia` (o texto do navegador vem em inglês). */
const MENSAGENS_GET_USER_MEDIA: Readonly<Record<string, string>> = {
  NotAllowedError: MSG_PERMISSAO,
  SecurityError: MSG_PERMISSAO,
  NotFoundError: MSG_SEM_CAMERA,
  OverconstrainedError: MSG_SEM_CAMERA,
  NotReadableError: MSG_OCUPADA,
  AbortError: MSG_OCUPADA,
};

/**
 * Traduz o erro do `getUserMedia`. Lê o campo `name` sem `instanceof`: no jsdom o
 * `DOMException` não herda de `Error`. Nome desconhecido cai na mensagem genérica.
 */
function cameraErrorMessage(err: unknown): string {
  const name =
    typeof err === "object" && err !== null && "name" in err && typeof err.name === "string"
      ? err.name
      : "";
  return MENSAGENS_GET_USER_MEDIA[name] ?? MSG_GENERICA;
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

    // Fora de HTTPS/localhost o navegador nem expõe mediaDevices (ex.: celular pela rede local),
    // embora o lib.dom o declare sempre presente.
    const devices = navigator.mediaDevices as MediaDevices | undefined;
    if (!devices) {
      setActive(false);
      setError(MSG_SEM_HTTPS);
      return;
    }

    let stream: MediaStream | null = null;
    try {
      stream = await devices.getUserMedia({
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
      // Com stream na mão, quem falhou foi o play(), não a permissão.
      setError(stream ? MSG_REPRODUCAO : cameraErrorMessage(err));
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
