/**
 * Bound to the private Tytis pilot waitlist spreadsheet.
 * Paste this file in Extensions > Apps Script. Do not put the secret here.
 *
 * Netlify's outgoing webhook POSTs the submission object as JSON.
 * Submitted fields are in data. created_at is the submission time.
 * Documented shape: https://docs.netlify.com/api/get-started/
 * The webhook body is that object: https://docs.netlify.com/deploy/deploy-notifications/
 *
 * Script property PILOT_WEBHOOK_SECRET must match the secret query on the
 * web app URL. Deploy as a web app: execute as the owner, anyone can POST.
 * Email to donovan.butler@tytis.io stays a Netlify notification, not this script.
 * A second submission with an email already in the sheet adds its note to that
 * row (the site's optional details step) instead of starting a new row.
 */
var HEADER = ['time', 'name', 'email', 'store', 'note', 'status'];
var SECRET_PROPERTY = 'PILOT_WEBHOOK_SECRET';
var SEEN_PROPERTY = 'PILOT_SEEN_SUBMISSION_IDS';
var SEEN_LIMIT = 200;

function doPost(e) {
  var expected = PropertiesService.getScriptProperties().getProperty(SECRET_PROPERTY);
  if (!expected) {
    logEvent_('pilot_waitlist_rejected', 'missing_secret_property');
    throw new Error('PILOT_WEBHOOK_SECRET is not set');
  }
  var provided = e && e.parameter ? asText_(e.parameter.secret) : '';
  if (!secretMatches_(provided, expected)) {
    logEvent_('pilot_waitlist_rejected', 'bad_secret');
    throw new Error('Unauthorized');
  }

  var submission = parseSubmission_(e);
  if (!isPilot_(submission)) {
    logEvent_('pilot_waitlist_ignored', 'ignored');
    return ContentService.createTextOutput('ignored');
  }
  if (appendSignup_(submission)) {
    logEvent_('pilot_waitlist_row_appended', 'appended');
    return ContentService.createTextOutput('ok');
  }
  logEvent_('pilot_waitlist_duplicate', 'duplicate');
  return ContentService.createTextOutput('duplicate');
}

function parseSubmission_(e) {
  if (!e || !e.postData || !e.postData.contents) {
    throw new Error('Missing POST body');
  }
  var body = JSON.parse(e.postData.contents);
  if (!body || typeof body !== 'object' || Array.isArray(body)) {
    throw new Error('Submission body is not an object');
  }
  if (!body.data || typeof body.data !== 'object' || Array.isArray(body.data)) {
    throw new Error('Submission is missing data');
  }
  return body;
}

function isPilot_(submission) {
  var data = submission.data;
  var fromField = asText_(data['form-name']);
  var fromPayload = asText_(submission.form_name);
  if (fromPayload && fromField && fromPayload !== fromField) return false;
  if ((fromPayload || fromField) !== 'pilot') return false;
  if (asText_(data['bot-field'])) return false;
  return true;
}

function appendSignup_(submission) {
  var spreadsheet = SpreadsheetApp.getActiveSpreadsheet();
  if (!spreadsheet) throw new Error('Bind this script to the pilot waitlist spreadsheet');
  var sheet = spreadsheet.getSheets()[0];
  if (!sheet) throw new Error('Waitlist spreadsheet has no sheet');

  var lock = LockService.getDocumentLock();
  lock.waitLock(15000);
  try {
    ensureHeader_(sheet);
    var submissionId = asText_(submission.id);
    if (submissionId && alreadySeen_(submissionId)) return false;
    // One row per person: the site sends the email first, then optional
    // details (cameras, recorder, city) as a second submission with the same
    // email. A later submission adds its note to that row instead of a new row.
    var existing = findRowByEmail_(sheet, submission.data.email);
    if (existing) {
      addDetails_(sheet, existing, submission.data);
      if (submissionId) remember_(submissionId);
      return true;
    }
    var row = sheet.getLastRow() + 1;
    sheet.getRange(row, 1, 1, HEADER.length).setNumberFormat('@');
    sheet.getRange(row, 1, 1, HEADER.length).setValues([[
      sheetText_(asText_(submission.created_at) || new Date().toISOString(), 40),
      sheetText_(submission.data.name, 120),
      sheetText_(submission.data.email, 254),
      sheetText_(submission.data.store, 160),
      sheetText_(submission.data.message, 4000),
      'new'
    ]]);
    if (submissionId) remember_(submissionId);
    return true;
  } finally {
    lock.releaseLock();
  }
}

function findRowByEmail_(sheet, email) {
  var wanted = asText_(email).toLowerCase();
  var last = sheet.getLastRow();
  if (!wanted || last < 2) return 0;
  var emails = sheet.getRange(2, 3, last - 1, 1).getValues();
  for (var i = emails.length - 1; i >= 0; i--) {
    if (asText_(emails[i][0]).replace(/^'/, '').toLowerCase() === wanted) return i + 2;
  }
  return 0;
}

// Adds to an existing row and never overwrites what is already there.
function addDetails_(sheet, row, data) {
  var store = sheet.getRange(row, 4);
  if (!asText_(store.getValue()) && asText_(data.store)) store.setValue(sheetText_(data.store, 160));
  var extra = asText_(data.message);
  if (!extra) return;
  var note = sheet.getRange(row, 5);
  var current = asText_(note.getValue());
  if (current.indexOf(extra) !== -1) return;
  note.setValue(sheetText_(current ? current + '\n' + extra : extra, 4000));
}

function ensureHeader_(sheet) {
  var width = HEADER.length;
  var header = sheet.getRange(1, 1, 1, width).getValues()[0];
  var empty = true;
  var i;
  for (i = 0; i < width; i++) {
    if (asText_(header[i]) !== '') empty = false;
  }
  if (empty) {
    sheet.getRange(1, 1, 1, width).setNumberFormat('@');
    sheet.getRange(1, 1, 1, width).setValues([HEADER]);
    return;
  }
  for (i = 0; i < width; i++) {
    if (asText_(header[i]) !== HEADER[i]) {
      throw new Error('Sheet header must be time, name, email, store, note, status');
    }
  }
}

function alreadySeen_(submissionId) {
  var ids = readSeen_();
  return ids.indexOf(submissionId) !== -1;
}

function remember_(submissionId) {
  var ids = readSeen_();
  ids.push(submissionId);
  if (ids.length > SEEN_LIMIT) ids = ids.slice(ids.length - SEEN_LIMIT);
  PropertiesService.getScriptProperties().setProperty(SEEN_PROPERTY, JSON.stringify(ids));
}

function readSeen_() {
  var raw = PropertiesService.getScriptProperties().getProperty(SEEN_PROPERTY) || '[]';
  try {
    var ids = JSON.parse(raw);
    return Array.isArray(ids) ? ids : [];
  } catch (err) {
    return [];
  }
}

function secretMatches_(provided, expected) {
  if (!provided || provided.length !== expected.length) return false;
  var mismatch = 0;
  var i;
  for (i = 0; i < expected.length; i++) {
    mismatch |= provided.charCodeAt(i) ^ expected.charCodeAt(i);
  }
  return mismatch === 0;
}

function sheetText_(value, maxLen) {
  var text = clipped_(value, maxLen);
  if (/^[=+\-@]/.test(text)) return "'" + text;
  return text;
}

function clipped_(value, maxLen) {
  var text = asText_(value);
  if (text.length > maxLen) return text.substring(0, maxLen);
  return text;
}

function asText_(value) {
  if (value === null || value === undefined) return '';
  if (typeof value === 'object') return '';
  return String(value).replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F]/g, '').trim();
}

function logEvent_(eventName, outcome) {
  console.log(JSON.stringify({
    event: eventName,
    outcome: outcome,
    form: 'pilot',
    status: outcome === 'appended' ? 'new' : ''
  }));
}
