import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import Modal from "../components/Modal";
import ProfileEditor from "../components/ProfileEditor";
import { fieldLabel, inr } from "../lib/format";

const ISSUES_URL = "https://github.com/harishv27/investright/issues";

const FAQ = [
  {
    q: "How is my capacity score worked out?",
    a: "It is a 0 to 100 score from three things: how many months of expenses your savings cover (up to six, worth 45 points), how much of your income is left after expenses (up to half of it, worth 35 points) and how much you plan to invest each month (up to a quarter of income, worth 20 points). Below 40 is Limited, below 70 is Resilient, and 70 or more is Strong.",
  },
  {
    q: "Why was my risk level lowered?",
    a: "Your questionnaire answers measure willingness. Capacity measures what your finances can absorb. If willingness is higher than capacity, the recommendation is capped: Limited capacity caps anything above Conservative, and Resilient capacity caps Aggressive at Moderate. Your overview shows both results.",
  },
  {
    q: "What happens to a payslip I upload?",
    a: "The file itself is not kept. The server stores the text it read (first 5,000 characters), each value it found and how confident the extraction was. Nothing changes your profile until you press Confirm on a value. Confirmed and pending values are listed in the evidence ledger.",
  },
  {
    q: "Where do the fund categories come from?",
    a: "A fixed table that pairs your guarded risk level with your time horizon (under five years is short, five or more is long). The AI advisor cannot change it. When Fin names specific funds, they come from a live search of listed schemes and are examples, not endorsements.",
  },
  {
    q: "How do I redo the questionnaire?",
    a: "Use Restart conversation on this page. It clears the chat on this device and walks you through the questions again. Your saved profile is replaced when you finish.",
  },
  {
    q: "Which languages work?",
    a: "The conversation, voice input and read-aloud are available in English, Tamil, Malayalam and Kannada. Voice depends on what your browser supports.",
  },
];

function Section({ title, children }) {
  return (
    <>
      <h4 className="legal-heading">{title}</h4>
      {children}
    </>
  );
}

export default function Profile({ mood, setMood, dashboard, onProfileChanged, onLogout, onRestart }) {
  const [profile, setProfile] = useState(null);
  const [user, setUser] = useState(null);
  const [evidence, setEvidence] = useState([]);
  const [loadError, setLoadError] = useState("");
  const [activeModal, setActiveModal] = useState(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState("");
  const closeModal = useCallback(() => setActiveModal(null), []);

  useEffect(() => {
    // Fetched independently so a missing profile doesn't hide the account details.
    api.getUser().then(setUser).catch((e) => setLoadError(e.message));
    api.getProfile().then(setProfile).catch(() => setProfile(null));
    api.getEvidence().then(setEvidence).catch(() => setEvidence([]));
  }, []);

  const handleSaved = async (next) => {
    setProfile(next);
    await onProfileChanged();
  };

  const confirmRestart = () => {
    if (window.confirm("Restart the conversation? This clears the chat on this device and asks the questions again.")) onRestart();
  };

  const deleteAccount = async () => {
    setDeleting(true);
    setDeleteError("");
    try {
      await api.deleteAccount();
      onLogout();
    } catch (e) {
      setDeleteError(e.message);
      setDeleting(false);
    }
  };

  const confirmedCount = evidence.filter((item) => item.confirmed).length;

  return (
    <div className="profile-screen">
      <h2 className="dash-title">Profile &amp; settings</h2>
      {loadError && <div className="auth-error" role="alert">Could not load your account details: {loadError}</div>}

      <div className="card flush">
        <div className="prof-row"><span className="k">Name</span><span className="v">{user?.full_name || "Not provided"}</span></div>
        <div className="prof-row"><span className="k">Email</span><span className="v">{user?.email || "…"}</span></div>
        <div className="prof-row"><span className="k">Age</span><span className="v">{user?.age ? `${user.age} years` : "Not provided"}</span></div>
        <div className="prof-row"><span className="k">Member since</span><span className="v">{user?.created_at ? new Date(user.created_at).toLocaleDateString("en-IN") : "…"}</span></div>
      </div>

      {profile ? (
        <ProfileEditor profile={profile} saved={dashboard} onSaved={handleSaved} />
      ) : (
        <div className="card">
          <h3>Your numbers</h3>
          <p className="rec-text">You haven't finished your profile yet. Chat with Fin to set it up, then you can adjust the numbers here and see the effect live.</p>
        </div>
      )}

      <div className="card evidence-ledger" id="evidence-section">
        <div className="section-heading">
          <h3>Evidence ledger</h3>
          <span className="planner-badge">{confirmedCount} of {evidence.length} confirmed</span>
        </div>
        {evidence.length ? (
          evidence.slice(0, 8).map((item) => (
            <div className="evidence-ledger-row" key={item.id}>
              <div>
                <strong>{fieldLabel(item.field_name)}</strong>
                <span>
                  {item.filename} · {Math.round(item.confidence * 100)}% extraction confidence
                  {item.confirmed && item.confirmed_value != null ? ` · confirmed as ${inr(item.confirmed_value)}` : ` · read as ${inr(item.extracted_value)}`}
                </span>
              </div>
              <div className={item.confirmed ? "evidence-confirmed" : "evidence-pending"}>{item.confirmed ? "Confirmed" : "Needs review"}</div>
            </div>
          ))
        ) : (
          <p className="portfolio-empty">Upload a payslip or statement in Ask Fin to create your first evidence record.</p>
        )}
        {evidence.length > 8 && (
          <button className="link-btn" onClick={() => setActiveModal("evidence")}>See all {evidence.length} records</button>
        )}
      </div>

      <div className="card">
        <div className="section-heading"><h3>Advisor tone</h3></div>
        <div className="mood-opts" role="radiogroup" aria-label="Advisor tone">
          {[["straight", "Straightforward"], ["encourage", "Encouraging"]].map(([value, label]) => (
            <button
              key={value}
              role="radio"
              aria-checked={mood === value}
              className={`mood-btn ${mood === value ? "selected" : ""}`}
              onClick={() => setMood(value)}
            >
              {label}
            </button>
          ))}
        </div>
        <p className="planner-note" aria-live="polite">
          {mood === "encourage"
            ? "Fin uses a warmer coaching voice. The numbers it quotes don't change."
            : "Fin keeps answers short and to the numbers."}
        </p>
      </div>

      <div className="card settings-card">
        <h3>About &amp; support</h3>
        {[["faq", "Help and FAQ"], ["support", "Report a problem"], ["privacy", "Privacy"], ["terms", "Terms and disclaimer"], ["evidence", "Data and evidence audit trail"]].map(([id, label]) => (
          <button key={id} className="settings-link" onClick={() => setActiveModal(id)}>
            <span>{label}</span><span className="chev" aria-hidden="true">›</span>
          </button>
        ))}
      </div>

      <div className="card">
        <h3>Start over</h3>
        <p className="rec-text" style={{ marginBottom: 12 }}>Clear the chat on this device and answer the questions again.</p>
        <button className="btn btn-block" onClick={confirmRestart}>Restart conversation</button>
      </div>

      <div className="card settings-card">
        <button className="settings-link" onClick={onLogout}><span>Sign out</span><span className="chev" aria-hidden="true">›</span></button>
        <button className="settings-link danger" onClick={() => setActiveModal("delete")}>
          <span>Delete account and data</span><span className="chev" aria-hidden="true">›</span>
        </button>
      </div>

      {activeModal === "faq" && (
        <Modal title="Help and FAQ" onClose={closeModal}>
          <div className="faq-list">
            {FAQ.map((item, i) => (
              <details className="faq-item" key={item.q} open={i === 0}>
                <summary>{item.q}</summary>
                <p>{item.a}</p>
              </details>
            ))}
          </div>
        </Modal>
      )}

      {activeModal === "support" && (
        <Modal title="Report a problem" onClose={closeModal}>
          <p>InvestRight is a personal project, so there is no support desk or helpline. The best way to reach the author is to open an issue on GitHub. Please leave out any real financial figures.</p>
          <div className="modal-actions">
            <a className="btn" href={ISSUES_URL} target="_blank" rel="noreferrer">Open an issue ↗</a>
            <button className="btn-outline" onClick={() => { closeModal(); }}>Close</button>
          </div>
        </Modal>
      )}

      {activeModal === "privacy" && (
        <Modal title="Privacy" onClose={closeModal}>
          <Section title="What is stored">
            <p>Your name, email and age; a bcrypt hash of your password (never the password); your profile figures; your questionnaire answers; your chat history; and the evidence ledger described below.</p>
          </Section>
          <Section title="Uploaded documents">
            <p>The file is read and then discarded. The server keeps the extracted text (up to 5,000 characters), the values it found and their confidence. For images and scans, the picture is sent to Groq's vision model to read the text; PDFs with a text layer are read on the server.</p>
          </Section>
          <Section title="The AI advisor">
            <p>To answer a question, your profile figures, your latest risk result and a few relevant earlier messages are sent to Groq. Your email address is not sent. Every number in an answer comes from the app's own calculations.</p>
          </Section>
          <Section title="Deleting your data">
            <p>Delete account and data removes your account, profile, assessments, portfolio, chat history and evidence from the server. Survey answers you submitted are kept without your name or email.</p>
          </Section>
          <div className="modal-actions"><button className="btn" onClick={closeModal}>Close</button></div>
        </Modal>
      )}

      {activeModal === "terms" && (
        <Modal title="Terms and disclaimer" onClose={closeModal}>
          <div className="notice">
            <strong>Not financial advice.</strong> InvestRight is a decision-support and education tool. It is not a SEBI-registered adviser, does not place trades and does not manage portfolios.
          </div>
          <Section title="Market risk">
            <p>Investments are subject to market risk and returns are never guaranteed. Past performance does not predict future results. Check fees, taxes and scheme documents with the provider before investing.</p>
          </Section>
          <Section title="Illustrations">
            <p>Savings rates, capacity scores and SIP projections are planning aids based only on the numbers you enter. The goal planner assumes a constant return that real markets will not deliver.</p>
          </Section>
          <Section title="Your inputs">
            <p>Results are only as good as the figures you provide or confirm. Extracted document values are suggestions until you confirm them.</p>
          </Section>
          <div className="modal-actions"><button className="btn" onClick={closeModal}>Close</button></div>
        </Modal>
      )}

      {activeModal === "evidence" && (
        <Modal title="Data and evidence audit trail" onClose={closeModal}>
          <p>Every value read from an uploaded document, with the file it came from, how confident the extraction was and whether you confirmed it.</p>
          {evidence.length ? (
            <div className="audit-list">
              {evidence.map((item) => (
                <div key={item.id} className="audit-row">
                  <div className="audit-top">
                    <strong>{fieldLabel(item.field_name)}</strong>
                    <span className={item.confirmed ? "evidence-confirmed" : "evidence-pending"}>{item.confirmed ? "Confirmed" : "Needs review"}</span>
                  </div>
                  <div className="audit-meta">
                    {item.filename} · {Math.round(item.confidence * 100)}% confidence · read as {inr(item.extracted_value)}
                    {item.confirmed && item.confirmed_value != null && ` · confirmed as ${inr(item.confirmed_value)}`}
                    {" · "}{new Date(item.created_at).toLocaleDateString("en-IN")}
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <p className="portfolio-empty">No evidence yet. Upload a payslip or statement in Ask Fin to create the first record.</p>
          )}
          <div className="modal-actions"><button className="btn" onClick={closeModal}>Close</button></div>
        </Modal>
      )}

      {activeModal === "delete" && (
        <Modal title="Delete your account?" onClose={deleting ? () => {} : closeModal}>
          <p>This permanently removes your account, profile, risk assessments, portfolio, chat history and evidence from the server. It cannot be undone.</p>
          {deleteError && <div className="auth-error" role="alert">{deleteError}</div>}
          <div className="modal-actions">
            <button className="btn-outline" onClick={closeModal} disabled={deleting}>Keep my account</button>
            <button className="btn btn-danger" onClick={deleteAccount} disabled={deleting}>{deleting ? "Deleting…" : "Delete everything"}</button>
          </div>
        </Modal>
      )}
    </div>
  );
}
