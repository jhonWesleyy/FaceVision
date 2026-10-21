/**
 * Painel lateral de resultados com stats, loading e erros.
 */

interface Stat {
  label: string;
  value: string | number;
}

interface Props {
  title: string;
  loading?: boolean;
  error?: string | null;
  stats?: Stat[];
  children?: React.ReactNode;
}

export function ResultPanel({
  title,
  loading = false,
  error = null,
  stats,
  children,
}: Props): React.JSX.Element {
  return (
    <div className="result-panel">
      <div className="result-header">
        <h3>{title}</h3>
        {loading && <span className="pulse-dot" />}
      </div>

      {stats && stats.length > 0 && (
        <div className="result-stats">
          {stats.map((s) => (
            <div key={s.label} className="stat-chip">
              <span className="stat-label">{s.label}</span>
              <span className="stat-value">{s.value}</span>
            </div>
          ))}
        </div>
      )}

      {error && (
        <div className="result-error">
          <span>⚠ {error}</span>
        </div>
      )}

      {!error && (
        <div className="result-body">
          {loading && !children ? (
            <div className="result-loading">
              <div className="loading-bar" />
              <p>Processando...</p>
            </div>
          ) : (
            children
          )}
        </div>
      )}
    </div>
  );
}
