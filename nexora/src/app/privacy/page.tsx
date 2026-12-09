import type { Metadata } from "next";
import { ContentPage } from "@/components/content-page";
export const metadata: Metadata = { title: "Privacy policy" };
export default function PrivacyPage() { return <ContentPage data={{ eyebrow:"Privacy", title:"Your information should stay in your control.", intro:"This draft describes the Phase 1 profile and membership data flow. It needs review against the final legal entity, Supabase region, retention rules and applicable Indian privacy requirements before public launch.", sections:[
  {title:"Information collected in Phase 1",body:"When Supabase is configured, the platform stores account email and authentication metadata, profile details you submit, membership applications, skills you list, administrator decisions and audit events."},
  {title:"How information is used",body:"Information supports account access, membership review, profile maintenance and organization administration. Phase 1 does not expose private contact details through a member directory."},
  {title:"Your choices",body:"You can update your profile, change availability and set profile visibility. Account deactivation, export and deletion requests should be handled by an administrator until self-service controls are implemented."},
  {title:"Before launch",body:"Replace this draft with the operating entity’s approved policy, a privacy contact, retention and deletion periods, subprocessors, data region, user rights process and incident contact."}
]}}/>; }
