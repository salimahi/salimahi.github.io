// Sends the contact form through EmailJS (same account as emoji-cipher).
(function () {
  var form = document.getElementById('contact-form');
  if (!form) return;
  var status = document.getElementById('contact-status');
  var button = form.querySelector('button[type=submit]');

  function say(text) { status.textContent = text; }

  form.addEventListener('submit', function (event) {
    event.preventDefault();
    var data = new FormData(form);
    var value = function (name) { return (data.get(name) || '').trim(); };
    if (value('website')) return; // spam trap: people never see this field
    if (!value('name') || !value('message')) {
      say('Please fill in your name and a message.');
      return;
    }
    button.disabled = true;
    say('Sending…');
    fetch('https://api.emailjs.com/api/v1.0/email/send', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        service_id: 'service_ushj1og',
        template_id: 'template_0sna4pq',
        user_id: 'LZgAKmmu1I5HBbyJy', // EmailJS public key, meant to be visible
        template_params: {
          from_name: value('name'),
          from_email: value('email'),
          message: value('message')
        }
      })
    }).then(function (response) {
      if (!response.ok) throw new Error('EmailJS returned ' + response.status);
      form.reset();
      say('Thanks! Your message was sent.');
    }).catch(function (error) {
      console.error(error);
      say('Sorry, that did not send. Your message is still here, so please try again or book a call instead.');
    }).then(function () { button.disabled = false; });
  });
})();
