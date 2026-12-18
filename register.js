const registrationForm = document.querySelector('#registration-form');
const formMessage = document.querySelector('#form-message');

registrationForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  formMessage.classList.remove('error');
  formMessage.textContent = '';

  if (!registrationForm.reportValidity()) return;

  const submitButton = registrationForm.querySelector('[type="submit"]');
  submitButton.disabled = true;
  submitButton.textContent = 'Submitting…';

  const formData = new FormData(registrationForm);
  const registration = {
    fullName: formData.get('fullName'),
    email: formData.get('email'),
    team: formData.get('team'),
    pace: formData.get('pace'),
    updates: formData.get('updates') === 'yes'
  };

  try {
    const response = await fetch('/api/registrations', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(registration)
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || 'Registration could not be saved. Please try again.');
    formMessage.textContent = result.message;
    registrationForm.reset();
  } catch (error) {
    formMessage.classList.add('error');
    formMessage.textContent = error.message || 'Could not connect to the registration service. Please try again.';
  } finally {
    submitButton.disabled = false;
    submitButton.innerHTML = 'Register my interest <span aria-hidden="true">↗</span>';
  }
});
