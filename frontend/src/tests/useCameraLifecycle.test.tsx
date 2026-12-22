import { act, render } from "@testing-library/react";
import { type MockInstance, afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { type UseCameraReturn, useCamera } from "@/hooks/useCamera";

/** Stream falso com uma track cujo `stop` é observável. */
function fakeStream(): { stream: MediaStream; stopTrack: ReturnType<typeof vi.fn> } {
  const stopTrack = vi.fn();
  const stream = { getTracks: () => [{ stop: stopTrack }] } as unknown as MediaStream;
  return { stream, stopTrack };
}

/** getUserMedia que só resolve quando o teste mandar. */
function pendingGetUserMedia(): (stream: MediaStream) => Promise<void> {
  let resolve!: (stream: MediaStream) => void;
  const promise = new Promise<MediaStream>((res) => {
    resolve = res;
  });
  Object.defineProperty(globalThis.navigator, "mediaDevices", {
    writable: true,
    value: { getUserMedia: vi.fn(() => promise) },
  });
  return async (stream) => {
    resolve(stream);
    await promise;
  };
}

/** Monta o hook com um <video> de verdade (jsdom) ligado ao videoRef. */
function mountCamera(): { camera: () => UseCameraReturn; unmount: () => void } {
  let current: UseCameraReturn | null = null;
  function Harness(): React.JSX.Element {
    const cam = useCamera();
    current = cam;
    return <video ref={cam.videoRef} />;
  }
  const { unmount } = render(<Harness />);
  return {
    camera: () => {
      if (current === null) throw new Error("hook não montado");
      return current;
    },
    unmount,
  };
}

describe("useCamera: ciclo de vida do stream", () => {
  let play: MockInstance<HTMLMediaElement["play"]>;

  beforeEach(() => {
    play = vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue(undefined);
  });

  afterEach(() => {
    play.mockRestore();
  });

  it("caminho normal: liga a câmera e não para a track", async () => {
    const { stream, stopTrack } = fakeStream();
    Object.defineProperty(globalThis.navigator, "mediaDevices", {
      writable: true,
      value: { getUserMedia: vi.fn().mockResolvedValue(stream) },
    });
    const { camera } = mountCamera();

    await act(async () => {
      await camera().start();
    });

    expect(camera().active).toBe(true);
    expect(stopTrack).not.toHaveBeenCalled();
  });

  it("stream que chega depois do desmonte tem as tracks paradas na hora", async () => {
    const deliver = pendingGetUserMedia();
    const { stream, stopTrack } = fakeStream();
    const { camera, unmount } = mountCamera();

    let starting: Promise<void> = Promise.resolve();
    act(() => {
      starting = camera().start();
    });
    unmount(); // troca de aba enquanto a permissão era pedida

    await deliver(stream);
    await starting;

    expect(stopTrack).toHaveBeenCalled();
    expect(play).not.toHaveBeenCalled();
  });

  it("stream que chega depois do stop() tem as tracks paradas e a câmera fica inativa", async () => {
    const deliver = pendingGetUserMedia();
    const { stream, stopTrack } = fakeStream();
    const { camera } = mountCamera();

    let starting: Promise<void> = Promise.resolve();
    act(() => {
      starting = camera().start();
    });
    act(() => {
      camera().stop();
    });

    await act(async () => {
      await deliver(stream);
      await starting;
    });

    expect(stopTrack).toHaveBeenCalled();
    expect(camera().active).toBe(false);
    expect(camera().error).toBeNull();
  });

  it("video.play() falhando: para as tracks, solta o stream e mostra o erro", async () => {
    play.mockRejectedValue(new Error("Reprodução bloqueada"));
    const { stream, stopTrack } = fakeStream();
    Object.defineProperty(globalThis.navigator, "mediaDevices", {
      writable: true,
      value: { getUserMedia: vi.fn().mockResolvedValue(stream) },
    });
    const { camera } = mountCamera();

    await act(async () => {
      await camera().start();
    });

    expect(stopTrack).toHaveBeenCalled();
    expect(camera().videoRef.current?.srcObject ?? null).toBeNull();
    expect(camera().active).toBe(false);
    expect(camera().error).toBe("Não foi possível exibir o vídeo da câmera.");
  });
});
