import { useEffect, useMemo, useState } from "react";
import { api } from "../api/client";
import { inr } from "../lib/format";
import { useDebounced, useLatest } from "../lib/hooks";

const FIELDS = [
  { key: "income", label: "Monthly income", prefix: "₹", min: 1 },
  { key: "expenses", label: "Monthly expenses", prefix: "₹", min: 0 },
  { key: "savings", label: "Current savings", prefix: "₹", min: 0 },
  { key: "planned_investment", label: "Planned monthly investment", prefix: "₹", min: 0 },
  { key: "horizon_years", label: "Horizon (years)", min: 0, max: 60, step: 1 },
];

const toDraft = (profile) =>
  Object.fromEntries(FIELDS.map(({ key }) => [key, String(profile[key] ?? "")]));

function validate(draft) {
  const errors = {};
  for (const { key, label, min, max } of FIELDS) {
    const raw = draft[key];
    const value = Number(raw);
    if (raw === "" || !Number.isFinite(value)) errors[key] = `Enter ${label.toLowerCase()}`;
    else if (value < min) errors[key] = min === 1 ? "Must be more than zero" : "Cannot be negative";
    else if (max !== undefined && value > max) errors[key] = `At most ${max}`;
  }
  return errors;
}

function Delta({ now, before, suffix = "" }) {
  if (before == null || now == null || now === before) return null;
  const diff = Math.round((now - before) * 10) / 10;
  return <span className={`delta ${diff > 0 ? "up" : "down"}`}>{diff > 0 ? "+" : ""}{diff}{suffix} vs saved</span>;
}

// Edit the numbers behind the recommendation and see the deterministic engine's
// answer update as you type. Nothing is stored until you press Save.
export default function ProfileEditor({ profile, saved, onSaved }) {
  const [draft, setDraft] = useState(() => toDraft(profile));
  const [preview, setPreview] = useState(saved || null);
  const [calculating, setCalculating] = useState(false);
  const [previewError, setPreviewError] = useState("");
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState(null);
  const latest = useLatest();

  useEffect(() => setDraft(toDraft(profile)), [profile]);

  const errors = useMemo(() => validate(draft), [draft]);
  const valid = Object.keys(errors).length === 0;
  const dirty = FIELDS.some(({ key }) => Number(draft[key]) !== Number(profile[key]));
  const debounced = useDebounced(draft, 300);

  useEffect(() => {
    if (Object.keys(validate(debounced)).length) return;
    setCalculating(true);
    setPreviewError("");
    latest(api.previewDashboard(Object.fromEntries(FIELDS.map(({ key }) => [key, Number(debounced[key])]))))
      .then(({ stale, value }) => {
        if (stale) return;
        setPreview(value);
        setCalculating(false);
      })
      .catch((e) => {
        setPreviewError(e.message);
        setCalculating(false);
      });
    // `latest` is stable enough for this: it only guards against out-of-order replies.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [debounced]);

  const update = (key) => (event) => {
    setMessage(null);
    setDraft((d) => ({ ...d, [key]: event.target.value }));
  };

  const save = async () => {
    setSaving(true);
    setMessage(null);
    try {
      const body = { goal: profile.goal };
      FIELDS.forEach(({ key }) => { body[key] = Number(draft[key]); });
      const next = await api.saveProfile(body);
      setMessage({ ok: true, text: "Saved. Your overview now uses these numbers." });
      await onSaved(next);
    } catch (e) {
      setMessage({ ok: false, text: e.message });
    } finally {
      setSaving(false);
    }
  };

  const savedBaseline = saved || null;
  const guarded = preview?.decision_risk_category && preview.decision_risk_category !== preview.risk_category;

  return (
    <div className="card profile-editor">
      <div className="section-heading">
        <h3>Your numbers</h3>
        <span className="planner-badge" aria-live="polite">
          {calculating ? "Recalculating…" : dirty ? "Preview, not saved" : "Saved"}
        </span>
      </div>

      <p className="planner-note editor-goal">Goal: <strong>{profile.goal}</strong>. You can change it by restarting the conversation.</p>

      <div className="editor-grid">
        {FIELDS.map(({ key, label, prefix, min, max, step }) => (
          <label key={key} className={errors[key] ? "has-error" : ""}>
            <span>{label}</span>
            <span className="editor-input">
              {prefix && <span className="rupee-prefix" aria-hidden="true">{prefix}</span>}
              <input
                type="number"
                inputMode="decimal"
                min={min}
                max={max}
                step={step}
                value={draft[key]}
                onChange={update(key)}
                aria-invalid={Boolean(errors[key])}
                aria-describedby={errors[key] ? `${key}-error` : undefined}
              />
            </span>
            {errors[key] && <span className="field-error" id={`${key}-error`}>{errors[key]}</span>}
          </label>
        ))}
      </div>

      {preview && valid && (
        <div className={`preview-panel${calculating ? " is-updating" : ""}`} aria-live="polite">
          <div className="preview-row">
            <span>Capacity</span>
            <strong>{preview.capacity_category} · {preview.capacity_score}/100</strong>
            <Delta now={preview.capacity_score} before={savedBaseline?.capacity_score} />
          </div>
          <div className="preview-row">
            <span>Monthly savings</span>
            <strong>{inr(preview.monthly_savings)}</strong>
            <Delta now={preview.savings_rate_pct} before={savedBaseline?.savings_rate_pct} suffix="% rate" />
          </div>
          <div className="preview-row">
            <span>Emergency buffer</span>
            <strong>{preview.emergency_months == null ? "n/a" : `${preview.emergency_months} months`}</strong>
          </div>
          {preview.recommended_category && (
            <>
              <div className="preview-row">
                <span>Recommended</span>
                <strong>{preview.recommended_category}</strong>
              </div>
              {guarded && (
                <p className="preview-note">
                  Capped at <strong>{preview.decision_risk_category}</strong> for now. {preview.decision_risk_explanation}
                </p>
              )}
            </>
          )}
        </div>
      )}
      {previewError && <div className="auth-error" role="alert">{previewError}</div>}

      <div className="editor-actions">
        <button className="btn-outline" type="button" disabled={!dirty || saving} onClick={() => setDraft(toDraft(profile))}>
          Reset
        </button>
        <button className="btn" type="button" disabled={!dirty || !valid || saving} onClick={save}>
          {saving ? "Saving…" : "Save changes"}
        </button>
      </div>
      {message && <div className={message.ok ? "editor-ok" : "auth-error"} role="status">{message.text}</div>}
    </div>
  );
}
