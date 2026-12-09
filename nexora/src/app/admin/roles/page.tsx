import { updateMemberRoleAction } from "@/app/actions";
import { Notice } from "@/components/notice";
import { requireSuperAdmin } from "@/lib/data";
import { createSupabaseServerClient } from "@/lib/supabase/server";

const roleChoices = ["super_admin", "community_admin", "department_head", "business_development", "project_manager", "community_member"];

export default async function RolesPage({ searchParams }: { searchParams: { error?: string; saved?: string } }) {
  const { configured } = await requireSuperAdmin();
  if (!configured) return <><div className="portal-title-row"><div><span className="eyebrow">Super administrator</span><h1>Member roles</h1><p>Assign platform responsibilities.</p></div></div><Notice error="setup"/></>;
  const supabase = await createSupabaseServerClient();
  const { data: accounts = [] } = await supabase!.from("member_accounts").select("user_id, role, membership_status, membership_id").order("created_at", { ascending: false }).limit(200);
  const ids = (accounts ?? []).map((account: { user_id: string }) => account.user_id);
  const { data: profiles = [] } = ids.length ? await supabase!.from("member_profiles").select("user_id, full_name, location").in("user_id", ids) : { data: [] };
  const profileById = new Map((profiles ?? []).map((profile: { user_id: string; full_name: string; location: string }) => [profile.user_id, profile]));
  return <>
    <div className="portal-title-row"><div><span className="eyebrow">Super administrator</span><h1>Member roles</h1><p>Assign platform responsibilities with an audit record for each change.</p></div></div>
    <Notice error={searchParams.error} saved={searchParams.saved}/>
    <section className="panel"><div className="panel-head"><div><h2>Community accounts</h2><p>Member permissions are based on role. Membership status and designation are managed separately.</p></div></div>
      {!accounts?.length ? <div className="empty">No member accounts are available yet.</div> : <div className="table-wrap"><table className="data-table"><thead><tr><th>Member</th><th>Membership</th><th>Current role</th><th>Update role</th></tr></thead><tbody>{accounts.map((account: any)=>{const profile=profileById.get(account.user_id) as {full_name:string;location:string}|undefined;return <tr key={account.user_id}><td><strong>{profile?.full_name || "NEXORA member"}</strong><small>{profile?.location || "Location not provided"}</small><small>{account.membership_id || "No membership ID yet"}</small></td><td>{account.membership_status.replaceAll("_", " ")}</td><td>{account.role.replaceAll("_", " ")}</td><td><form action={updateMemberRoleAction} className="toolbar"><input type="hidden" name="user_id" value={account.user_id}/><select name="role" defaultValue={account.role} aria-label={`Role for ${profile?.full_name || "member"}`} style={{ border:"1px solid #dce4dd",borderRadius:5,padding:8,fontSize:10 }}>{roleChoices.map((role)=><option key={role} value={role}>{role.replaceAll("_", " ")}</option>)}</select><button className="button small">Save</button></form></td></tr>;})}</tbody></table></div>}
    </section>
    <p className="required-note" style={{ marginTop: 15 }}>Only a super administrator can change platform roles. Role changes do not create employment or guarantee project work.</p>
  </>;
}
