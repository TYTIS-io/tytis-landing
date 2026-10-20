import React from 'react';

export default function Research() {
 return <section id="research" className="research wrap section" aria-labelledby="research-title">
  <div className="section-head reveal"><div className="eyebrow">WHAT WE HEARD / EXPLORATORY RESEARCH</div><h2 id="research-title">Beyond recording.<br/><span>Toward useful information.</span></h2><p>Our public-safety survey explored how people experience cameras, monitoring, and incident response.</p></div>
  <div className="research-grid reveal">
   <article className="research-stat"><span className="research-audience">FROM STUDENT RESPONDENTS</span><h3>A gap in monitoring.</h3><p>Students identified insufficient camera monitoring as a gap in campus safety more often than a lack of cameras.</p></article>
   <article className="research-stat"><span className="research-audience">FROM STUDENT RESPONDENTS</span><h3>A preference for timely alerts.</h3><p>Students more often chose real-time detection and alerts as what would make them feel more secure than cameras reviewed only after an incident.</p></article>
  </div>
  <div className="research-context"><p>These findings inform the questions we explore. Tytis brings footage search, possible watchlist matches, and case evidence into one workflow for independent retailers.</p><a className="text-link" href="#privacy">Explore our privacy approach <span aria-hidden="true">↗</span></a></div>
  <details className="research-method"><summary>About the survey and these findings</summary><div><p>Source: Tytis’s Public Safety &amp; Security Survey. Participants included college students, parents or guardians, a campus-safety/security respondent, retail employees, and people who selected “Other.” The findings above describe the student responses.</p><p>The monitoring question asked “What do you think is the biggest gap in campus safety right now?” Multiple selections were allowed. The alert question asked “Which would make you feel more secure on campus?” Respondents could choose real-time detection and alerts, after-incident review, or both.</p><p>This is exploratory research about reported perceptions and preferences, not a representative estimate of retailers or a test of Tytis’s performance. Survey dates, recruitment, and sampling methods are not included in the available summary. Research participation and product adoption are different measures.</p></div></details>
 </section>;
}
