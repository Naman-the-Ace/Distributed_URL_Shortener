export default function AnalyticsSummary({ data }) {
  const { short_code, original_url, total_clicks, recent_accesses } = data;

  return (
    <div className="card">
      <div className="stat-row">
        <span className="stat-value">{total_clicks}</span>
        <span className="stat-label">total click{total_clicks === 1 ? "" : "s"}</span>
      </div>

      <p className="analytics-meta">
        <strong>{short_code}</strong> → {original_url}
      </p>

      {recent_accesses.length === 0 ? (
        <p className="empty-state">No accesses recorded yet.</p>
      ) : (
        <table className="table">
          <thead>
            <tr>
              <th>Time</th>
              <th>Referrer</th>
              <th>User agent</th>
            </tr>
          </thead>
          <tbody>
            {recent_accesses.map((access, index) => (
              <tr key={`${access.accessed_at}-${index}`}>
                <td>{new Date(access.accessed_at).toLocaleString()}</td>
                <td className={access.referrer ? "" : "muted"}>{access.referrer || "Direct"}</td>
                <td className={access.user_agent ? "" : "muted"} title={access.user_agent || ""}>
                  {access.user_agent || "Unknown"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
