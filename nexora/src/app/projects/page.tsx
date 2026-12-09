import type { Metadata } from "next";
import { ContentPage } from "@/components/content-page";
export const metadata: Metadata = { title: "Projects and case studies" };
export default function ProjectsPage() { return <ContentPage data={{ eyebrow:"Projects and case studies", title:"Good work happens when the right people choose to build together.", intro:"NEXORA forms project teams around real client needs and the skills, experience and availability of its members.", sections:[
  {title:"A considered project lifecycle",body:"Opportunities are reviewed, scoped and discussed with clients before a team is formed. Members are invited based on relevant skills and can decide whether the opportunity fits."},
  {title:"Clear agreements before delivery",body:"Project scope, deliverables, responsibilities, timelines and any paid compensation are agreed before the team begins work. Teams then coordinate delivery and review the work together."},
  {title:"Public case studies",body:"Approved case studies will be shared here when completed work can be described publicly and the client has agreed to publication. No client project is represented as delivered on this page today."}
],cta:{title:"Have a project in mind?",body:"Share an opportunity with the NEXORA community team.",label:"Bring an opportunity",href:"/business"}}}/>; }
