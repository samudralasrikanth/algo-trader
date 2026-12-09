import Link from "next/link";
import { PublicLayout } from "@/components/brand";

const steps = [
  ["01", "Join the community", "Create a profile and tell us about the skills you want to bring."],
  ["02", "Verify your strengths", "Share relevant work and complete a transparent skills review."],
  ["03", "Build your identity", "Receive a designation that reflects verified skills or community responsibility."],
  ["04", "Choose opportunities", "When a suitable project arrives, decide whether you want to take part."],
];
const departments = [
  ["⌘", "Software Development", "Build thoughtful digital products and systems."],
  ["◇", "UI/UX Design", "Make useful experiences clear and human."],
  ["✓", "Quality Engineering", "Help teams ship with confidence."],
  ["▤", "Business Analysis", "Turn goals into shared, practical plans."],
  ["↗", "Business Development", "Find opportunities and build trusted relationships."],
  ["✳", "Data and AI", "Apply data and AI to real problems."],
];

export default function HomePage() {
  return <PublicLayout>
    <main>
      <section className="hero"><div className="container hero-grid">
        <div><span className="eyebrow"><span className="eyebrow-dot"/>A community-driven company</span>
          <h1>One community.<br/><em>Room to grow.</em></h1>
          <p className="hero-copy">Bring your skills, build your professional identity and collaborate with talented people. When real opportunities arrive, choose whether you want to contribute.</p>
          <div className="hero-actions"><Link className="button" href="/join">Join the community <span>↗</span></Link><Link className="button outline" href="/business">Bring an opportunity</Link></div>
          <p className="hero-note">Membership is not employment. Project work is optional, and compensation is agreed before a project begins.</p>
        </div>
        <div className="hero-visual" aria-label="A collaborative NEXORA project team illustration">
          <div className="orbit"/>
          <div className="team-card"><div className="team-card-top"><span>Community project team</span><span className="live-chip">● forming</span></div><h3>Good work, done together.</h3><p>A flexible team comes together around a shared opportunity.</p>
            <div className="avatar-stack" aria-label="Four team members"><span className="avatar">AR</span><span className="avatar">SK</span><span className="avatar">MJ</span><span className="avatar">DV</span><span className="avatar more">+12</span></div>
            <div className="team-footer"><span>Participation by choice</span><strong>Shared purpose →</strong></div>
          </div>
          <div className="float-note a"><span className="float-icon">✦</span><div><strong>Verified strengths</strong><span>Skills with context</span></div></div>
          <div className="float-note b"><span className="float-icon">↗</span><div><strong>Opportunity based</strong><span>Say yes when it fits</span></div></div>
        </div>
      </div></section>
      <div className="container"><div className="trust-row"><strong>BUILT AROUND PEOPLE, NOT HEADCOUNT</strong><div className="trust-items"><span className="trust-item"><span className="check">✓</span> Your community membership stays yours</span><span className="trust-item"><span className="check">✓</span> Choose projects that fit</span><span className="trust-item"><span className="check">✓</span> Agree compensation before work</span></div></div></div>
      <section className="section"><div className="container"><div className="section-heading"><div><span className="eyebrow">A clear path, at your pace</span><h2>Belong first.<br/>Contribute when it fits.</h2></div><p>People remain part of the community between projects. Their professional identity and contribution history grow over time.</p></div>
        <div className="steps">{steps.map(([number,title,copy],i)=><article className="step-card" key={number}><span className="step-number">{number} / 04</span><div className="step-symbol">{["◎","✦","▤","↗"][i]}</div><h3>{title}</h3><p>{copy}</p></article>)}</div>
      </div></section>
      <section className="section white"><div className="container"><div className="section-heading"><div><span className="eyebrow">One company, many strengths</span><h2>Find your place to contribute.</h2></div><Link className="text-link" href="/departments">Explore departments →</Link></div>
        <div className="dept-grid">{departments.map(([icon,title,copy],i)=><article className="dept-card" key={title}><div className="dept-top"><span className="dept-symbol">{icon}</span><span className="dept-count">{String(i+1).padStart(2,"0")}</span></div><h3>{title}</h3><p>{copy}</p></article>)}</div>
      </div></section>
      <section className="section"><div className="container"><div className="dark-cta"><div><h2>Bring your skills.<br/>Keep your choices.</h2><p>Join a community that grows through shared work, mutual support and opportunity.</p></div><Link className="button lime" href="/join">Start your application <span>↗</span></Link></div></div></section>
    </main>
  </PublicLayout>;
}
