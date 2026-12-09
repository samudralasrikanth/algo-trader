import type { Metadata } from "next";
import { ContentPage } from "@/components/content-page";
export const metadata: Metadata = { title: "Terms and conditions" };
export default function TermsPage() { return <ContentPage data={{ eyebrow:"Terms", title:"A clear understanding of membership.", intro:"This draft explains the intended community model. It is not a substitute for terms reviewed by the operating company’s legal counsel.", sections:[
  {title:"Community membership",body:"Membership provides a professional community identity and access to platform features. Membership is not employment, a promise of work or a salary commitment."},
  {title:"Optional project participation",body:"Members may accept or decline a project invitation. Project work begins only after the project scope, responsibilities, timing and agreed compensation, if any, are documented."},
  {title:"Designations and profiles",body:"A designation reflects a reviewed skill or community role unless an actual employment arrangement is separately documented. Members are responsible for keeping submitted portfolio and experience information accurate and authorized for sharing."},
  {title:"Before launch",body:"The operating entity should review and replace this draft with complete provisions for platform use, intellectual property, confidentiality, project contracts, dispute handling, jurisdiction, termination and applicable law."}
]}}/>; }
