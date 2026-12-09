"use server";

import { z } from "zod";
import { redirect } from "next/navigation";
import { createSupabaseServerClient } from "@/lib/supabase/server";

const profileSchema = z.object({
  full_name: z.string().trim().min(2).max(100),
  biography: z.string().trim().max(1200),
  location: z.string().trim().max(100),
  experience_years: z.coerce.number().int().min(0).max(80),
  availability: z.enum(["open_to_opportunities", "limited", "unavailable"]),
  visibility: z.enum(["public", "community_only", "private"]),
});

export async function signInAction(formData: FormData) {
  const email = String(formData.get("email") ?? "").trim();
  const password = String(formData.get("password") ?? "");
  const supabase = await createSupabaseServerClient();
  if (!supabase) redirect("/sign-in?error=setup");
  const { error } = await supabase.auth.signInWithPassword({ email, password });
  if (error) redirect(`/sign-in?error=${encodeURIComponent(error.message)}`);
  redirect("/portal");
}

export async function signUpAction(formData: FormData) {
  const fullName = String(formData.get("full_name") ?? "").trim();
  const email = String(formData.get("email") ?? "").trim();
  const password = String(formData.get("password") ?? "");
  if (fullName.length < 2 || password.length < 10) redirect("/join?error=Enter%20your%20name%20and%20a%20password%20of%20at%20least%2010%20characters.");
  const supabase = await createSupabaseServerClient();
  if (!supabase) redirect("/join?error=setup");
  const { data, error } = await supabase.auth.signUp({
    email,
    password,
    options: { data: { full_name: fullName }, emailRedirectTo: `${process.env.NEXT_PUBLIC_SITE_URL ?? "http://localhost:3000"}/auth/callback` },
  });
  if (error) redirect(`/join?error=${encodeURIComponent(error.message)}`);
  if (data.session) redirect("/portal/apply");
  redirect("/join?sent=1");
}

export async function signOutAction() {
  const supabase = await createSupabaseServerClient();
  if (supabase) await supabase.auth.signOut();
  redirect("/");
}

export async function updateProfileAction(formData: FormData) {
  const parsed = profileSchema.safeParse(Object.fromEntries(formData.entries()));
  if (!parsed.success) redirect("/portal/profile?error=Please%20check%20the%20profile%20fields.");
  const supabase = await createSupabaseServerClient();
  if (!supabase) redirect("/portal/profile?error=setup");
  const { data: { user } } = await supabase.auth.getUser();
  if (!user) redirect("/sign-in");
  const { error } = await supabase.from("member_profiles").update({ ...parsed.data, updated_at: new Date().toISOString() }).eq("user_id", user.id);
  if (error) redirect(`/portal/profile?error=${encodeURIComponent(error.message)}`);
  redirect("/portal/profile?saved=1");
}

export async function submitMembershipAction(formData: FormData) {
  const departmentId = String(formData.get("department_id") ?? "");
  const skills = String(formData.get("skills") ?? "").split(",").map((skill) => skill.trim()).filter(Boolean).slice(0, 20);
  const experienceSummary = String(formData.get("experience_summary") ?? "").trim();
  if (!z.string().uuid().safeParse(departmentId).success || experienceSummary.length > 5000) redirect("/portal/apply?error=Please%20check%20your%20application.");
  const supabase = await createSupabaseServerClient();
  if (!supabase) redirect("/portal/apply?error=setup");
  const { data: { user } } = await supabase.auth.getUser();
  if (!user) redirect("/sign-in");
  const { error } = await supabase.rpc("submit_membership_application", {
    p_preferred_department_id: departmentId,
    p_skills: skills,
    p_experience_summary: experienceSummary,
  });
  if (error) redirect(`/portal/apply?error=${encodeURIComponent(error.message)}`);
  redirect("/portal?submitted=1");
}

export async function reviewMembershipAction(formData: FormData) {
  const applicationId = String(formData.get("application_id") ?? "");
  const decision = String(formData.get("decision") ?? "");
  const departmentId = String(formData.get("department_id") ?? "") || null;
  const designationId = String(formData.get("designation_id") ?? "") || null;
  const notes = String(formData.get("review_notes") ?? "").trim().slice(0, 3000);
  if (!z.string().uuid().safeParse(applicationId).success) redirect("/admin?error=Invalid%20application.");
  const supabase = await createSupabaseServerClient();
  if (!supabase) redirect("/admin?error=setup");
  const { data: { user } } = await supabase.auth.getUser();
  if (!user) redirect("/sign-in");
  const { data: account } = await supabase.from("member_accounts").select("role").eq("user_id", user.id).maybeSingle();
  if (!account || !["super_admin", "community_admin"].includes(account.role)) redirect("/portal");
  const { error } = await supabase.rpc("review_membership_application", {
    p_application_id: applicationId,
    p_decision: decision,
    p_department_id: departmentId,
    p_designation_id: designationId,
    p_review_notes: notes,
  });
  if (error) redirect(`/admin?error=${encodeURIComponent(error.message)}`);
  redirect("/admin?saved=1");
}

export async function createDepartmentAction(formData: FormData) {
  const name = String(formData.get("name") ?? "").trim();
  const description = String(formData.get("description") ?? "").trim();
  if (name.length < 2 || name.length > 100) redirect("/admin?error=Department%20name%20must%20be%202%E2%80%93100%20characters.");
  const supabase = await createSupabaseServerClient();
  if (!supabase) redirect("/admin?error=setup");
  const { data: { user } } = await supabase.auth.getUser();
  if (!user) redirect("/sign-in");
  const { data: account } = await supabase.from("member_accounts").select("role").eq("user_id", user.id).maybeSingle();
  if (!account || !["super_admin", "community_admin"].includes(account.role)) redirect("/portal");
  const { error } = await supabase.from("departments").insert({ name, description });
  if (error) redirect(`/admin?error=${encodeURIComponent(error.message)}`);
  redirect("/admin?saved=1#departments");
}

export async function updateDepartmentAction(formData: FormData) {
  const id = String(formData.get("id") ?? "");
  const name = String(formData.get("name") ?? "").trim();
  const description = String(formData.get("description") ?? "").trim();
  const isActive = String(formData.get("is_active") ?? "") === "true";
  if (!z.string().uuid().safeParse(id).success || name.length < 2 || name.length > 100 || description.length > 500) redirect("/admin/structure?error=Check%20the%20department%20fields.");
  const supabase = await createSupabaseServerClient();
  if (!supabase) redirect("/admin/structure?error=setup");
  const { data: { user } } = await supabase.auth.getUser();
  if (!user) redirect("/sign-in");
  const { data: account } = await supabase.from("member_accounts").select("role").eq("user_id", user.id).maybeSingle();
  if (!account || !["super_admin", "community_admin"].includes(account.role)) redirect("/portal");
  const { error } = await supabase.from("departments").update({ name, description, is_active: isActive, updated_at: new Date().toISOString() }).eq("id", id);
  if (error) redirect(`/admin/structure?error=${encodeURIComponent(error.message)}`);
  redirect("/admin/structure?saved=1#departments");
}

export async function createDesignationAction(formData: FormData) {
  const name = String(formData.get("name") ?? "").trim();
  const departmentId = String(formData.get("department_id") ?? "");
  const kind = String(formData.get("kind") ?? "");
  const description = String(formData.get("description") ?? "").trim();
  if (name.length < 2 || !z.string().uuid().safeParse(departmentId).success || !["professional_skill", "community_leadership", "employment"].includes(kind)) redirect("/admin?error=Check%20the%20designation%20fields.");
  const supabase = await createSupabaseServerClient();
  if (!supabase) redirect("/admin?error=setup");
  const { data: { user } } = await supabase.auth.getUser();
  if (!user) redirect("/sign-in");
  const { data: account } = await supabase.from("member_accounts").select("role").eq("user_id", user.id).maybeSingle();
  if (!account || !["super_admin", "community_admin"].includes(account.role)) redirect("/portal");
  const { error } = await supabase.from("designations").insert({ name, department_id: departmentId, kind, description });
  if (error) redirect(`/admin?error=${encodeURIComponent(error.message)}`);
  redirect("/admin?saved=1#departments");
}

export async function updateDesignationAction(formData: FormData) {
  const id = String(formData.get("id") ?? "");
  const name = String(formData.get("name") ?? "").trim();
  const departmentId = String(formData.get("department_id") ?? "");
  const kind = String(formData.get("kind") ?? "");
  const description = String(formData.get("description") ?? "").trim();
  const isActive = String(formData.get("is_active") ?? "") === "true";
  if (!z.string().uuid().safeParse(id).success || name.length < 2 || name.length > 100 || !z.string().uuid().safeParse(departmentId).success || !["professional_skill", "community_leadership", "employment"].includes(kind) || description.length > 500) redirect("/admin/structure?error=Check%20the%20designation%20fields.");
  const supabase = await createSupabaseServerClient();
  if (!supabase) redirect("/admin/structure?error=setup");
  const { data: { user } } = await supabase.auth.getUser();
  if (!user) redirect("/sign-in");
  const { data: account } = await supabase.from("member_accounts").select("role").eq("user_id", user.id).maybeSingle();
  if (!account || !["super_admin", "community_admin"].includes(account.role)) redirect("/portal");
  const { error } = await supabase.from("designations").update({ name, department_id: departmentId, kind, description, is_active: isActive, updated_at: new Date().toISOString() }).eq("id", id);
  if (error) redirect(`/admin/structure?error=${encodeURIComponent(error.message)}`);
  redirect("/admin/structure?saved=1#designations");
}

export async function updateMemberRoleAction(formData: FormData) {
  const userId = String(formData.get("user_id") ?? "");
  const role = String(formData.get("role") ?? "");
  const allowedRoles = ["super_admin", "community_admin", "department_head", "business_development", "community_member", "project_manager"];
  if (!z.string().uuid().safeParse(userId).success || !allowedRoles.includes(role)) redirect("/admin/roles?error=Check%20the%20member%20and%20role.");
  const supabase = await createSupabaseServerClient();
  if (!supabase) redirect("/admin/roles?error=setup");
  const { data: { user } } = await supabase.auth.getUser();
  if (!user) redirect("/sign-in");
  const { data: account } = await supabase.from("member_accounts").select("role").eq("user_id", user.id).maybeSingle();
  if (account?.role !== "super_admin") redirect("/portal");
  const { error } = await supabase.rpc("set_member_role", { p_user_id: userId, p_role: role });
  if (error) redirect(`/admin/roles?error=${encodeURIComponent(error.message)}`);
  redirect("/admin/roles?saved=1");
}
