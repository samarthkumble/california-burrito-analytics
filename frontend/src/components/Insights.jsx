const ICON = { positive: "▲", negative: "▼", neutral: "●" };
const TONE_LABEL = { positive: "Positive", negative: "Negative", neutral: "Note" };

export default function Insights({ items }) {
  return (
    <section className="card insights" aria-labelledby="insights-h">
      <header className="card-head">
        <h2 id="insights-h">Automated insights</h2>
        <span className="muted small">Rule-based, recomputed for the current filters</span>
      </header>
      <ul>
        {items.map((i) => (
          <li key={i.id} className={`insight ${i.tone}`}>
            <span className="insight-icon" aria-label={TONE_LABEL[i.tone]}>{ICON[i.tone]}</span>
            <div>
              <div className="insight-title">{i.title}</div>
              <div className="insight-detail">{i.detail}</div>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}
