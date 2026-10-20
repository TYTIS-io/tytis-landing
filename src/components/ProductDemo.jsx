import React,{useState} from 'react';
import {ArrowDownToLine,Play} from 'lucide-react';
import demo from '../../docs/demo/demo-30.json';
const media='/media/tytis-demo-30';
export default function ProductDemo({onContact}){
 const [failed,setFailed]=useState(false),[finished,setFinished]=useState(false);
 return <section id="demo" className="demo-section wrap section" aria-labelledby="demo-title">
  <div className="section-head reveal"><div className="eyebrow">SEE TYTIS IN ACTION</div>
   <h2 id="demo-title">One story.<br/><span>Thirty seconds.</span></h2>
   <p>Spot a possible match. Find the footage.<br/>Keep the evidence together.</p></div>
  <figure className="demo-player reveal"><div className="demo-player-top"><span><Play size={13} fill="currentColor"/> TYTIS IN ACTION</span><span>00:30 · CAPTIONS AVAILABLE</span></div>
   <video controls playsInline preload="none" poster={`${media}-poster.jpg?v=fixed-framing`} aria-label="Tytis: 30-second narrated product demo" aria-describedby="demo-description" onError={()=>setFailed(true)} onPlay={()=>setFinished(false)} onEnded={()=>setFinished(true)}>
    <source src={`${media}.mp4?v=fixed-framing`} type="video/mp4"/>
    <track kind="captions" src={`${media}.vtt`} srcLang="en" label="English" default/>
    Your browser cannot play this video. <a href={`${media}.mp4?v=fixed-framing`}>Download the demo</a>.
   </video><figcaption id="demo-description">Actual Tytis app with public demo data. Edited screenshots and recorded playback; some interface details differ. AI narration.</figcaption>
  </figure>
  {failed&&<p className="demo-error" role="status">The video could not load. Try again, or <a href={`${media}.mp4?v=fixed-framing`} download>download the demo</a>.</p>}
  <div className="demo-under"><div className="demo-topics"><span>Review a match</span><span>Find the footage</span><span>Build a case</span></div>
   <a className="text-link" href={`${media}.mp4?v=fixed-framing`} download>Save the 30-second demo <ArrowDownToLine size={15}/></a></div>
  {finished&&onContact&&<div className="demo-under"><p>See how Tytis could fit your store.</p><button className="button primary" onClick={onContact}>Request a walkthrough</button></div>}
  <details className="demo-transcript"><summary>Read the transcript</summary><div>{demo.scenes.map(scene=><p key={scene.kind}>{scene.text}</p>)}<p><a className="text-link" href={`${media}-voiceover.txt`} download>Download the timed voiceover script <ArrowDownToLine size={15}/></a></p></div></details>
 </section>;
}
