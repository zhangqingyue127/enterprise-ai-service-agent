const links = Array.from(document.querySelectorAll('.choices a'));
function showVersion() {
  const active = links.find(link => link.hash === location.hash) || links[0];
  for (const link of links) {
    const selected = link === active;
    document.querySelector(link.hash).hidden = !selected;
    if (selected) link.setAttribute('aria-current', 'true');
    else link.removeAttribute('aria-current');
  }
}
for (const link of links) {
  link.addEventListener('click', event => {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    if (location.hash !== link.hash) history.pushState(null, '', link.hash);
    showVersion();
  });
}
window.addEventListener('hashchange', showVersion);
window.addEventListener('popstate', showVersion);
showVersion();
