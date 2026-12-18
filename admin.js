const loginPanel = document.querySelector('#admin-login-panel');
const dashboard = document.querySelector('#admin-dashboard');
const loginForm = document.querySelector('#admin-login-form');
const loginMessage = document.querySelector('#login-message');
const dashboardStatus = document.querySelector('#dashboard-status');
const registrationsBody = document.querySelector('#registrations-body');
const searchInput = document.querySelector('#registration-search');
const teamFilter = document.querySelector('#team-filter');
const countLabel = document.querySelector('#registration-count');
const logoutButton = document.querySelector('#logout-button');
let registrations = [];

async function requestJson(url, options = {}) {
  const response = await fetch(url, { credentials: 'same-origin', ...options });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || 'Request failed. Please try again.');
  return data;
}

function showLogin(message = '') {
  loginPanel.hidden = false;
  dashboard.hidden = true;
  loginMessage.textContent = message;
}

function showDashboard(email) {
  loginPanel.hidden = true;
  dashboard.hidden = false;
  document.querySelector('#signed-in-email').textContent = email;
  loadRegistrations();
}

async function checkSession() {
  try {
    const session = await requestJson('/api/session');
    showDashboard(session.email);
  } catch {
    showLogin();
  }
}

loginForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  loginMessage.textContent = '';
  const submitButton = loginForm.querySelector('[type="submit"]');
  submitButton.disabled = true;
  submitButton.textContent = 'Signing in…';
  try {
    const formData = new FormData(loginForm);
    const session = await requestJson('/api/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email: formData.get('email'), password: formData.get('password') })
    });
    loginForm.reset();
    showDashboard(session.email);
  } catch (error) {
    loginMessage.textContent = error.message;
  } finally {
    submitButton.disabled = false;
    submitButton.textContent = 'Sign in securely';
  }
});

async function loadRegistrations() {
  dashboardStatus.textContent = '';
  registrationsBody.replaceChildren(makeMessageRow('Loading registrations…'));
  try {
    const result = await requestJson('/api/registrations');
    registrations = result.registrations;
    updateTeamOptions();
    renderRegistrations();
  } catch (error) {
    registrationsBody.replaceChildren(makeMessageRow(error.message));
    dashboardStatus.textContent = 'Your session may have expired. Please sign in again.';
  }
}

function makeMessageRow(message) {
  const row = document.createElement('tr');
  const cell = document.createElement('td');
  cell.colSpan = 6;
  cell.className = 'table-empty';
  cell.textContent = message;
  row.append(cell);
  return row;
}

function updateTeamOptions() {
  const selected = teamFilter.value;
  const teams = [...new Set(registrations.map((item) => item.team).filter(Boolean))].sort((a, b) => a.localeCompare(b));
  teamFilter.replaceChildren(new Option('All teams', ''));
  for (const team of teams) teamFilter.add(new Option(team, team));
  if (teams.includes(selected)) teamFilter.value = selected;
}

function renderRegistrations() {
  const query = searchInput.value.trim().toLowerCase();
  const selectedTeam = teamFilter.value;
  const visible = registrations.filter((item) => {
    const matchesQuery = [item.fullName, item.email, item.team, item.pace].some((value) => (value || '').toLowerCase().includes(query));
    return matchesQuery && (!selectedTeam || item.team === selectedTeam);
  });
  countLabel.textContent = `${visible.length} of ${registrations.length} registration${registrations.length === 1 ? '' : 's'}`;
  registrationsBody.replaceChildren();
  if (!visible.length) {
    registrationsBody.append(makeMessageRow(registrations.length ? 'No registrations match these filters.' : 'No registrations yet. New sign-ups will appear here.'));
    return;
  }
  for (const item of visible) {
    const row = document.createElement('tr');
    const values = [item.fullName, item.email, item.team || '—', item.paceLabel, item.updates ? 'Yes' : 'No', item.createdAtLabel];
    for (const value of values) {
      const cell = document.createElement('td');
      cell.textContent = value;
      row.append(cell);
    }
    registrationsBody.append(row);
  }
}

searchInput.addEventListener('input', renderRegistrations);
teamFilter.addEventListener('change', renderRegistrations);
document.querySelector('#refresh-button').addEventListener('click', loadRegistrations);
logoutButton.addEventListener('click', async () => {
  try { await requestJson('/api/logout', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' }); }
  finally { showLogin('You have been signed out.'); }
});

checkSession();
