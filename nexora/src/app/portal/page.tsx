import Link from "next/link";
import { StatusPill, Notice } from "@/components/notice";
import { requirePortalUser } from "@/lib/data";

export default async function PortalPage({ searchParams }: { searchParams: { submitted?: string } }) {
  const { configured, user, profile, account, application } = await requirePortalUser();
  if (!configured) return <><div className="portal-title-row"><div><h1>Welcome to your NEXORA space.</h1><p>Your professional identity and community membership, in one place.</p></div></div><Notice error="setup"/><div className="panel"><h2>Connect Supabase to activate your member portal</h2><p className="muted">Public pages are ready. Add the Supabase URL and anon key to enable sign-in, applications and profile storage.</p><Link className="text-link" href="/">Return to the public site →</Link></div></>;
  const status = account?.membership_status ?? "application_submitted";
  const profileCompletion = profile ? Math.round(([profile.full_name, profile.biography, profile.location, profile.experience_years > 0].filter(Boolean).length / 4) * 100) : 0;
  return <>
    <div className="portal-title-row"><div><span className="eyebrow">Your NEXORA dashboard</span><h1>Good to have you here{profile?.full_name ? `, ${profile.full_name.split(" ")[0]}` : ""}.</h1><p>Your membership and profile stay with you, whether or not you’re on a project.</p></div>{account?.membership_id && <span className="status">{account.membership_id}</span>}</div>
    <Notice submitted={searchParams.submitted}/>
    <div className="stat-grid">
      <article className="stat-card"><span className="stat-label">Membership</span><div className="stat-value"><StatusPill value={status}/></div><p className="stat-meta">Community identity, not employment</p></article>
      <article className="stat-card"><span className="stat-label">Designation</span><div className="stat-value" style={{ fontSize: 15 }}>{account?.designation_id ? "Approved designation" : "Not assigned yet"}</div><p className="stat-meta">Reflects reviewed skills or community role</p></article>
      <article className="stat-card"><span className="stat-label">Availability</span><div className="stat-value" style={{ fontSize: 15 }}>{(profile?.availability ?? "open_to_opportunities").replaceAll("_", " ")}</div><p className="stat-meta">You choose whether to take part</p></article>
      <article className="stat-card"><span className="stat-label">Profile completion</span><div className="stat-value">{profileCompletion}%</div><div className="progress"><span style={{ width: `${profileCompletion}%` }}/></div></article>
    </div>
    <div className="panel"><div className="panel-head"><div><h2>Your membership journey</h2><p>A clear process, with room to move at your pace.</p></div><StatusPill value={application?.status ?? status}/></div>
      <div className="status-row"><div><strong>Build your professional profile</strong><span>Add the skills, background and availability you want to share.</span></div><Link className="text-link" href="/portal/profile">{profileCompletion === 100 ? "Review profile" : "Complete profile →"}</Link></div>
      <div className="status-row"><div><strong>Choose a department and submit an application</strong><span>Your membership remains, even during periods without project work.</span></div><Link className="text-link" href="/portal/apply">{application ? "View application →" : "Start application →"}</Link></div>
      <div className="status-row"><div><strong>Skills review and designation</strong><span>A designation is assigned after the appropriate review.</span></div><span>After review</span></div>
    </div>
    {application && <div className="panel"><div className="panel-head"><div><h2>Latest application</h2><p>Submitted {new Date(application.created_at).toLocaleDateString("en-IN", { dateStyle: "medium" })}</p></div><StatusPill value={application.status}/></div><div className="status-row"><div><strong>{application.departments?.name ?? "Department"}</strong><span>Preferred department</span></div><span>{(application.skills ?? []).slice(0,4).join(" · ") || "Skills to be added"}</span></div>{application.review_notes && <p className="muted" style={{ fontSize: 12 }}>Review note: {application.review_notes}</p>}</div>}
    <div className="panel" id="future"><div className="panel-head"><div><h2>What’s next for the community portal</h2><p>These areas are planned for later phases.</p></div></div><div className="action-grid"><div className="action-card"><strong>Company directory</strong><span>Meet members and explore verified strengths.</span></div><div className="action-card"><strong>Project invitations</strong><span>Consider an opportunity and decide for yourself.</span></div><div className="action-card"><strong>Knowledge and community</strong><span>Share learning, resources and useful context.</span></div></div></div>
    <p className="required-note" style={{ marginTop: 17 }}>No project or income is guaranteed. Compensation is agreed for each paid project before work begins.</p>
    {user && <span className="required-note">Account: {user.email}</span>}
  </>;
}
