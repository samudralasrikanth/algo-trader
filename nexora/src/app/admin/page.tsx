import { createSupabaseServerClient } from "@/lib/supabase/server";
import { requireAdmin } from "@/lib/data";
import { Notice, StatusPill } from "@/components/notice";
import { reviewMembershipAction } from "@/app/actions";
import Link from "next/link";

export default async function AdminPage({ searchParams }: { searchParams: { error?: string; saved?: string } }) {
  const { configured } = await requireAdmin();
  if (!configured) return <><div className="portal-title-row"><div><span className="eyebrow">NEXORA operations</span><h1>Admin workspace</h1><p>Review memberships and shape the community.</p></div></div><Notice error="setup"/></>;
  const supabase = await createSupabaseServerClient();
  const [{ data: applications = [] }, { count: departmentCount }, { count: activeCount }] = await Promise.all([
    supabase!.from("membership_applications").select("*, departments(name)").in("status", ["submitted", "under_review", "skill_verification_pending"]).order("created_at", { ascending: true }).limit(50),
    supabase!.from("departments").select("id", { count: "exact", head: true }).eq("is_active", true),
    supabase!.from("member_accounts").select("user_id", { count: "exact", head: true }).eq("membership_status", "active_member"),
  ]);
  const applicantIds = (applications ?? []).map((row: { applicant_id: string }) => row.applicant_id);
  const { data: profiles = [] } = applicantIds.length
    ? await supabase!.from("member_profiles").select("user_id, full_name, location, experience_years").in("user_id", applicantIds)
    : { data: [] };
  const { data: departments = [] } = await supabase!.from("departments").select("id, name").eq("is_active", true).order("name");
  const { data: designations = [] } = await supabase!.from("designations").select("id, name, department_id").eq("is_active", true).order("name");
  const profileById = new Map((profiles ?? []).map((profile: { user_id: string; full_name: string; location: string; experience_years: number }) => [profile.user_id, profile]));
  return <>
    <div className="portal-title-row"><div><span className="eyebrow">NEXORA operations</span><h1>Admin workspace</h1><p>Support a clear, fair membership process.</p></div><Link className="button small outline" href="/admin/structure">Manage departments & designations →</Link></div>
    <Notice error={searchParams.error} saved={searchParams.saved}/>
    <div className="stat-grid"><article className="stat-card"><span className="stat-label">Applications to review</span><div className="stat-value">{applications?.length ?? 0}</div><p className="stat-meta">Open membership applications</p></article><article className="stat-card"><span className="stat-label">Active community members</span><div className="stat-value">{activeCount ?? 0}</div><p className="stat-meta">Membership remains between projects</p></article><article className="stat-card"><span className="stat-label">Departments</span><div className="stat-value">{departmentCount ?? 0}</div><p className="stat-meta">Active contribution areas</p></article><article className="stat-card"><span className="stat-label">Review approach</span><div className="stat-value" style={{ fontSize: 14 }}>Human decision</div><p className="stat-meta">No automated rejection</p></article></div>
    <section className="panel"><div className="panel-head"><div><h2>Membership applications</h2><p>Applicant details are visible to authorized administrators only.</p></div><span className="status pending">{applications?.length ?? 0} awaiting action</span></div>
      {!applications?.length ? <div className="empty"><strong>All caught up</strong>New applications will appear here when submitted.</div> : <div className="table-wrap"><table className="data-table"><thead><tr><th>Applicant</th><th>Department & skills</th><th>Status</th><th>Review action</th></tr></thead><tbody>{applications.map((application: any)=>{
        const profile = profileById.get(application.applicant_id) as { full_name: string; location: string; experience_years: number } | undefined;
        return <tr key={application.id}><td><strong>{profile?.full_name || "NEXORA applicant"}</strong><small>{profile?.location || "Location not provided"} · {profile?.experience_years ?? 0} yrs experience</small><small>Applied {new Date(application.created_at).toLocaleDateString("en-IN", { dateStyle: "medium" })}</small></td><td><strong>{application.departments?.name ?? "Department"}</strong><small>{(application.skills ?? []).join(" · ") || "No skills listed yet"}</small><small>{application.experience_summary || "No experience summary provided."}</small></td><td><StatusPill value={application.status}/></td><td><form className="review-form" action={reviewMembershipAction}><input type="hidden" name="application_id" value={application.id}/><select name="decision" defaultValue={application.status}><option value="under_review">Under review</option><option value="skill_verification_pending">Skill verification pending</option><option value="rejected">Decline application</option><option value="approved">Approve membership</option></select><select name="department_id" defaultValue={application.preferred_department_id}><option value="">Approved department</option>{departments?.map((department: any)=><option key={department.id} value={department.id}>{department.name}</option>)}</select><select name="designation_id" defaultValue=""><option value="">Approved designation</option>{designations?.map((designation: any)=><option key={designation.id} value={designation.id}>{designation.name}</option>)}</select><textarea name="review_notes" maxLength={3000} placeholder="Optional note for the applicant" defaultValue={application.review_notes}/><button className="button small" type="submit">Save review</button></form></td></tr>;
      })}</tbody></table></div>}
    </section>
    <p className="required-note" style={{ marginTop: 15 }}>Designation represents approved skills or community responsibility. It does not automatically imply employment.</p>
  </>;
}
