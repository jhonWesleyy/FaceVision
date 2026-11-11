/**
 * Lista de rostos registrados no banco com opção de remoção.
 *
 * Listar exige a chave de API: sem ela (ou com 401) a lista orienta a configurar a chave em
 * vez de dizer que não há rostos.
 */

import { useCallback, useEffect, useState } from "react";
import { ApiRequestError, api, isAuthError } from "@/services/api";

interface Props {
  refreshTrigger: number;
  /** Há chave configurada nesta sessão; mudar o valor recarrega a lista. */
  keyConfigured: boolean;
  /** Chamado quando o estado da chave pode ter mudado (ex.: 401 a descarta). */
  onAuthChange?: () => void;
}

const NEEDS_KEY_MESSAGE = "Configure a chave de API acima para ver os rostos registrados.";

export function FaceList({
  refreshTrigger,
  keyConfigured,
  onAuthChange,
}: Props): React.JSX.Element {
  const [faces, setFaces] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [deleting, setDeleting] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  /** Motivo de a lista não ter sido carregada (sem chave ou outro erro). */
  const [loadError, setLoadError] = useState<string | null>(null);

  const load = useCallback(async (): Promise<void> => {
    setLoading(true);
    setLoadError(null);
    try {
      const data = await api.listRegistered();
      setFaces(data.names);
    } catch (err) {
      setFaces([]);
      if (isAuthError(err)) {
        setLoadError(NEEDS_KEY_MESSAGE);
        if (err instanceof ApiRequestError && err.status === 401) onAuthChange?.();
      } else {
        setLoadError(err instanceof Error ? err.message : "Erro ao carregar a lista.");
      }
    } finally {
      setLoading(false);
    }
  }, [onAuthChange]);

  useEffect(() => {
    void load();
  }, [load, refreshTrigger, keyConfigured]);

  const handleDelete = async (name: string): Promise<void> => {
    setDeleting(name);
    setError(null);
    try {
      await api.deleteRegistered(name);
      setFaces((prev) => prev.filter((n) => n !== name));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao remover.");
      if (err instanceof ApiRequestError && err.status === 401) onAuthChange?.();
    } finally {
      setDeleting(null);
    }
  };

  if (loading) {
    return <div className="face-list-loading">Carregando...</div>;
  }

  return (
    <div className="face-list">
      <div className="face-list-header">
        <span className="face-list-title">Rostos Registrados</span>
        <span className="badge">{faces.length}</span>
      </div>

      {error && (
        <p className="field-error face-list-error" role="alert">
          {error}
        </p>
      )}

      {loadError !== null ? (
        <p className="info-box face-list-empty" role="status">
          {loadError}
        </p>
      ) : faces.length === 0 ? (
        <p className="face-list-empty">Nenhum rosto registrado ainda.</p>
      ) : (
        <ul>
          {faces.map((name) => (
            <li key={name} className="face-item">
              <div className="face-avatar" aria-hidden="true">
                {name[0]?.toUpperCase() ?? "?"}
              </div>
              <span className="face-name">{name}</span>
              <button
                className="btn-delete"
                onClick={() => void handleDelete(name)}
                disabled={deleting === name}
                type="button"
                aria-label={`Remover ${name}`}
              >
                {deleting === name ? "..." : "✕"}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
