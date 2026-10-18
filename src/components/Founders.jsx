import React from 'react';
import {ArrowUpRight, UserRound} from 'lucide-react';
import {founders} from '../content/founders';
export default function Founders(){
 return <section id="founders" className="founders wrap section" aria-labelledby="founders-title">
  <div className="section-head reveal"><div className="eyebrow">THE PEOPLE BEHIND TYTIS</div>
   <h2 id="founders-title">Built by people<br/><span>who know the work.</span></h2><p>Computer vision meets firsthand public safety experience.<br/>Together, Donovan and Mikyla are building clearer evidence tools for independent retailers.</p></div>
  <div className="founder-grid">{founders.map(f=><article className="founder-card reveal" key={f.id}>
   <div className={`founder-portrait ${f.photo?'has-photo':''}`}>
    {f.photo?<img src={f.photo} alt={f.name} loading="lazy" width="600" height="750"/>:<>
     <div className="portrait-orbit" aria-hidden="true"><UserRound size={70} strokeWidth={.65}/></div>
     <span className="portrait-index" aria-hidden="true">{f.id}</span><span className="portrait-label">Portrait coming soon</span></>}
   </div><div className="founder-background"><p className="founder-role">{f.role}</p><h3>{f.name}</h3>
    <p className="founder-focus">{f.focus}</p><p className="founder-bio">{f.background}</p>
    <a className="founder-link" href={f.linkedin} target="_blank" rel="noopener noreferrer" aria-label={`${f.name} on LinkedIn (opens in a new tab)`}>Connect on LinkedIn <ArrowUpRight size={15} aria-hidden="true"/></a>
   </div>
  </article>)}</div></section>;
}
