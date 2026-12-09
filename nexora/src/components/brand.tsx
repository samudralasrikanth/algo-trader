import Link from "next/link";

export function Brand({ compact = false }: { compact?: boolean }) {
  return <Link className="brand" href="/" aria-label="NEXORA home">
    <span className="brand-symbol" aria-hidden="true">✳</span>
    <span>NEXORA{!compact && <small>COMMUNITY COMPANY</small>}</span>
  </Link>;
}

export function PublicHeader() {
  return <header className="site-header"><div className="container" style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
    <Brand />
    <nav className="nav-links" aria-label="Main navigation">
      <Link href="/about">About</Link><Link href="/how-it-works">How it works</Link><Link href="/departments">Departments</Link><Link href="/members">Members</Link>
      <Link className="button small outline" href="/sign-in">Member sign in</Link><Link className="button small" href="/join">Join the community <span aria-hidden="true">↗</span></Link>
    </nav>
  </div></header>;
}

export function PublicFooter() {
  return <footer className="site-footer"><div className="container">
    <div className="footer-top"><div><Brand/><p className="footer-tagline">A place to build your professional identity, contribute by choice, and grow alongside a thoughtful community.</p></div>
      <div className="footer-links"><div className="footer-column"><strong>Explore</strong><Link href="/about">About NEXORA</Link><Link href="/how-it-works">How it works</Link><Link href="/departments">Departments</Link><Link href="/projects">Projects</Link></div><div className="footer-column"><strong>Get involved</strong><Link href="/join">Join the community</Link><Link href="/business">Bring an opportunity</Link><Link href="/contact">Contact us</Link></div><div className="footer-column"><strong>Policies</strong><Link href="/privacy">Privacy</Link><Link href="/terms">Terms</Link></div></div>
    </div>
    <div className="footer-bottom"><span>© {new Date().getFullYear()} NEXORA Community Platform</span><span>Membership is continuous. Project participation is optional and opportunity-based.</span></div>
  </div></footer>;
}

export function PublicLayout({ children }: { children: React.ReactNode }) {
  return <><PublicHeader/>{children}<PublicFooter/></>;
}
