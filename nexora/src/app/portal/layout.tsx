import Link from "next/link";
import { Brand } from "@/components/brand";
import { signOutAction } from "@/app/actions";
import { requirePortalUser } from "@/lib/data";

export default async function PortalLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  const data = await requirePortalUser();
  const admin = data.account && ["super_admin", "community_admin"].includes(data.account.role);
  return <div className="portal-shell">
    <aside className="portal-sidebar"><Brand/>
      <div className="portal-nav-label">Your space</div><nav className="portal-nav">
        <Link className="active" href="/portal"><span className="portal-nav-icon">▦</span>Overview</Link>
        <Link href="/portal/profile"><span className="portal-nav-icon">◉</span>My profile</Link>
        <Link href="/portal/apply"><span className="portal-nav-icon">✦</span>Membership</Link>
      </nav>
      <div className="portal-nav-label">Coming into view</div><nav className="portal-nav">
        <Link href="/portal#future"><span className="portal-nav-icon">⌕</span>Company directory</Link>
        <Link href="/portal#future"><span className="portal-nav-icon">▤</span>Knowledge base</Link>
      </nav>
      {admin && <><div className="portal-nav-label">Administration</div><nav className="portal-nav"><Link href="/admin"><span className="portal-nav-icon">⚙</span>Admin workspace</Link><Link href="/admin/structure"><span className="portal-nav-icon">⌘</span>Departments & designations</Link></nav></>}
      <div className="sidebar-bottom"><form action={signOutAction}><button className="button outline small" style={{ width: "100%" }}>Sign out</button></form></div>
    </aside>
    <section className="portal-main"><header className="portal-topbar"><span className="portal-topbar-label">Community portal / <strong style={{ color: "#36473c" }}>My NEXORA</strong></span><span className="portal-topbar-label">{data.user?.email ?? "Supabase setup needed"}</span></header><main className="portal-main-inner">{children}</main></section>
  </div>;
}
