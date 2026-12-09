# NEXORA

NEXORA is a community-driven virtual company platform. Membership is continuous; project participation is optional and opportunity-based. A designation records verified skill or community responsibility and does not imply employment or guaranteed income.

This directory is an isolated product app. It does not replace or modify the existing NEXUS trading terminal.

## Phase 1 scope

- Public company website and membership application
- Supabase email/password authentication
- Member profile and membership status dashboard
- Administrator application review and approval
- Configurable departments and designations
- PostgreSQL row-level security and audit records

## Visual references

The interface uses [React Bits](https://reactbits.dev/) as a reference for editable, restrained motion; [MotionSites](https://motionsites.ai/) for expressive landing-page composition; and [21st.dev](https://21st.dev/) for polished, reusable interaction patterns. NEXORA uses original components and a distinct forest, mint and lime palette.

Later phases can add skill assessment, directory, CRM, project matching, workspaces, compensation, and analytics.

## Architecture

```mermaid
flowchart LR
  Visitor[Public visitor] --> Next[Next.js App Router]
  Member[Member / applicant] --> Next
  Admin[Platform administrator] --> Next
  Next --> Auth[Supabase Auth]
  Next --> Server[Server components and server actions]
  Server --> PG[(Supabase PostgreSQL + RLS)]
  PG --> Audit[Append-only audit log]
```

The browser never receives a service-role key. Authenticated server actions validate input, use the signed-in Supabase session, and rely on RLS. A SQL RPC performs membership review as one transaction so the application, member status, designation and audit event cannot drift apart.

## Data model / ERD

```mermaid
erDiagram
  AUTH_USERS ||--|| MEMBER_ACCOUNTS : has
  AUTH_USERS ||--|| MEMBER_PROFILES : has
  AUTH_USERS ||--o{ MEMBERSHIP_APPLICATIONS : submits
  DEPARTMENTS ||--o{ DESIGNATIONS : contains
  DEPARTMENTS ||--o{ MEMBER_ACCOUNTS : assigned_to
  DESIGNATIONS ||--o{ MEMBER_ACCOUNTS : assigned_to
  MEMBERSHIP_APPLICATIONS }o--|| DEPARTMENTS : prefers
  MEMBERSHIP_APPLICATIONS }o--o| DESIGNATIONS : approved_as
  AUTH_USERS ||--o{ AUDIT_LOGS : acts

  MEMBER_ACCOUNTS {
    uuid user_id PK
    text role
    text membership_status
    text membership_id UK
    uuid department_id FK
    uuid designation_id FK
  }
  MEMBER_PROFILES {
    uuid user_id PK
    text full_name
    text biography
    text location
    int experience_years
    text availability
    text visibility
  }
  MEMBERSHIP_APPLICATIONS {
    uuid id PK
    uuid applicant_id FK
    uuid preferred_department_id FK
    text[] skills
    text experience_summary
    text status
    timestamptz created_at
  }
```

## User journeys

```mermaid
flowchart LR
  V[Visit public site] --> A[Create account and verify email]
  A --> P[Complete profile and choose department]
  P --> S[Submit membership application]
  S --> R[Administrator reviews]
  R -->|Needs verification| I[Skill verification pending]
  I --> R
  R -->|Approve| M[Active member + membership ID + designation]
  R -->|Decline| D[Application declined with status]
  M --> U[Remain a member and set availability]
  U --> O[Consider opportunities when invited]
```

```mermaid
flowchart TD
  SA[Super administrator] --> CA[Community administrator]
  SA --> DH[Department head]
  SA --> PM[Project manager]
  SA --> BD[Business development member]
  SA --> CM[Community member]
  CA --> Review[Membership review and onboarding]
  DH --> Department[Department roster and recommendations]
  PM --> Project[Project team and delivery]
  BD --> Leads[Client leads and proposals]
  CM --> Profile[Own profile and optional participation]
```

## Role and permission matrix

| Capability | Super admin | Community admin | Department head | Project manager | Business development | Member |
|---|---:|---:|---:|---:|---:|---:|
| Organization settings and role assignment | Full | — | — | — | — | — |
| Review membership applications | Full | Full | Recommend | — | — | Submit own |
| Manage departments and designations | Full | Full | Recommend | — | — | Read active |
| Edit member profile | Any | Onboarding support | Own department recommendation | Project context | Own | Own |
| View private client details | Full | As assigned | As assigned | Assigned projects | Own leads | — |
| Create and manage projects | Full | — | Recommend talent | Assigned projects | Submit opportunities | Express interest |
| Financial reports and payment records | Full | — | — | Assigned project scope | Acquisition records | Own agreed payments |
| Audit log | Full | Limited | — | — | — | — |

Phase 1 implements the first three capabilities, profile self-service, and application review. The remaining permissions are documented for later phases and are not exposed as working controls yet.

## UI sitemap

```text
Public
├── Home
├── About
├── How it works
├── Departments
├── Community members (phase 2 directory)
├── Projects and case studies (curated public content)
├── Join the community → account / application
├── Business opportunities → contact form
├── Contact
├── Privacy policy
└── Terms

Member portal
├── Dashboard
├── My profile
├── My designation and membership status
├── Company directory (phase 2)
├── Opportunities / projects (phase 3)
└── Knowledge base and community (phase 2)

Administration
├── Membership applications
├── Departments
├── Designations
├── Member roles (super administrator)
└── Audit history (phase 2)
```

## Local setup

1. Create a Supabase project and apply `supabase/migrations/0001_phase1.sql`.
2. Copy `.env.example` to `.env.local` and set the Supabase URL and anon key.
3. Configure Supabase Auth email confirmation and the allowed local redirect URL.
4. Create your first account, then promote it once in the Supabase SQL editor:

   ```sql
   update public.member_accounts
   set role = 'super_admin'
   where user_id = 'YOUR_AUTH_USER_UUID';
   ```

5. Install dependencies and start the app:

   ```sh
   npm install
   npm run dev
   ```

Without Supabase environment variables, the public pages remain available and authenticated areas show setup guidance. The application does not use mock credentials or claim that an application has been saved when the backend is unavailable.

## Product language

Use “community membership,” “verified designation,” “project invitation,” and “agreed project compensation.” Do not imply that membership is employment, that work is compulsory, or that income or project availability is guaranteed.
