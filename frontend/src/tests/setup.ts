import "@testing-library/jest-dom/vitest";
import { vi } from "vitest";

// Mock da API de câmera (não existe no jsdom)
Object.defineProperty(globalThis.navigator, "mediaDevices", {
  writable: true,
  value: {
    getUserMedia: vi.fn().mockResolvedValue({
      getTracks: (): { stop: () => void }[] => [{ stop: vi.fn() }],
    }),
  },
});

// Mock do fetch global
globalThis.fetch = vi.fn();
