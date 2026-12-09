import { redirect } from "next/navigation";
import { createSupabaseServerClient } from "@/lib/supabase/server";

export async function getPortalData() {
  const supabase = await createSupabaseServerClient();
  if (!supabase) return { configured: false as const, user: null, profile: null, account: null, application: null };
  const { data: { user } } = await supabase.auth.getUser();
  if (!user) return { configured: true as const, user: null, profile: null, account: null, application: null };

  const [{ data: profile }, { data: account }, { data: application }] = await Promise.all([
    supabase.from("member_profiles").select("*").eq("user_id", user.id).maybeSingle(),
    supabase.from("member_accounts").select("*").eq("user_id", user.id).maybeSingle(),
    supabase.from("membership_applications").select("*, departments(name)").eq("applicant_id", user.id).order("created_at", { ascending: false }).limit(1).maybeSingle(),
  ]);
  return { configured: true as const, user, profile, account, application };
}

export async function requirePortalUser() {
  const result = await getPortalData();
  if (!result.configured) return result;
  if (!result.user) redirect("/sign-in");
  return result;
}

export async function requireAdmin() {
  const result = await requirePortalUser();
  if (result.configured && (!result.account || !["super_admin", "community_admin"].includes(result.account.role))) redirect("/portal");
  return result;
}

export async function requireSuperAdmin() {
  const result = await requirePortalUser();
  if (result.configured && result.account?.role !== "super_admin") redirect("/portal");
  return result;
}

export async function getActiveDepartments() {
  const supabase = await createSupabaseServerClient();
  if (!supabase) return [];
  const { data } = await supabase.from("departments").select("id, name, description").eq("is_active", true).order("name");
  return data ?? [];
}
