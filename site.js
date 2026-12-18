const menuToggle = document.querySelector('.menu-toggle');
const siteNav = document.querySelector('.site-nav');
const scrollTopButton = document.querySelector('.scroll-top');

if (menuToggle && siteNav) {
  menuToggle.addEventListener('click', () => {
    const isOpen = menuToggle.getAttribute('aria-expanded') === 'true';
    menuToggle.setAttribute('aria-expanded', String(!isOpen));
    menuToggle.setAttribute('aria-label', isOpen ? 'Open navigation' : 'Close navigation');
    siteNav.classList.toggle('open', !isOpen);
  });
}

if (scrollTopButton) {
  const updateScrollButton = () => scrollTopButton.classList.toggle('visible', window.scrollY > 380);
  window.addEventListener('scroll', updateScrollButton, { passive: true });
  scrollTopButton.addEventListener('click', () => window.scrollTo({ top: 0, behavior: 'smooth' }));
  updateScrollButton();
}
