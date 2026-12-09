import Link from "next/link";
import { PublicLayout } from "@/components/brand";

export type ContentPageData = {
  eyebrow: string;
  title: string;
  intro: string;
  sections: { title: string; body: string; bullets?: string[] }[];
  cta?: { title: string; body: string; label: string; href: string };
};

export function ContentPage({ data }: { data: ContentPageData }) {
  return <PublicLayout><main>
    <header className="subpage-hero"><div className="container"><span className="eyebrow">{data.eyebrow}</span><h1>{data.title}</h1><p>{data.intro}</p></div></header>
    <section className="section"><div className="container content-narrow">{data.sections.map((section)=><article key={section.title}><h2>{section.title}</h2><p>{section.body}</p>{section.bullets && <ul>{section.bullets.map((item)=><li key={item}>{item}</li>)}</ul>}</article>)}
      {data.cta && <div className="dark-cta" style={{ marginTop: 52 }}><div><h2>{data.cta.title}</h2><p>{data.cta.body}</p></div><Link className="button lime" href={data.cta.href}>{data.cta.label} <span>↗</span></Link></div>}
    </div></section>
  </main></PublicLayout>;
}
