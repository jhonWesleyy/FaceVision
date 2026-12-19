/**
 * Campo para informar, trocar e apagar a chave de API usada nas operações de escrita.
 *
 * A chave fica só em `sessionStorage` (some ao fechar a aba). Depois de salva, a interface
 * indica apenas que há uma chave configurada, sem exibir o valor.
 */

import { useId, useState } from "react";
import { clearApiKey, hasApiKey, setApiKey } from "@/services/api";

interface Props {
  /** Se há chave configurada nesta sessão (estado mantido pela página). */
  configured: boolean;
  /** Chamado após salvar ou apagar, com o novo estado. */
  onChange: (configured: boolean) => void;
}

export function ApiKeyField({ configured, onChange }: Props): React.JSX.Element {
  const [value, setValue] = useState("");
  const [editing, setEditing] = useState(false);
  // Único por instância: o modal de cadastro pode exibir um segundo campo junto ao da página.
  const inputId = useId();

  const showInput = !configured || editing;

  const handleSave = (): void => {
    setApiKey(value);
    setValue("");
    setEditing(false);
    onChange(hasApiKey());
  };

  const handleClear = (): void => {
    clearApiKey();
    setValue("");
    setEditing(false);
    onChange(false);
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>): void => {
    if (e.key === "Enter" && value.trim() !== "") handleSave();
  };

  return (
    <div className="api-key">
      {showInput ? (
        <div className="field">
          <label htmlFor={inputId}>Chave de API</label>
          <div className="api-key-row">
            <input
              id={inputId}
              type="password"
              autoComplete="off"
              spellCheck={false}
              placeholder="FACEVISION_API_KEY do servidor"
              value={value}
              onChange={(e) => {
                setValue(e.target.value);
              }}
              onKeyDown={handleKeyDown}
            />
            <button
              className="btn-primary"
              onClick={handleSave}
              disabled={value.trim() === ""}
              type="button"
            >
              Salvar chave
            </button>
            {editing && (
              <button
                className="btn-ghost"
                onClick={() => {
                  setValue("");
                  setEditing(false);
                }}
                type="button"
              >
                Cancelar
              </button>
            )}
          </div>
          {!configured && (
            <span className="hint">
              Necessária para listar, reconhecer, cadastrar ou remover rostos. Fica só nesta aba
              (sessionStorage).
            </span>
          )}
        </div>
      ) : (
        <div className="api-key-row">
          <span className="api-key-status">🔑 Chave configurada</span>
          <button
            className="btn-ghost"
            onClick={() => {
              setEditing(true);
            }}
            type="button"
          >
            Trocar chave
          </button>
          <button className="btn-danger" onClick={handleClear} type="button">
            Apagar chave
          </button>
        </div>
      )}
    </div>
  );
}
