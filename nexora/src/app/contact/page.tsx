import type { Metadata } from "next";
import { ContentPage } from "@/components/content-page";
export const metadata: Metadata = { title: "Contact" };
export default function ContactPage() { return <ContentPage data={{ eyebrow:"Contact", title:"Let’s start a conversation.", intro:"NEXORA is building a community where people can grow their professional identity and choose when to contribute.", sections:[
  {title:"Membership questions",body:"For Phase 1, account creation and membership applications are handled through the community portal. Sign in to update your profile or view your application status.",bullets:["New members can start an application from the Join page.","Members can update availability at any time.","An application review does not create an employment relationship."]},
  {title:"Project opportunities",body:"The client opportunity intake and CRM workflow are scheduled for a later phase. Add the company’s verified contact email and intake process here before the public launch."},
  {title:"Company details",body:"NEXORA is a working product name. Legal entity details, the operating company address and official contact information should be confirmed and published before accepting client projects."}
],cta:{title:"Already ready to join?",body:"Create an account and tell us about the skills you want to share.",label:"Join NEXORA",href:"/join"}}}/>; }
