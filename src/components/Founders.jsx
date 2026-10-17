import React from 'react';
import {UserRound} from 'lucide-react';
import {founders} from '../content/founders';
export default function Founders(){
 return <section id="founders" className="founders wrap section" aria-labelledby="founders-title">
  <div className="section-head reveal"><div className="eyebrow">THE PEOPLE BEHIND TYTIS</div>
   <h2 id="founders-title">A clearer vision.<br/><span>A personal commitment.</span></h2><p>Meet the founders building Tytis.</p></div>
  <div className="founder-grid">{founders.map(f=><article className="founder-card reveal" key={f.id}>
   <div className={`founder-portrait ${f.photo?'has-photo':''}`}>
    {f.photo?<img src={f.photo} alt={f.name} loading="lazy" width="600" height="750"/>:<>
     <div className="portrait-orbit" aria-hidden="true"><UserRound size={70} strokeWidth={.65}/></div>
     <span className="portrait-index" aria-hidden="true">{f.id}</span><span className="portrait-label">Portrait coming soon</span></>}
   </div><div className="founder-background"><p className="founder-role">{f.role}</p><h3>{f.name}</h3><p>{f.background}</p></div>
  </article>)}</div></section>;
}
