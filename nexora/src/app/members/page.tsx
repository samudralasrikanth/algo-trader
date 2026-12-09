import type { Metadata } from "next";
import { ContentPage } from "@/components/content-page";
export const metadata: Metadata = { title: "Community members" };
export default function MembersPage() { return <ContentPage data={{ eyebrow:"Community members", title:"Professional identities, built over time.", intro:"Our member directory is being shaped around consent and verified information.", sections:[
  {title:"A member-controlled directory",body:"When the directory launches, members will choose whether their profile is public, visible to the community or private. Private contact details will not be exposed to other members."},
  {title:"Context behind the skills",body:"Profiles will focus on verified skills, relevant experience, selected portfolio work and current availability. A designation describes demonstrated skills or community responsibility; it is not automatically an employment title."},
  {title:"Launching in a later phase",body:"Member search and the public profile directory are planned after the Phase 1 membership and profile foundation. The current site does not publish member information."}
],cta:{title:"Build your profile with us.",body:"Join the community and decide what you want to share.",label:"Join the community",href:"/join"}}}/>; }
