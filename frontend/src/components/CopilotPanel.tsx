import { useState } from "react";
import { Sparkles } from "lucide-react";
import { apiClient } from "../api/client";
import type { CopilotResponse, QuoteResponse } from "../types";

interface CopilotPanelProps {
  pickupZoneCode: string;
  dropoffZoneCode: string;
  vehicleType: string;
  onApplySuggestion: (
    pickupZoneCode: string,
    dropoffZoneCode: string,
    vehicleType: "auto" | "mini" | "sedan" | "xl",
    quote: QuoteResponse | null
  ) => void;
}

const SAMPLE_PROMPTS = [
  "Get a Mini from Koramangala to Whitefield ITPL",
  "Why is surge high from Silk Board to Kempegowda Airport?",
  "Cheapest ride from Indiranagar to Electronic City",
];

export function CopilotPanel({
  pickupZoneCode,
  dropoffZoneCode,
  vehicleType,
  onApplySuggestion,
}: CopilotPanelProps) {
  const [prompt, setPrompt] = useState("");
  const [loading, setLoading] = useState(false);
  const [response, setResponse] = useState<CopilotResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function ask(textToAsk: string) {
    const clean = textToAsk.trim();
    if (!clean) return;
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.askCopilot({
        prompt: clean,
        pickup_zone_code: pickupZoneCode,
        dropoff_zone_code: dropoffZoneCode,
        vehicle_type: vehicleType,
      });
      setResponse(res);
      onApplySuggestion(
        res.parsed_intent.pickup_zone_code,
        res.parsed_intent.dropoff_zone_code,
        res.parsed_intent.vehicle_type,
        res.suggested_quote
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Copilot failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="copilot-box">
      <div className="row-wrap" style={{ justifyContent: "space-between", marginBottom: 8 }}>
        <span style={{ fontWeight: 700, fontSize: 13, display: "flex", alignItems: "center", gap: 6 }}>
          <Sparkles size={15} color="#a78bfa" /> GenAI Ride & Surge Copilot
        </span>
        {response && (
          <span className="pill pill-blue">{response.provider_used}</span>
        )}
      </div>

      <div className="row-wrap" style={{ marginBottom: 8 }}>
        <input
          className="text-input"
          style={{ flex: 1 }}
          placeholder="Ask in plain English: e.g. Cab from Indiranagar to Airport, why surge?"
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") void ask(prompt);
          }}
        />
        <button
          className="btn btn-primary"
          disabled={loading || !prompt.trim()}
          onClick={() => void ask(prompt)}
        >
          {loading ? "Thinking..." : "Ask AI"}
        </button>
      </div>

      <div className="row-wrap" style={{ marginBottom: response || error ? 10 : 0 }}>
        {SAMPLE_PROMPTS.map((sample) => (
          <button
            key={sample}
            className="btn btn-secondary"
            style={{ fontSize: 11, padding: "4px 8px" }}
            onClick={() => {
              setPrompt(sample);
              void ask(sample);
            }}
          >
            {sample}
          </button>
        ))}
      </div>

      {error && (
        <div className="pill pill-red" style={{ marginTop: 6 }}>
          {error}
        </div>
      )}

      {response && (
        <div
          className="markdown-pre"
          style={{
            marginTop: 8,
            paddingTop: 8,
            borderTop: "1px solid rgba(139,92,246,0.28)",
          }}
        >
          {response.answer}
        </div>
      )}
    </div>
  );
}
