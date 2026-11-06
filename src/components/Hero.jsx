import React from 'react';
import {ArrowRight, ArrowUpRight, Play, Check} from 'lucide-react';

export default function Hero({onContact}) {
 return <section className="hero wrap">
  <div className="hero-top"><div className="eyebrow"><span className="coral-dot"/> BUILT FOR INDEPENDENT RETAIL</div><div className="edition">YOUR STORE. YOUR CALL.</div></div>
  <div className="hero-layout">
   <div className="hero-copy">
    <h1>Your cameras.<br/><span>A clearer case.</span></h1>
    <p className="hero-description">Find relevant footage. Bring clips, visit history, and notes together. Tytis connects the evidence with the compatible cameras you already have.</p>
    <div className="hero-actions"><button className="button primary" onClick={onContact}>Join the waitlist <ArrowUpRight size={18}/></button><a className="text-link" href="#demo">Watch the 30-second demo <ArrowRight size={16}/></a></div>
    <p className="hero-next-step">Tell us about your store. We’ll email you if a pilot is a fit.</p>
    <div className="hero-social-proof"><strong>Live pilots open</strong><small>Independent stores. No slot count.</small></div>
   </div>
   <figure className="hero-app-preview">
    <div className="hero-preview-bar"><span className="mini-brand">TYTIS / IN ACTION</span><span>ACTUAL APP</span></div>
    <a className="hero-preview-link" href="#demo" aria-label="Watch the 30-second Tytis product demo"><img src="/media/tytis-app-preview.jpg" alt="Tytis Review screen with recorded camera footage, events, and a timeline, from the public-data demo" fetchPriority="high"/><span className="hero-play"><Play size={18} fill="currentColor"/> Watch the walkthrough <span>00:30</span></span></a>
    <figcaption>Recorded in the Tytis app using public demo footage. The edited walkthrough shows an earlier interface.</figcaption>
    <div className="hero-preview-outcomes"><span><Check size={15}/> Review a match</span><span><Check size={15}/> Find footage</span><span><Check size={15}/> Build a case</span></div>
   </figure>
  </div>
  <div className="hero-benefits"><span><Check size={16}/> Compatible existing cameras</span><span><Check size={16}/> Core processing on site</span><span><Check size={16}/> Your team verifies matches</span></div>
 </section>;
}
