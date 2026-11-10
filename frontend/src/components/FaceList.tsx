/**
 * Lista de rostos registrados no banco com opção de remoção.
 */

import { useCallback, useEffect, useState } from "react";
import { ApiRequestError, api } from "@/services/api";

interface Props {
  refreshTrigger: number;
  /** Chamado quando o estado da chave pode ter mudado (ex.: 401 a descarta). */
  onAuthChange?: () => void;
}

export function FaceList({ refreshTrigger, onAuthChange }: Props): React.JSX.Element {
  const [faces, setFaces] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [deleting, setDeleting] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async (): Promise<void> => {
    setLoading(true);
    try {
      const data = await api.listRegistered();
      setFaces(data.names);
    } catch {
      setFaces([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load, refreshTrigger]);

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

      {faces.length === 0 ? (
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
