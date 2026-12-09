import Link from "next/link";
import { Brand } from "@/components/brand";
import { signOutAction } from "@/app/actions";
import { requireAdmin } from "@/lib/data";

export default async function AdminLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  const { configured, user, account } = await requireAdmin();
  return <div className="portal-shell">
    <aside className="portal-sidebar"><Brand/>
      <div className="portal-nav-label">Administration</div><nav className="portal-nav">
        <Link className="active" href="/admin"><span className="portal-nav-icon">▦</span>Overview & reviews</Link>
        <Link href="/admin/structure"><span className="portal-nav-icon">⌘</span>Departments & designations</Link>
        {account?.role === "super_admin" && <Link href="/admin/roles"><span className="portal-nav-icon">♙</span>Member roles</Link>}
      </nav>
      <div className="portal-nav-label">Community</div><nav className="portal-nav"><Link href="/portal"><span className="portal-nav-icon">◉</span>Member portal</Link></nav>
      <div className="sidebar-bottom"><form action={signOutAction}><button className="button outline small" style={{ width: "100%" }}>Sign out</button></form></div>
    </aside>
    <section className="portal-main"><header className="portal-topbar"><span className="portal-topbar-label">Community / <strong style={{ color: "#36473c" }}>Administration</strong></span><span className="portal-topbar-label">{configured ? user?.email : "Supabase setup needed"}</span></header><main className="portal-main-inner">{children}</main></section>
  </div>;
}
