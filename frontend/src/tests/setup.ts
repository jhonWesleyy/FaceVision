import "@testing-library/jest-dom";
import { vi } from "vitest";

// Mock da API de câmera (não existe no jsdom)
Object.defineProperty(global.navigator, "mediaDevices", {
  writable: true,
  value: {
    getUserMedia: vi.fn().mockResolvedValue({
      getTracks: (): Array<{ stop: () => void }> => [{ stop: vi.fn() }],
    }),
  },
});

// Mock do fetch global
global.fetch = vi.fn();
