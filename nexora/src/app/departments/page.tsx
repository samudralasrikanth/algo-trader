import type { Metadata } from "next";
import { ContentPage } from "@/components/content-page";
export const metadata: Metadata = { title: "Departments" };
export default function DepartmentsPage() { return <ContentPage data={{ eyebrow:"Departments", title:"Many strengths. One shared company.", intro:"Departments bring people with related skills together for learning, community support and project collaboration.", sections:[
  {title:"Product and delivery",body:"Build thoughtful digital products from discovery through quality review.",bullets:["Software Development","Quality Engineering","UI/UX Design","Business Analysis","Project Management"]},
  {title:"Growth and communication",body:"Help the company find good opportunities and tell useful stories.",bullets:["Digital Marketing","Sales and Business Development","Content and Media"]},
  {title:"Insight and operations",body:"Support decisions, responsible experimentation and healthy day-to-day practices.",bullets:["Data and AI","Operations"]},
  {title:"A department is a community home",body:"Choosing a department helps us understand your interests. It does not promise work or lock you into one kind of contribution. Departments and designation criteria are configurable as the community grows."}
],cta:{title:"Find a department that feels right.",body:"You can tell us where you’d like to contribute when you apply.",label:"Join the community",href:"/join"}}}/>; }
