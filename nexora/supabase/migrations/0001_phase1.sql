-- NEXORA Phase 1 schema. Apply to a new Supabase project.
create extension if not exists pgcrypto;

create sequence if not exists public.membership_number_seq start 1001;

create table public.departments (
  id uuid primary key default gen_random_uuid(),
  name text not null unique check (char_length(name) between 2 and 100),
  description text not null default '' check (char_length(description) <= 500),
  is_active boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table public.designations (
  id uuid primary key default gen_random_uuid(),
  department_id uuid not null references public.departments(id) on delete restrict,
  name text not null check (char_length(name) between 2 and 100),
  kind text not null check (kind in ('professional_skill', 'community_leadership', 'employment')),
  description text not null default '' check (char_length(description) <= 500),
  is_active boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (department_id, name)
);

create table public.member_accounts (
  user_id uuid primary key references auth.users(id) on delete cascade,
  role text not null default 'community_member'
    check (role in ('super_admin', 'community_admin', 'department_head', 'business_development', 'community_member', 'project_manager')),
  membership_status text not null default 'application_submitted'
    check (membership_status in ('application_submitted', 'under_review', 'skill_verification_pending', 'approved', 'active_member', 'suspended', 'voluntarily_inactive', 'application_rejected')),
  membership_id text unique,
  department_id uuid references public.departments(id) on delete set null,
  designation_id uuid references public.designations(id) on delete set null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table public.member_profiles (
  user_id uuid primary key references auth.users(id) on delete cascade,
  full_name text not null default '' check (char_length(full_name) <= 100),
  biography text not null default '' check (char_length(biography) <= 1200),
  location text not null default '' check (char_length(location) <= 100),
  experience_years integer not null default 0 check (experience_years between 0 and 80),
  availability text not null default 'open_to_opportunities'
    check (availability in ('open_to_opportunities', 'limited', 'unavailable')),
  visibility text not null default 'community_only'
    check (visibility in ('public', 'community_only', 'private')),
  updated_at timestamptz not null default now()
);

create table public.membership_applications (
  id uuid primary key default gen_random_uuid(),
  applicant_id uuid not null references auth.users(id) on delete cascade,
  preferred_department_id uuid not null references public.departments(id) on delete restrict,
  skills text[] not null default '{}' check (cardinality(skills) <= 20),
  experience_summary text not null default '' check (char_length(experience_summary) <= 5000),
  status text not null default 'submitted'
    check (status in ('submitted', 'under_review', 'skill_verification_pending', 'approved', 'rejected')),
  review_notes text not null default '' check (char_length(review_notes) <= 3000),
  reviewed_by uuid references auth.users(id) on delete set null,
  reviewed_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index membership_applications_status_idx on public.membership_applications(status, created_at desc);
create index membership_applications_applicant_idx on public.membership_applications(applicant_id, created_at desc);
create unique index one_open_membership_application_per_user on public.membership_applications(applicant_id)
  where status in ('submitted', 'under_review', 'skill_verification_pending');

create table public.audit_logs (
  id bigint generated always as identity primary key,
  actor_id uuid references auth.users(id) on delete set null,
  action text not null,
  entity_type text not null,
  entity_id text not null,
  details jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

create or replace function public.current_user_role()
returns text language sql stable security definer set search_path = public
as $$
  select role from public.member_accounts where user_id = auth.uid()
$$;

create or replace function public.is_platform_admin()
returns boolean language sql stable security definer set search_path = public
as $$
  select coalesce(public.current_user_role() in ('super_admin', 'community_admin'), false)
$$;

create or replace function public.create_member_records()
returns trigger language plpgsql security definer set search_path = public
as $$
begin
  insert into public.member_accounts(user_id) values (new.id) on conflict (user_id) do nothing;
  insert into public.member_profiles(user_id, full_name)
  values (new.id, coalesce(nullif(new.raw_user_meta_data->>'full_name', ''), ''))
  on conflict (user_id) do nothing;
  return new;
end;
$$;

drop trigger if exists on_auth_user_created_nexora on auth.users;
create trigger on_auth_user_created_nexora
  after insert on auth.users for each row execute procedure public.create_member_records();

create or replace function public.submit_membership_application(
  p_preferred_department_id uuid,
  p_skills text[],
  p_experience_summary text
)
returns uuid language plpgsql security definer set search_path = public
as $$
declare
  applicant uuid := auth.uid();
  application_id uuid;
begin
  if applicant is null then raise exception 'Authentication required'; end if;
  if not exists (select 1 from public.departments where id = p_preferred_department_id and is_active) then
    raise exception 'Choose an active department';
  end if;
  if not exists (select 1 from public.member_profiles where user_id = applicant and char_length(trim(full_name)) >= 2) then
    raise exception 'Complete your profile before applying';
  end if;
  if coalesce(array_length(p_skills, 1), 0) > 20 or exists (select 1 from unnest(coalesce(p_skills, '{}'::text[])) s where char_length(trim(s)) > 100) then
    raise exception 'List up to 20 skills, each no longer than 100 characters';
  end if;
  if exists (select 1 from public.member_accounts where user_id = applicant and membership_status in ('approved', 'active_member', 'suspended')) then
    raise exception 'This account already has an approved membership';
  end if;
  if exists (select 1 from public.membership_applications where applicant_id = applicant and status in ('submitted', 'under_review', 'skill_verification_pending')) then
    raise exception 'An application is already being reviewed';
  end if;

  insert into public.membership_applications(applicant_id, preferred_department_id, skills, experience_summary)
  values (
    applicant,
    p_preferred_department_id,
    coalesce((select array_agg(trim(s)) from unnest(coalesce(p_skills, '{}'::text[])) s where trim(s) <> ''), '{}'::text[]),
    left(coalesce(p_experience_summary, ''), 5000)
  ) returning id into application_id;

  update public.member_accounts set membership_status = 'application_submitted', updated_at = now()
  where user_id = applicant;
  insert into public.audit_logs(actor_id, action, entity_type, entity_id)
  values (applicant, 'membership.application_submitted', 'membership_application', application_id::text);
  return application_id;
end;
$$;

create or replace function public.review_membership_application(
  p_application_id uuid,
  p_decision text,
  p_department_id uuid default null,
  p_designation_id uuid default null,
  p_review_notes text default ''
)
returns void language plpgsql security definer set search_path = public
as $$
declare
  actor uuid := auth.uid();
  application_row public.membership_applications%rowtype;
  next_membership_id text;
begin
  if actor is null or not public.is_platform_admin() then raise exception 'Administrator access required'; end if;
  if p_decision is null or p_decision not in ('under_review', 'skill_verification_pending', 'approved', 'rejected') then
    raise exception 'Unsupported review decision';
  end if;
  select * into application_row from public.membership_applications where id = p_application_id for update;
  if not found then raise exception 'Application not found'; end if;
  if application_row.status in ('approved', 'rejected') then raise exception 'Application has already been closed'; end if;

  if p_decision = 'approved' then
    if p_department_id is null or p_designation_id is null then raise exception 'Choose an approved department and designation'; end if;
    if not exists (
      select 1 from public.designations d
      where d.id = p_designation_id and d.department_id = p_department_id and d.is_active
    ) then raise exception 'The designation must be active and belong to the selected department'; end if;
    next_membership_id := 'NXR-' || to_char(now() at time zone 'UTC', 'YY') || '-' || lpad(nextval('public.membership_number_seq')::text, 6, '0');
    update public.member_accounts set
      role = coalesce(role, 'community_member'), membership_status = 'active_member',
      membership_id = next_membership_id, department_id = p_department_id,
      designation_id = p_designation_id, updated_at = now()
    where user_id = application_row.applicant_id;
  else
    update public.member_accounts set membership_status = case when p_decision = 'rejected' then 'application_rejected' else p_decision end, updated_at = now()
    where user_id = application_row.applicant_id;
  end if;

  update public.membership_applications set
    status = p_decision,
    review_notes = left(coalesce(p_review_notes, ''), 3000),
    reviewed_by = actor,
    reviewed_at = now(),
    updated_at = now()
  where id = p_application_id;

  insert into public.audit_logs(actor_id, action, entity_type, entity_id, details)
  values (actor, 'membership.application_' || p_decision, 'membership_application', p_application_id::text,
    jsonb_build_object('applicant_id', application_row.applicant_id, 'membership_id', next_membership_id));
end;
$$;

create or replace function public.set_member_role(p_user_id uuid, p_role text)
returns void language plpgsql security definer set search_path = public
as $$
declare
  actor uuid := auth.uid();
  previous_role text;
begin
  if actor is null or public.current_user_role() <> 'super_admin' then raise exception 'Super administrator access required'; end if;
  if p_role is null or p_role not in ('super_admin', 'community_admin', 'department_head', 'business_development', 'community_member', 'project_manager') then
    raise exception 'Unsupported member role';
  end if;
  select role into previous_role from public.member_accounts where user_id = p_user_id for update;
  if not found then raise exception 'Member account not found'; end if;
  update public.member_accounts set role = p_role, updated_at = now() where user_id = p_user_id;
  insert into public.audit_logs(actor_id, action, entity_type, entity_id, details)
  values (actor, 'member.role_changed', 'member_account', p_user_id::text,
    jsonb_build_object('previous_role', previous_role, 'new_role', p_role));
end;
$$;

alter table public.departments enable row level security;
alter table public.designations enable row level security;
alter table public.member_accounts enable row level security;
alter table public.member_profiles enable row level security;
alter table public.membership_applications enable row level security;
alter table public.audit_logs enable row level security;

create policy departments_read_active on public.departments for select
  using (is_active or public.is_platform_admin());
create policy departments_admin_insert on public.departments for insert
  with check (public.is_platform_admin());
create policy departments_admin_update on public.departments for update
  using (public.is_platform_admin()) with check (public.is_platform_admin());
create policy departments_admin_delete on public.departments for delete
  using (public.current_user_role() = 'super_admin');

create policy designations_read_active on public.designations for select
  using (is_active or public.is_platform_admin());
create policy designations_admin_insert on public.designations for insert
  with check (public.is_platform_admin());
create policy designations_admin_update on public.designations for update
  using (public.is_platform_admin()) with check (public.is_platform_admin());
create policy designations_admin_delete on public.designations for delete
  using (public.current_user_role() = 'super_admin');

create policy member_accounts_self_or_admin_read on public.member_accounts for select
  using (user_id = auth.uid() or public.is_platform_admin());

create policy member_profiles_self_or_admin_read on public.member_profiles for select
  using (user_id = auth.uid() or public.is_platform_admin());
create policy member_profiles_self_update on public.member_profiles for update
  using (user_id = auth.uid()) with check (user_id = auth.uid());
create policy member_profiles_admin_update on public.member_profiles for update
  using (public.is_platform_admin()) with check (public.is_platform_admin());

create policy applications_self_or_admin_read on public.membership_applications for select
  using (applicant_id = auth.uid() or public.is_platform_admin());
create policy audit_admin_read on public.audit_logs for select
  using (public.current_user_role() = 'super_admin');

revoke all on public.audit_logs from anon, authenticated;
grant select on public.audit_logs to authenticated;
grant select, insert, update, delete on public.departments, public.designations to authenticated;
grant select on public.member_accounts to authenticated;
grant select, update on public.member_profiles to authenticated;
grant select on public.membership_applications to authenticated;
revoke all on sequence public.membership_number_seq from public, anon, authenticated;
revoke all on function public.submit_membership_application(uuid, text[], text) from public, anon;
revoke all on function public.review_membership_application(uuid, text, uuid, uuid, text) from public, anon;
revoke all on function public.set_member_role(uuid, text) from public, anon;
revoke all on function public.current_user_role() from public, anon;
grant execute on function public.submit_membership_application(uuid, text[], text) to authenticated;
grant execute on function public.review_membership_application(uuid, text, uuid, uuid, text) to authenticated;
grant execute on function public.set_member_role(uuid, text) to authenticated;
grant execute on function public.current_user_role() to authenticated;

insert into public.departments (name, description) values
  ('Software Development', 'Build and maintain digital products.'),
  ('Quality Engineering', 'Make products reliable, accessible and ready to ship.'),
  ('UI/UX Design', 'Research and design clear, useful experiences.'),
  ('Business Analysis', 'Turn goals and needs into practical requirements.'),
  ('Project Management', 'Coordinate delivery and help teams work well together.'),
  ('Digital Marketing', 'Help the right people discover useful products.'),
  ('Sales and Business Development', 'Build trusted client relationships and opportunities.'),
  ('Content and Media', 'Create useful stories, learning and media.'),
  ('Data and AI', 'Apply data and AI to real product and business problems.'),
  ('Operations', 'Build the practices that support a healthy community.')
on conflict (name) do nothing;

insert into public.designations (department_id, name, kind, description)
select d.id, v.name, 'professional_skill', v.description
from (values
  ('Software Development', 'Associate Developer', 'Demonstrated foundational software development skills.'),
  ('Software Development', 'Software Developer', 'Demonstrated ability to build and maintain software.'),
  ('Software Development', 'Senior Software Developer', 'Advanced delivery and technical collaboration experience.'),
  ('Software Development', 'Technical Architect', 'Demonstrated system design and technical leadership.'),
  ('Quality Engineering', 'Associate QA Engineer', 'Foundational software quality skills.'),
  ('Quality Engineering', 'QA Engineer', 'Demonstrated test planning and quality practice.'),
  ('Quality Engineering', 'Automation Engineer', 'Demonstrated automated testing skills.'),
  ('UI/UX Design', 'Product Designer', 'Demonstrated product design practice.'),
  ('Business Analysis', 'Business Analyst', 'Demonstrated requirements and stakeholder practice.'),
  ('Project Management', 'Project Manager', 'Demonstrated project coordination and delivery practice.'),
  ('Sales and Business Development', 'Business Development Associate', 'Demonstrated opportunity discovery and client communication.'),
  ('Sales and Business Development', 'Business Development Manager', 'Demonstrated business development and relationship leadership.')
) as v(department_name, name, description)
join public.departments d on d.name = v.department_name
on conflict (department_id, name) do nothing;
