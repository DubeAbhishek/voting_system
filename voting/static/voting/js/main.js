// Theme toggle
function toggleTheme() {
  var html = document.documentElement;
  var current = html.getAttribute('data-theme');
  var next = current === 'dark' ? 'light' : 'dark';
  html.setAttribute('data-theme', next);
  localStorage.setItem('wovs-theme', next);
}

// Apply saved theme on load
(function() {
  var saved = localStorage.getItem('wovs-theme');
  if (saved) document.documentElement.setAttribute('data-theme', saved);
})();

// Animate bars on page load
document.addEventListener('DOMContentLoaded', function() {
  document.querySelectorAll('.bar').forEach(function(b) {
    var w = b.style.width;
    b.style.width = '0';
    setTimeout(function() {
      b.style.transition = 'width 1.1s ease';
      b.style.width = w;
    }, 250);
  });

  // Auto-dismiss flash messages
  document.querySelectorAll('.flash').forEach(function(m) {
    setTimeout(function() {
      m.style.transition = 'opacity 0.4s';
      m.style.opacity = '0';
      setTimeout(function() { m.remove(); }, 400);
    }, 4500);
  });
});

// Global CSRF cookie helper
function getCookie(name) {
  var value = null;
  document.cookie.split(';').forEach(function(c) {
    var parts = c.trim().split('=');
    if (parts[0] === name) value = decodeURIComponent(parts[1]);
  });
  return value;
}
