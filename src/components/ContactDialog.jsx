import React, {useEffect, useRef, useState} from 'react';
import {ArrowUpRight, Check, X} from 'lucide-react';
import SocialLinks from './SocialLinks';

const intents = {
  pilot: {
    close: 'Close pilot waitlist',
    eyebrow: 'LIVE PILOTS',
    heading: <>Join the list.<br/>We’ll be in touch.</>,
    intro: 'Tell us about your store. We’ll email you if a pilot is a fit.',
    form: 'pilot',
    submit: 'Join the waitlist',
    successTitle: 'You’re on the list.',
    successBody: 'Thanks for telling us about your store. You’re on the pilot list. This isn’t a booked install.',
    status: 'We’ll use these details only to follow up about a live pilot. Joining the list doesn’t book an install.',
    placeholder: 'Your cameras, your store, or why a live pilot would help.',
  },
  walkthrough: {
    close: 'Close walkthrough request',
    eyebrow: 'LET’S TALK ABOUT YOUR STORE',
    heading: <>Your store.<br/>Our starting point.</>,
    intro: 'Tell us a little about your setup. We’ll follow up to find a time that works.',
    form: 'walkthrough',
    submit: 'Request a walkthrough',
    successTitle: 'Request received.',
    successBody: 'Thanks for telling us about your store. We’ll follow up by email to arrange a walkthrough.',
    status: 'We’ll use these details to reply to your inquiry. This requests a walkthrough; it doesn’t book an appointment.',
    placeholder: 'Your cameras, your store, or what you’d like to see.',
  },
};

export default function ContactDialog({intent = 'walkthrough', onClose}) {
  const copy = intents[intent] ?? intents.walkthrough;
  const dialogRef = useRef(null);
  const [status, setStatus] = useState('idle');
  const busy = status === 'sending';
  useEffect(() => {
    const previous = document.activeElement;
    const dialog = dialogRef.current;
    dialog.showModal();
    dialog.querySelector('input[name="name"]')?.focus();
    return () => {dialog.close(); previous?.focus();};
  }, []);
  async function submit(event) {
    event.preventDefault();
    if (busy) return;
    const body = new URLSearchParams(new FormData(event.currentTarget)).toString();
    setStatus('sending');
    try {
      const response = await fetch('/', {
        method: 'POST',
        headers: {'Content-Type': 'application/x-www-form-urlencoded'},
        body,
        signal: AbortSignal.timeout(20000),
      });
      const html = await response.text();
      // A static/dev SPA fallback returning 200 is not a form receipt.
      if (!response.ok || /id=["']root["']/.test(html)) throw new Error('Form not received');
      setStatus('sent');
    } catch {
      setStatus('error');
    }
  }
  return <dialog ref={dialogRef} aria-labelledby="contact-heading"
    onCancel={event => {if (busy) event.preventDefault(); else onClose();}}
    onClick={event => {if (event.target === event.currentTarget && !busy) onClose();}}>
    <button className="dialog-close" type="button" onClick={onClose} disabled={busy} aria-label={copy.close}><X/></button>
    <div className="eyebrow">{copy.eyebrow}</div>
    <h2 id="contact-heading">{copy.heading}</h2>
    {status === 'sent' ? <div className="contact-success" role="status">
      <Check size={28}/><h3>{copy.successTitle}</h3>
      <p>{copy.successBody}</p>
      <div className="contact-follow"><p>Until then, follow along.</p><SocialLinks size={18}/></div>
      <button type="button" className="button primary" onClick={onClose}>Back to Tytis <ArrowUpRight size={18}/></button>
    </div> : <>
      <p>{copy.intro}</p>
      <form name={copy.form} method="POST" data-netlify="true" netlify-honeypot="bot-field" onSubmit={submit} aria-busy={busy}>
        <input type="hidden" name="form-name" value={copy.form}/>
        <p hidden><label>Leave this blank<input name="bot-field" tabIndex="-1" autoComplete="off"/></label></p>
        <label>Your name<input name="name" autoComplete="name" maxLength="120" required disabled={busy}/></label>
        <label>Email<input name="email" type="email" autoComplete="email" maxLength="254" required disabled={busy}/></label>
        <label>Store name<input name="store" autoComplete="organization" maxLength="160" required disabled={busy}/></label>
        <label>Anything we should know? <span>(optional)</span><textarea name="message" rows="3" maxLength="4000" placeholder={copy.placeholder} disabled={busy}/></label>
        <button className="button primary" type="submit" disabled={busy}>{busy ? 'Sending your request…' : copy.submit}<ArrowUpRight size={18}/></button>
        {status === 'error' && <p className="form-error" role="alert">Your request wasn’t confirmed. Please try again, or email <a href="mailto:donovan.butler@tytis.io">donovan.butler@tytis.io</a>.</p>}
        <p className="form-status">{copy.status}</p>
      </form>
    </>}
  </dialog>;
}
