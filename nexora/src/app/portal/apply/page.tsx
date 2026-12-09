import Link from "next/link";
import { submitMembershipAction } from "@/app/actions";
import { Notice, StatusPill } from "@/components/notice";
import { getActiveDepartments, requirePortalUser } from "@/lib/data";

export default async function ApplyPage({ searchParams }: { searchParams: { error?: string } }) {
  const { configured, profile, account, application } = await requirePortalUser();
  const departments = await getActiveDepartments();
  if (!configured) return <><div className="portal-title-row"><div><h1>Membership application</h1><p>Tell us how you would like to contribute.</p></div></div><Notice error="setup"/></>;
  if (account?.membership_status === "active_member") return <><div className="portal-title-row"><div><span className="eyebrow">Your membership</span><h1>You’re part of the community.</h1><p>Your membership continues between projects. Opportunities are always optional.</p></div><StatusPill value={account.membership_status}/></div><div className="panel"><h2>{account.membership_id ?? "Active member"}</h2><p className="muted">Your approved designation and department are part of your professional identity.</p><Link className="text-link" href="/portal/profile">Update your profile →</Link></div></>;
  return <>
    <div className="portal-title-row"><div><span className="eyebrow">Step 2 · Membership</span><h1>Tell us where you’d like to contribute.</h1><p>This starts a community membership review. It does not commit you to project work.</p></div>{application && <StatusPill value={application.status}/>}</div>
    <Notice error={searchParams.error}/>
    {application && ["submitted", "under_review", "skill_verification_pending"].includes(application.status) ? <div className="panel"><h2>Your application is under review</h2><p className="muted">You can keep your profile current while the community team reviews your application.</p><StatusPill value={application.status}/></div> : <form action={submitMembershipAction} className="panel" style={{ maxWidth: 800 }}>
      {!profile?.full_name && <div className="notice warning">Start by adding your name to your profile. <Link className="text-link" href="/portal/profile">Edit profile →</Link></div>}
      <div className="panel-head"><div><h2>Community membership application</h2><p>Share a little about your strengths and the kind of work that interests you.</p></div></div>
      <div className="form-grid">
        <div className="field form-span"><label htmlFor="department_id">Preferred department</label><select id="department_id" name="department_id" required defaultValue=""><option value="" disabled>Select a department</option>{departments.map((department)=><option key={department.id} value={department.id}>{department.name}</option>)}</select></div>
        <div className="field form-span"><label htmlFor="skills">Skills and interests</label><input id="skills" name="skills" maxLength={500} placeholder="e.g. React, user research, test automation"/><span className="field-help">Separate skills with commas. Skills are reviewed before being marked verified.</span></div>
        <div className="field form-span"><label htmlFor="experience_summary">Experience and portfolio context</label><textarea id="experience_summary" name="experience_summary" maxLength={5000} placeholder="Describe relevant experience, learning, projects or links you would like us to consider."/><span className="field-help">Keep confidential client information out of this form.</span></div>
      </div>
      <div className="notice">Membership is not employment. There is no compulsory project work or guaranteed income. Any paid project compensation is discussed and agreed before that work starts.</div>
      <button className="button" type="submit" disabled={!profile?.full_name}>Submit for review</button>
    </form>}
  </>;
}
