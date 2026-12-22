-- Private Creator Studio persistence. Isolated from NEXORA and trading tables.
create extension if not exists pgcrypto;

create table if not exists public.creator_owners (
  user_id uuid primary key references auth.users(id) on delete cascade,
  email text not null default '',
  is_active boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.creator_series (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references public.creator_owners(user_id) on delete cascade,
  name text not null check (char_length(name) between 1 and 120),
  niche text not null default '',
  language text not null default 'en-US',
  audience_region text not null default 'US',
  format text not null default 'vertical_short',
  duration_seconds integer not null default 45 check (duration_seconds between 30 and 60),
  voice_profile jsonb not null default '{}'::jsonb,
  visual_style text not null default '',
  caption_preferences jsonb not null default '{}'::jsonb,
  research_sources jsonb not null default '[]'::jsonb,
  daily_frequency integer not null default 1 check (daily_frequency between 0 and 10),
  monthly_budget numeric(12,2),
  timezone text not null default 'Asia/Kolkata',
  automation_mode text not null default 'review' check (automation_mode in ('manual','review','authorized')),
  is_active boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index if not exists creator_series_owner_idx on public.creator_series(owner_id, is_active);

create table if not exists public.creator_destinations (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references public.creator_owners(user_id) on delete cascade,
  series_id uuid not null references public.creator_series(id) on delete cascade,
  platform text not null check (platform in ('youtube','instagram','facebook')),
  account_id text not null,
  account_name text not null default '',
  permissions jsonb not null default '{}'::jsonb,
  timezone text not null default 'America/New_York',
  publish_schedule jsonb not null default '{}'::jsonb,
  automation_mode text not null default 'review' check (automation_mode in ('manual','review','authorized')),
  connection_status text not null default 'needs_reconnection' check (connection_status in ('connected','needs_reconnection','revoked','unverified')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique(owner_id, platform, account_id)
);
create index if not exists creator_destinations_series_idx on public.creator_destinations(series_id);

create table if not exists public.creator_projects (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references public.creator_owners(user_id) on delete cascade,
  series_id uuid not null references public.creator_series(id) on delete restrict,
  title text not null,
  status text not null default 'draft' check (status in ('draft','in_production','ready','archived')),
  current_version_id uuid,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index if not exists creator_projects_owner_idx on public.creator_projects(owner_id, updated_at desc);

create table if not exists public.creator_project_versions (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references public.creator_owners(user_id) on delete cascade,
  project_id uuid not null references public.creator_projects(id) on delete cascade,
  version_number integer not null check (version_number > 0),
  script text not null default '',
  scenes jsonb not null default '[]'::jsonb,
  metadata jsonb not null default '{}'::jsonb,
  material_hash text not null,
  created_at timestamptz not null default now(),
  unique(project_id, version_number)
);
create index if not exists creator_project_versions_project_idx on public.creator_project_versions(project_id, version_number desc);

alter table public.creator_projects
  drop constraint if exists creator_projects_current_version_fk,
  add constraint creator_projects_current_version_fk foreign key (current_version_id) references public.creator_project_versions(id) on delete set null;

create table if not exists public.creator_assets (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references public.creator_owners(user_id) on delete cascade,
  project_id uuid references public.creator_projects(id) on delete cascade,
  version_id uuid references public.creator_project_versions(id) on delete cascade,
  asset_kind text not null,
  availability text not null default 'mac_only' check (availability in ('mac_only','shared_storage','browser_preview')),
  local_path text,
  storage_path text,
  public_url text,
  rights jsonb not null default '{}'::jsonb,
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);
create index if not exists creator_assets_owner_idx on public.creator_assets(owner_id, created_at desc);

create table if not exists public.creator_jobs (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references public.creator_owners(user_id) on delete cascade,
  series_id uuid not null references public.creator_series(id) on delete restrict,
  project_id uuid not null references public.creator_projects(id) on delete cascade,
  version_id uuid not null references public.creator_project_versions(id) on delete restrict,
  platform text check (platform in ('youtube','instagram','facebook')),
  status text not null default 'queued' check (status in ('queued','claimed','rendering','waiting_footage','ready','awaiting_approval','approved','scheduled','uploading','processing','published','failed','interrupted','cancelled')),
  attempts integer not null default 0 check (attempts >= 0),
  max_attempts integer not null default 3 check (max_attempts between 1 and 10),
  lease_owner text,
  lease_expires_at timestamptz,
  output_metadata jsonb not null default '{}'::jsonb,
  last_error text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index if not exists creator_jobs_claim_idx on public.creator_jobs(status, lease_expires_at, created_at);
create index if not exists creator_jobs_owner_idx on public.creator_jobs(owner_id, updated_at desc);

create table if not exists public.creator_approvals (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references public.creator_owners(user_id) on delete cascade,
  job_id uuid not null references public.creator_jobs(id) on delete cascade,
  version_id uuid not null references public.creator_project_versions(id) on delete restrict,
  material_hash text not null,
  metadata jsonb not null default '{}'::jsonb,
  destinations jsonb not null default '[]'::jsonb,
  schedule jsonb not null default '{}'::jsonb,
  status text not null default 'pending' check (status in ('pending','approved','invalidated','revoked')),
  approved_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index if not exists creator_approvals_job_idx on public.creator_approvals(job_id, created_at desc);

create table if not exists public.creator_worker_runs (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid references public.creator_owners(user_id) on delete cascade,
  worker_id text not null,
  job_id uuid references public.creator_jobs(id) on delete set null,
  event text not null,
  status text,
  details jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);
create index if not exists creator_worker_runs_job_idx on public.creator_worker_runs(job_id, created_at desc);

create table if not exists public.creator_worker_tokens (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references public.creator_owners(user_id) on delete cascade,
  token_hash text not null unique,
  worker_id text not null,
  scopes text[] not null default '{jobs:claim,jobs:update}',
  is_active boolean not null default true,
  created_at timestamptz not null default now(),
  last_seen_at timestamptz
);

alter table public.creator_owners enable row level security;
alter table public.creator_series enable row level security;
alter table public.creator_destinations enable row level security;
alter table public.creator_projects enable row level security;
alter table public.creator_project_versions enable row level security;
alter table public.creator_assets enable row level security;
alter table public.creator_jobs enable row level security;
alter table public.creator_approvals enable row level security;
alter table public.creator_worker_runs enable row level security;
alter table public.creator_worker_tokens enable row level security;

create policy creator_owner_self on public.creator_owners for select to authenticated
  using (user_id = (select auth.uid()) and is_active);

create policy creator_series_owner on public.creator_series for all to authenticated
  using (owner_id = (select auth.uid())) with check (owner_id = (select auth.uid()));
create policy creator_destinations_owner on public.creator_destinations for all to authenticated
  using (owner_id = (select auth.uid())) with check (owner_id = (select auth.uid()));
create policy creator_projects_owner on public.creator_projects for all to authenticated
  using (owner_id = (select auth.uid())) with check (owner_id = (select auth.uid()));
create policy creator_versions_owner on public.creator_project_versions for all to authenticated
  using (owner_id = (select auth.uid())) with check (owner_id = (select auth.uid()));
create policy creator_assets_owner on public.creator_assets for all to authenticated
  using (owner_id = (select auth.uid())) with check (owner_id = (select auth.uid()));
create policy creator_jobs_owner on public.creator_jobs for all to authenticated
  using (owner_id = (select auth.uid())) with check (owner_id = (select auth.uid()));
create policy creator_approvals_owner on public.creator_approvals for all to authenticated
  using (owner_id = (select auth.uid())) with check (owner_id = (select auth.uid()));
create policy creator_worker_runs_owner on public.creator_worker_runs for all to authenticated
  using (owner_id = (select auth.uid())) with check (owner_id = (select auth.uid()));
create policy creator_worker_tokens_owner on public.creator_worker_tokens for all to authenticated
  using (owner_id = (select auth.uid())) with check (owner_id = (select auth.uid()));

revoke all on public.creator_worker_tokens from anon, authenticated;
