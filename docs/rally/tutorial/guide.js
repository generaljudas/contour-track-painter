const steps = [...document.querySelectorAll('section')];
const links = [...document.querySelectorAll('.layout nav a')];
const back = document.querySelector('#back');
const next = document.querySelector('#next');

function displayStep() {
  const index = Math.max(0, links.findIndex(link => link.hash === location.hash));
  steps.forEach((step, i) => {
    step.hidden = i !== index;
    if (i === index) links[i].setAttribute('aria-current', 'step');
    else links[i].removeAttribute('aria-current');
  });
  document.querySelector('#count').textContent = (index + 1) + ' / ' + steps.length;
  back.href = links[index - 1]?.hash || '../';
  back.textContent = index ? '← Previous' : '← Rallies';
  next.href = links[index + 1]?.hash || '../';
  next.textContent = index + 1 === steps.length ? 'Rallies →' : 'Next →';
  document.querySelector('.pager').hidden = false;
  if (location.hash) steps[index].scrollIntoView({block: 'nearest'});
}

window.addEventListener('hashchange', displayStep);
displayStep();
