import React from 'react';
import {socials} from '../content/social';

export default function SocialLinks({className='', size=16}) {
 return <ul className={`social-links ${className}`.trim()} aria-label="Tytis on social media">
  {socials.map(s=><li key={s.id}><a href={s.url} target="_blank" rel="noopener noreferrer" aria-label={`Tytis on ${s.name} (opens in a new tab)`}>
   <svg viewBox="0 0 24 24" width={size} height={size} fill="currentColor" aria-hidden="true" focusable="false"><path d={s.path}/></svg>
  </a></li>)}
 </ul>;
}
