import type { Metadata } from "next";
import Link from "next/link";
import { PublicLayout } from "@/components/brand";
import { Notice } from "@/components/notice";
import { signInAction } from "@/app/actions";

export const metadata: Metadata = { title: "Member sign in" };

export default function SignInPage({ searchParams }: { searchParams: { error?: string } }) {
  return <PublicLayout><main className="auth-wrap">
    <section className="auth-panel"><form className="form" action={signInAction}>
      <span className="eyebrow">Member portal</span><h1>Welcome back.</h1><p className="form-intro">Sign in to your NEXORA community account.</p>
      <Notice error={searchParams.error}/>
      <div className="field"><label htmlFor="email">Email address</label><input id="email" name="email" type="email" autoComplete="email" required/></div>
      <div className="field"><label htmlFor="password">Password</label><input id="password" name="password" type="password" autoComplete="current-password" required/></div>
      <button className="button" type="submit">Sign in <span>→</span></button>
      <p className="form-foot">New to NEXORA? <Link className="text-link" href="/join">Join the community</Link></p>
    </form></section>
    <aside className="auth-aside"><div><span className="eyebrow" style={{ color: "#c5e86c" }}>Your community, at your pace</span><h2>Your place here remains, even between projects.</h2><p>Update your availability, keep your professional profile current and decide for yourself when an opportunity fits.</p></div><p>Community membership does not create an employment or salary commitment.</p></aside>
  </main></PublicLayout>;
}
