import type { FeatureContribution } from "../types";

interface SurgeBreakdownProps {
  surgeMultiplier: number;
  modelRawUsd: number;
  contributions: FeatureContribution[];
}

export function SurgeBreakdown({
  surgeMultiplier,
  modelRawUsd,
  contributions,
}: SurgeBreakdownProps) {
  const maxAbs = Math.max(
    0.01,
    ...contributions.map((item) => Math.abs(item.contribution))
  );

  return (
    <div className="card" style={{ padding: 12, background: "var(--bg-card)" }}>
      <div className="card-title" style={{ marginBottom: 8 }}>
        <span>XGBoost Fare Attribution</span>
        <span className="pill pill-blue">
          {surgeMultiplier.toFixed(2)}x surge · ${modelRawUsd.toFixed(2)} raw index
        </span>
      </div>
      <div className="stack-sm" style={{ gap: 6 }}>
        {contributions.map((c) => {
          const widthPct = Math.min(100, Math.round((Math.abs(c.contribution) / maxAbs) * 100));
          const positive = c.contribution >= 0;
          return (
            <div key={c.feature} style={{ fontSize: 12 }}>
              <div className="row-wrap" style={{ justifyContent: "space-between", marginBottom: 2 }}>
                <span>{c.label}</span>
                <span style={{ color: positive ? "#fcd34d" : "#6ee7b7", fontWeight: 700 }}>
                  {positive ? "+" : ""}
                  {c.contribution.toFixed(2)}
                </span>
              </div>
              <div
                style={{
                  height: 6,
                  borderRadius: 999,
                  background: "rgba(148,163,184,0.16)",
                  overflow: "hidden",
                }}
              >
                <div
                  style={{
                    width: `${widthPct}%`,
                    height: "100%",
                    background: positive ? "#f59e0b" : "#10b981",
                  }}
                />
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
