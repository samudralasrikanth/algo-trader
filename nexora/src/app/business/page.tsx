import type { Metadata } from "next";
import { ContentPage } from "@/components/content-page";
export const metadata: Metadata = { title: "Bring an opportunity" };
export default function BusinessPage() { return <ContentPage data={{ eyebrow:"For clients and partners", title:"Bring a real opportunity. We’ll explore the right team together.", intro:"NEXORA connects client needs with a community of people who bring different skills, experience and perspectives.", sections:[
  {title:"Start with the problem",body:"Share what you are trying to achieve, the context, expected outcomes, desired timeline and any constraints. A member of the community can help clarify the opportunity before a proposal is prepared."},
  {title:"Build a suitable team",body:"For an approved project, the company considers relevant verified skills and stated availability. Invited members decide for themselves whether they want to participate. Matching recommendations support human review; they do not automatically reject people."},
  {title:"Agree a clear scope",body:"Before work begins, the client and project team agree deliverables, responsibilities, schedule, budget and payment milestones. No project volume or delivery date is promised until the engagement is confirmed."},
  {title:"Opportunity intake",body:"The business development and CRM workflow is planned for a later phase. Until it is available, the website does not collect or store project leads. Contact details for an operating NEXORA intake team should be added before this page is published publicly."}
]}}/>; }
