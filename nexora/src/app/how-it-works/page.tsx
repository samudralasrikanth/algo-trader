import type { Metadata } from "next";
import { ContentPage } from "@/components/content-page";
export const metadata: Metadata = { title: "How it works" };
export default function HowItWorksPage() { return <ContentPage data={{ eyebrow:"How it works", title:"A steady community. Flexible participation.", intro:"A simple path from joining the community to choosing a project that fits your skills and availability.", sections:[
  {title:"01 · Join and shape your profile",body:"Create an account, describe your experience, list your interests and choose a department. You decide what profile information to share."},
  {title:"02 · Verify skills and experience",body:"The community reviews your application against transparent criteria. Some designations may involve an assessment or conversation. Review outcomes should include useful context."},
  {title:"03 · Keep your identity, set your pace",body:"Approved members receive a unique membership ID and an appropriate designation. You remain a member even when your availability is limited or you are not taking on projects."},
  {title:"04 · Consider a project invitation",body:"When an opportunity matches a member's verified skills and stated availability, the team may invite them to discuss it. Each person can accept or decline without losing their place in the community."},
  {title:"05 · Agree the work before it begins",body:"Selected contributors form a project team. Scope, responsibilities, schedule and any compensation are agreed before work begins. After delivery, project contributions can become part of each member's history."}
],cta:{title:"Start with a profile.",body:"Tell us about the skills you want to bring and the community you want to join.",label:"Apply to join",href:"/join"}}}/>; }
