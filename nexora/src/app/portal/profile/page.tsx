import { updateProfileAction } from "@/app/actions";
import { Notice } from "@/components/notice";
import { requirePortalUser } from "@/lib/data";

export default async function ProfilePage({ searchParams }: { searchParams: { error?: string; saved?: string } }) {
  const { configured, profile } = await requirePortalUser();
  if (!configured) return <><div className="portal-title-row"><div><h1>My profile</h1><p>Keep your professional identity current.</p></div></div><Notice error="setup"/></>;
  return <>
    <div className="portal-title-row"><div><span className="eyebrow">Your information</span><h1>My profile</h1><p>You control what you share and when you are available.</p></div></div>
    <Notice error={searchParams.error} saved={searchParams.saved}/>
    <form action={updateProfileAction} className="panel" style={{ maxWidth: 780 }}>
      <div className="panel-head"><div><h2>Professional profile</h2><p>Only your approved, non-sensitive profile details are editable here.</p></div></div>
      <div className="form-grid">
        <div className="field"><label htmlFor="full_name">Full name</label><input id="full_name" name="full_name" required minLength={2} maxLength={100} defaultValue={profile?.full_name ?? ""}/></div>
        <div className="field"><label htmlFor="location">Location</label><input id="location" name="location" maxLength={100} placeholder="City or region" defaultValue={profile?.location ?? ""}/></div>
        <div className="field form-span"><label htmlFor="biography">Professional biography</label><textarea id="biography" name="biography" maxLength={1200} placeholder="A short introduction to your experience and interests." defaultValue={profile?.biography ?? ""}/><span className="field-help">Avoid adding private contact details. You can change visibility at any time.</span></div>
        <div className="field"><label htmlFor="experience_years">Relevant experience (years)</label><input id="experience_years" name="experience_years" type="number" min="0" max="80" defaultValue={profile?.experience_years ?? 0}/></div>
        <div className="field"><label htmlFor="availability">Availability</label><select id="availability" name="availability" defaultValue={profile?.availability ?? "open_to_opportunities"}><option value="open_to_opportunities">Open to opportunities</option><option value="limited">Limited availability</option><option value="unavailable">Unavailable for now</option></select><span className="field-help">Your membership continues if you’re unavailable.</span></div>
        <div className="field form-span"><label htmlFor="visibility">Profile visibility</label><select id="visibility" name="visibility" defaultValue={profile?.visibility ?? "community_only"}><option value="public">Public profile</option><option value="community_only">Community members only</option><option value="private">Private</option></select></div>
      </div>
      <button className="button" type="submit">Save profile</button>
    </form>
    <p className="required-note" style={{ marginTop: 15 }}>Your role, membership status and designation can only be changed through administrator review.</p>
  </>;
}
