export function Notice({ error, saved, submitted, sent }: { error?: string; saved?: string; submitted?: string; sent?: string }) {
  if (error) {
    const message = error === "setup"
      ? "Connect Supabase to enable this feature. Add the project URL and anon key in .env.local."
      : error;
    return <div role="alert" className="notice error">{message}</div>;
  }
  if (saved) return <div role="status" className="notice">Your changes have been saved.</div>;
  if (submitted) return <div role="status" className="notice">Your application is with the community team for review. You can update your profile while you wait.</div>;
  if (sent) return <div role="status" className="notice">Check your inbox to verify your email and continue your application.</div>;
  return null;
}

export function StatusPill({ value }: { value?: string | null }) {
  const status = value ?? "not_started";
  const tone = ["active_member", "approved", "public"].includes(status) ? "" :
    ["under_review", "application_submitted", "skill_verification_pending"].includes(status) ? "pending" :
    ["rejected", "suspended", "application_rejected"].includes(status) ? "alert" : "neutral";
  return <span className={`status ${tone}`}>{status.replaceAll("_", " ")}</span>;
}
