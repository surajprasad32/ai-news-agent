// Starts the news agent on GitHub at its times, every day. Setup is in the README.
// The GitHub token is not in this code. It goes in Project Settings > Script properties as GITHUB_TOKEN.
const OWNER = 'surajprasad32'; // your GitHub name, if you made a fork
const REPO = 'ai-news-agent';
const ZONE = 'Asia/Kolkata'; // the same zone and times as in .github/workflows/timer.yml
const SLOTS = [
  { name: 'news-morning',   from: 755,  to: 1150 },
  { name: 'news-afternoon', from: 1310, to: 1750 },
  { name: 'news-evening',   from: 1920, to: 2350 },
];

// Run this once. It checks the token and then sets the timer.
function setup() {
  const code = github_('get', 'actions/workflows/timer.yml').getResponseCode();
  if (code !== 200) throw new Error('GitHub answered ' + code + '. Check OWNER, REPO and the token.');
  ScriptApp.getProjectTriggers().forEach(t => ScriptApp.deleteTrigger(t));
  ScriptApp.newTrigger('tick').timeBased().everyMinutes(5).create();
  console.log('Ready. The timer is on.');
}

// Google calls this every 5 minutes. Each slot is started once a day. If GitHub refuses, it tries
// again 5 minutes later, and Google emails you about the failure.
function tick() {
  const now = new Date();
  const today = Utilities.formatDate(now, ZONE, 'yyyy-MM-dd');
  const time = Number(Utilities.formatDate(now, ZONE, 'HHmm'));
  const saved = PropertiesService.getScriptProperties();
  const errors = [];
  SLOTS.filter(s => time >= s.from && time < s.to && saved.getProperty(s.name) !== today).forEach(s => {
    // timer.yml starts the agent only if this slot has not run yet, so nothing runs twice.
    const answer = github_('post', 'actions/workflows/timer.yml/dispatches', { ref: 'main' });
    const code = answer.getResponseCode();
    if (code >= 200 && code < 300) {
      saved.setProperty(s.name, today);
      console.log('Started ' + s.name);
    } else {
      errors.push(s.name + ': GitHub answered ' + code);
    }
  });
  if (errors.length) throw new Error(errors.join('; '));
}

function github_(method, path, body) {
  const token = PropertiesService.getScriptProperties().getProperty('GITHUB_TOKEN');
  if (!token) throw new Error('Add GITHUB_TOKEN in Project Settings > Script properties.');
  const options = {
    method: method,
    headers: { Authorization: 'Bearer ' + token.trim(), Accept: 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28' },
    muteHttpExceptions: true,
  };
  if (body) { options.contentType = 'application/json'; options.payload = JSON.stringify(body); }
  return UrlFetchApp.fetch('https://api.github.com/repos/' + OWNER + '/' + REPO + '/' + path, options);
}
