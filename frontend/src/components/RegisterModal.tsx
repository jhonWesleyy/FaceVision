/**
 * Modal para registrar um novo rosto no banco de embeddings.
 */

import { useState } from "react";
import { ApiKeyField } from "@/components/ApiKeyField";
import { ApiRequestError, api, hasApiKey } from "@/services/api";

interface Props {
  capturedImage: string | null;
  onClose: () => void;
  onSuccess: (name: string) => void;
  /** Chamado quando o estado da chave pode ter mudado (ex.: 401 a descarta). */
  onAuthChange?: () => void;
}

export function RegisterModal({
  capturedImage,
  onClose,
  onSuccess,
  onAuthChange,
}: Props): React.JSX.Element {
  const [name, setName] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [keyConfigured, setKeyConfigured] = useState(hasApiKey);

  /** Salvar ou apagar a chave aqui também atualiza o campo da página. */
  const handleKeyChange = (configured: boolean): void => {
    setKeyConfigured(configured);
    setError(null);
    onAuthChange?.();
  };

  const handleRegister = async (): Promise<void> => {
    if (!name.trim()) {
      setError("Informe um nome.");
      return;
    }
    if (!capturedImage) {
      setError("Capture uma imagem primeiro.");
      return;
    }

    setLoading(true);
    setError(null);

    try {
      await api.registerFace(capturedImage, name.trim());
      onSuccess(name.trim());
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao registrar.");
      if (err instanceof ApiRequestError && err.status === 401) {
        setKeyConfigured(hasApiKey());
        onAuthChange?.();
      }
    } finally {
      setLoading(false);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>): void => {
    if (e.key === "Enter") void handleRegister();
  };

  return (
    <div className="modal-backdrop" onClick={onClose} role="presentation">
      <div
        className="modal"
        onClick={(e) => {
          e.stopPropagation();
        }}
        role="dialog"
        aria-modal="true"
        aria-labelledby="modal-title"
      >
        <div className="modal-header">
          <h3 id="modal-title">Registrar Rosto</h3>
          <button className="modal-close" onClick={onClose} type="button" aria-label="Fechar">
            ✕
          </button>
        </div>

        <div className="modal-body">
          {capturedImage && (
            <img className="modal-preview" src={capturedImage} alt="Preview do rosto" />
          )}

          <div className="field">
            <label htmlFor="register-name">Nome da pessoa</label>
            <input
              id="register-name"
              autoFocus
              type="text"
              placeholder="Ex: João Silva"
              value={name}
              onChange={(e) => {
                setName(e.target.value);
              }}
              onKeyDown={handleKeyDown}
            />
          </div>

          {!keyConfigured && (
            <>
              <p className="info-box">
                Configure a chave de API para cadastrar: cole a FACEVISION_API_KEY do servidor e
                salve.
              </p>
              <ApiKeyField configured={false} onChange={handleKeyChange} />
            </>
          )}

          {error && (
            <p className="field-error" role="alert">
              {error}
            </p>
          )}
        </div>

        <div className="modal-footer">
          <button className="btn-ghost" onClick={onClose} type="button">
            Cancelar
          </button>
          <button
            className="btn-primary"
            onClick={() => void handleRegister()}
            disabled={loading || !keyConfigured}
            title={keyConfigured ? undefined : "Salve a chave de API primeiro"}
            type="button"
          >
            {loading ? "Registrando..." : "Registrar"}
          </button>
        </div>
      </div>
    </div>
  );
}
