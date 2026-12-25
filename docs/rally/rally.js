const deadline = document.querySelector('time');
const closeTime = Date.parse(deadline.dateTime);
deadline.textContent = new Date(closeTime).toLocaleString(undefined, {
  month: 'short', day: 'numeric', year: 'numeric',
  hour: 'numeric', minute: '2-digit', timeZoneName: 'short'
});

function checkDeadline() {
  const remaining = closeTime - Date.now();
  document.querySelector('.pitch').hidden = !(remaining > 0);
  if (remaining > 0) {
    document.querySelector('.actions').hidden = false;
    setTimeout(checkDeadline, Math.min(remaining, 3600000));
    return;
  }
  document.querySelector('.actions').hidden = true;
  document.querySelector('#guide').hidden = true;
  document.querySelector('#rules').textContent = 'Both rallies have closed.';
  document.querySelector('#due').textContent = 'Entries closed on';
}

checkDeadline();
