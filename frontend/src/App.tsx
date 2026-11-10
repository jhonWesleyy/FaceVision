/**
 * Componente raiz do FaceVision — roteamento entre as 4 abas.
 */

import { useState } from "react";
import { DetectionPage } from "@/pages/DetectionPage";
import { ExpressionsPage } from "@/pages/ExpressionsPage";
import { RecognitionPage } from "@/pages/RecognitionPage";
import { TrackingPage } from "@/pages/TrackingPage";

type TabId = "detection" | "recognition" | "tracking" | "expressions";

interface Tab {
  id: TabId;
  label: string;
  icon: string;
  desc: string;
}

const TABS: Tab[] = [
  { id: "detection", label: "Detecção", icon: "⬜", desc: "Bounding boxes" },
  { id: "recognition", label: "Reconhecimento", icon: "🪪", desc: "Identificação" },
  { id: "tracking", label: "Landmarks", icon: "📍", desc: "Pose & 68 pts" },
  { id: "expressions", label: "Expressões", icon: "😶", desc: "Emoções" },
];

const PAGE: Record<TabId, React.JSX.Element> = {
  detection: <DetectionPage />,
  recognition: <RecognitionPage />,
  tracking: <TrackingPage />,
  expressions: <ExpressionsPage />,
};

export default function App(): React.JSX.Element {
  const [activeTab, setActiveTab] = useState<TabId>("detection");
  const currentTab = TABS.find((t) => t.id === activeTab);

  return (
    <div className="app">
      <header className="app-header">
        <div className="app-brand">
          <div className="brand-mark">◈</div>
          <div>
            <h1>FaceVision</h1>
            <p>Reconhecimento Facial em Tempo Real</p>
          </div>
        </div>

        <nav className="app-nav" aria-label="Módulos">
          {TABS.map((tab) => (
            <button
              key={tab.id}
              className={`nav-tab ${activeTab === tab.id ? "active" : ""}`}
              onClick={() => {
                setActiveTab(tab.id);
              }}
              type="button"
              aria-current={activeTab === tab.id ? "page" : undefined}
            >
              <span className="nav-icon" aria-hidden="true">
                {tab.icon}
              </span>
              <span className="nav-label">{tab.label}</span>
              <span className="nav-desc">{tab.desc}</span>
            </button>
          ))}
        </nav>
      </header>

      <main className="app-main">
        <div className="page-header">
          <h2>
            {currentTab?.icon} {currentTab?.label}
          </h2>
        </div>
        {PAGE[activeTab]}
      </main>

      <footer className="app-footer">
        FastAPI + OpenCV + face_recognition + React + TypeScript · FaceVision v1.0
      </footer>
    </div>
  );
}
