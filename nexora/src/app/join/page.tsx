import type { Metadata } from "next";
import Link from "next/link";
import { PublicLayout } from "@/components/brand";
import { Notice } from "@/components/notice";
import { signUpAction } from "@/app/actions";

export const metadata: Metadata = { title: "Join the community" };

export default function JoinPage({ searchParams }: { searchParams: { error?: string; sent?: string } }) {
  return <PublicLayout><main className="auth-wrap">
    <section className="auth-panel"><form className="form" action={signUpAction}>
      <span className="eyebrow">Start with your identity</span><h1>Join the community</h1>
      <p className="form-intro">Create your account first. You’ll add your profile and choose a department next.</p>
      <Notice error={searchParams.error} sent={searchParams.sent}/>
      <div className="field"><label htmlFor="full_name">Full name</label><input id="full_name" name="full_name" autoComplete="name" required minLength={2} maxLength={100} placeholder="How people know you"/></div>
      <div className="field"><label htmlFor="email">Email address</label><input id="email" name="email" type="email" autoComplete="email" required placeholder="you@example.com"/></div>
      <div className="field"><label htmlFor="password">Create a password</label><input id="password" name="password" type="password" autoComplete="new-password" minLength={10} required placeholder="At least 10 characters"/><span className="field-help">We’ll email you a verification link before your profile is active.</span></div>
      <button className="button" type="submit">Create account <span>↗</span></button>
      <p className="form-foot">Already have an account? <Link className="text-link" href="/sign-in">Sign in</Link></p>
      <p className="required-note">Community membership is not employment. Project participation is optional and project compensation is agreed separately.</p>
    </form></section>
    <aside className="auth-aside"><div><span className="eyebrow" style={{ color: "#c5e86c" }}>NEXORA community</span><h2>Build a professional identity that stays yours.</h2><p>Your membership continues between projects. Share your skills, build connections and choose opportunities that fit.</p></div><p>Belong to the company. Build your skills. Contribute when opportunities arrive. Grow together.</p></aside>
  </main></PublicLayout>;
}
