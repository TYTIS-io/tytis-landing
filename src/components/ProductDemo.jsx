import React,{useState} from 'react';
import {ArrowDownToLine,Play} from 'lucide-react';
const transcript=["1. Meet Tytis.", "Your cameras already see what happens. Tytis helps connect the moments: possible watchlist matches, relevant footage, and organized case evidence, in one workflow.", "2. A signal worth reviewing.", "Start with Alerts. Open a possible watchlist match and review the saved clip, the camera, and the time. Tytis brings the candidate to your attention.", "3. Your team makes the call.", "Compare the recorded face with the enrolled photo. Choose it's them, not them, or can't tell. A candidate match is a starting point, never proof of wrongdoing.", "4. Less scrubbing. More context.", "In Review, narrow the timeline by time, camera, and clothing. Here, a blue top search reduces the events, then opens recorded footage. Clothing helps find footage; it doesn't establish identity.", "5. Keep the story together.", "Open the person's case to bring visit history, relevant alerts, and preserved evidence together. Add notes so the context stays with the footage, instead of getting lost between shifts.", "6. Take the evidence forward.", "Case controls include export, renewal, and closure. Available clips and supporting records can travel together, with timestamps and custody information, when it's time to follow up.", "7. Local processing. Human judgment.", "Core processing runs on site with compatible cameras. Detected bystanders are blurred in alert clips, though detection can miss faces. Your team stays in control of verification.", "8. Connect the moments. Build the case.", "Tytis. Your cameras. A clearer case. Request a walkthrough, and let's see where it fits your store."];
export default function ProductDemo(){
 const [failed,setFailed]=useState(false);
 return <section id="demo" className="demo-section wrap section" aria-labelledby="demo-title">
  <div className="section-head reveal"><div className="eyebrow">SEE TYTIS IN ACTION</div>
   <h2 id="demo-title">From the alert.<br/><span>To the bigger picture.</span></h2>
   <p>A short walkthrough of the actual app.<br/>See how the moments come together.</p></div>
  <figure className="demo-player reveal"><div className="demo-player-top"><span><Play size={13} fill="currentColor"/> PRODUCT WALKTHROUGH</span><span>01:25 · CAPTIONS AVAILABLE</span></div>
   <video controls playsInline muted preload="none" poster="/media/tytis-demo-poster.jpg" aria-label="Tytis narrated product walkthrough" aria-describedby="demo-description" onError={()=>setFailed(true)}>
    <source src="/media/tytis-product-demo.mp4" type="video/mp4"/>
    <track kind="captions" src="/media/tytis-product-demo.vtt" srcLang="en" label="English" default/>
    Your browser cannot play this video. <a href="/media/tytis-product-demo.mp4">Download the walkthrough</a>.
   </video><figcaption id="demo-description">Recorded in the actual Tytis app using public demo footage. This edited walkthrough shows an earlier interface.</figcaption>
  </figure>
  {failed&&<p className="demo-error" role="status">The video could not load. Try again, or <a href="/media/tytis-product-demo.mp4" download>download the walkthrough</a>.</p>}
  <div className="demo-under"><div className="demo-topics"><span>Review a match</span><span>Find the footage</span><span>Build a case</span></div>
   <a className="text-link" href="/media/tytis-product-demo.mp4" download>Save the walkthrough <ArrowDownToLine size={15}/></a></div>
  <details className="demo-transcript"><summary>Read the video transcript</summary><div>{transcript.map((paragraph,i)=><p key={i}>{paragraph}</p>)}</div></details>
 </section>;
}
